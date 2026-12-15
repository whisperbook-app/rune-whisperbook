"""Integration-only HTTPS client. Android/other products own their adapters."""
from __future__ import annotations

import json
import secrets
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from pipeline import Pipeline, REF_KEYS


class Companion:
    def __init__(self, directory: Path, pipeline: Pipeline):
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.pipeline = pipeline
        self.token = secrets.token_urlsafe(32)
        self.book = "integration-book"
        with socket.socket() as available:
            available.bind(("127.0.0.1", 0))
            self.port = available.getsockname()[1]
        self.url = f"https://127.0.0.1:{self.port}"
        modules = []
        for owner in ["document", "cast", "voice", "conductor"]:
            caps = pipeline.describe(owner)
            modules.append({"adapter_id": caps["adapter_id"], "adapter_version": caps["adapter_version"],
                            "binary": str(pipeline.binary(owner)), "args": [],
                            "operations": [op["operation_id"] for op in caps["operations"]]})
        config = {"bind": f"127.0.0.1:{self.port}", "data_dir": str(directory / "data"),
                  "workers": 3, "lease_seconds": 10, "retained_events": 1000,
                  "clients": [{"client_id": "integration", "token": self.token, "book_ids": [self.book]}],
                  "modules": modules}
        self.config = directory / "config.local.json"
        self.config.write_text(json.dumps(config))
        self.config.chmod(0o600)
        self.log = (directory / "host.log").open("ab")
        self.process = None
        self.context = None
        self.opener = None
        self.start()

    def start(self) -> None:
        self.process = subprocess.Popen([str(self.pipeline.binary("companion")), "serve", "--config", str(self.config)],
                                        stdout=self.log, stderr=self.log)
        deadline = time.monotonic() + 20
        certificate = self.directory / "data" / "dev-cert.pem"
        last_error: Exception | None = None
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise AssertionError((self.directory / "host.log").read_text())
            if certificate.exists():
                self.context = ssl.create_default_context(cafile=str(certificate))
                # Python 3.13 enables VERIFY_X509_STRICT by default, which rejects rcgen self-signed
                # dev certs lacking CA:TRUE / KeyUsage while keeping full cert & hostname verification.
                self.context.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
                # Connect directly to the test's loopback server even when a host proxy is configured.
                self.opener = urllib.request.build_opener(
                    urllib.request.ProxyHandler({}),
                    urllib.request.HTTPSHandler(context=self.context),
                )
                try:
                    self.request("GET", "/v2/capabilities")
                    return
                except (OSError, urllib.error.URLError) as error:
                    last_error = error
            time.sleep(0.05)
        self.stop()
        raise TimeoutError(f"Companion did not become healthy ({last_error!r})")

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.process = None

    def close(self) -> None:
        self.stop()
        self.log.close()

    def request(self, method: str, path: str, value: Any = None, data: bytes | None = None,
                headers: dict | None = None, token: str | None = None) -> Any:
        actual_headers = {"Authorization": f"Bearer {token or self.token}"}
        if value is not None:
            data = json.dumps(value, ensure_ascii=False).encode()
            actual_headers["Content-Type"] = "application/json"
        actual_headers.update(headers or {})
        request = urllib.request.Request(self.url + path, data=data, method=method, headers=actual_headers)
        with self.opener.open(request, timeout=10) as response:
            raw = response.read()
            if response.headers.get_content_type() == "application/json":
                return json.loads(raw)
            return raw

    def upload(self, reference: dict, source: Pipeline) -> None:
        headers = {"x-artifact-" + key.replace("_", "-"): str(reference[key])
                   for key in ["schema_id", "schema_version", "media_type", "byte_length"]}
        headers["Content-Type"] = "application/octet-stream"
        result = self.request("PUT", f"/v2/artifacts/{reference['sha256']}?book_id={self.book}",
                              data=source.read(reference), headers=headers)
        assert result["artifact"] == reference

    def download(self, reference: dict, target: Pipeline, seen: set[str] | None = None) -> None:
        seen = seen if seen is not None else set()
        if reference["sha256"] in seen:
            return
        seen.add(reference["sha256"])
        path = target.store / "objects" / reference["sha256"]
        if path.exists():
            raw = target.read(reference)
        else:
            # Artifacts with application/json are returned decoded by request(), so use raw bytes.
            req = urllib.request.Request(self.url + f"/v2/artifacts/{reference['sha256']}?book_id={self.book}",
                                         headers={"Authorization": f"Bearer {self.token}"})
            with self.opener.open(req, timeout=10) as response:
                raw = response.read()
            path.write_bytes(raw)
            target.read(reference)

        def children(value):
            if isinstance(value, dict) and REF_KEYS <= value.keys():
                self.download(value, target, seen)
            elif isinstance(value, dict):
                for child in value.values():
                    children(child)
            elif isinstance(value, list):
                for child in value:
                    children(child)
        if reference["media_type"] == "application/json":
            children(json.loads(raw))


class RemotePipeline(Pipeline):
    def __init__(self, directory: Path, host: Companion):
        super().__init__(directory)
        self.host = host

    def invoke(self, invocation: dict) -> subprocess.CompletedProcess:
        for reference in invocation["request"]["input_artifacts"]:
            self.host.upload(reference, self)
        execution_id = invocation["execution_id"]
        self.host.request("POST", "/v2/executions", {"execution_id": execution_id,
            "book_id": self.host.book, "request": invocation["request"]})
        cursor, events = 0, []
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            observation = self.host.request("GET", f"/v2/executions/{execution_id}/events?cursor={cursor}")
            self.contracts.validate("execution-snapshot.schema.json", observation["snapshot"])
            assert not observation["cursor_expired"], "This scenario requires continuous retained history"
            events.extend(observation["snapshot"]["events"])
            cursor = observation["next_cursor"]
            if observation["snapshot"]["state"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.025)
        else:
            raise TimeoutError(f"Remote {execution_id} exceeded test deadline")
        seen = set()

        def download(value):
            if isinstance(value, dict) and REF_KEYS <= value.keys():
                self.host.download(value, self, seen)
            elif isinstance(value, dict):
                for child in value.values(): download(child)
            elif isinstance(value, list):
                for child in value: download(child)
        download(events)
        # Host assigns attempt identity. Preserve it rather than pretending client chose it.
        if events:
            invocation["attempt_id"] = events[0]["attempt_id"]
        return subprocess.CompletedProcess(args=[self.host.url], returncode=0,
            stdout="".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events), stderr="")
