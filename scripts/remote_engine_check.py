#!/usr/bin/env python3
"""Host check for the remote engine (part 1): real Cast and Voice requests through a paired Companion.

It pairs through a one-time invite, pinning the certificate fingerprint the invite names before any
secret is sent, creates its own book, uploads the requests' inputs (never a model file: the server
holds those) and submits:

- Voice: a captured `voice.prepare` re-pinned to the server's Voice adapter version, then the
  `voice.synthesize` of its render request twice (check 5: the second job under a fifth of the first);
  and the same `voice.prepare` at the app's pinned adapter version, to record whether the server
  accepts the request shape the app sends.
- Cast: a captured `en-speaker-ranker-v1` `cast.reconcile` and every chapter's `cast.attribute`,
  the first chapter twice (warm Cast), each output digest compared with the phone's own run when its
  log is given; and, optionally, a captured Qwen `cast.attribute` pinned to the v3 profile, twice.

Check 3 (the same voice as the phone) needs a phone take of the same render request; without one it
is reported as not done. The client token is kept in --state (mode 0600), never printed.
Standard library only.

The 2026-11-24 run (paths relative to the workspace root, server state in ~/whisperbook-server):

    python3 scripts/remote_engine_check.py \\
      --invite ~/whisperbook-server/host-check-invite.json --state ~/whisperbook-server/host-check-client.json \\
      --voice-capture rune-whisperbook/artifacts/neural-pipeline/en \\
      --cast-capture whisperbook-speaker-model/work/phase3/phone-harness-en12 \\
      --cast-phone-log whisperbook-speaker-model/work/phase3/phone-harness-en12/phone/log.txt \\
      --qwen-capture rune-whisperbook/artifacts/neural-pipeline/en --out ~/whisperbook-server/host-check.json
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
from pathlib import Path

TERMINAL = {"completed", "failed", "cancelled"}
APP_VOICE_ADAPTER_VERSION = "1.1.0"  # VoiceRouting.defaultAdapterVersion("voice") in the app


class Refused(Exception):
    def __init__(self, status: int, body: bytes):
        self.status = status
        try:
            self.error = json.loads(body)
        except ValueError:
            self.error = body.decode(errors="replace")
        super().__init__(f"HTTP {status}: {self.error}")


class Server:
    """One pinned HTTPS connection: the peer's DER certificate SHA-256 must equal the invite's."""

    def __init__(self, url: str, fingerprint: str):
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != "https":
            raise SystemExit("the server URL must be https")
        self.host, self.port = parsed.hostname, parsed.port or 443
        self.fingerprint = fingerprint.lower()
        self.token: str | None = None
        self.connection: http.client.HTTPSConnection | None = None

    def connect(self) -> http.client.HTTPSConnection:
        if self.connection is None:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE  # replaced by the fingerprint pin below
            connection = http.client.HTTPSConnection(self.host, self.port, context=context, timeout=600)
            connection.connect()
            seen = hashlib.sha256(connection.sock.getpeercert(binary_form=True)).hexdigest()
            if seen != self.fingerprint:
                connection.close()
                raise SystemExit(f"certificate fingerprint {seen} is not the invite's {self.fingerprint}; nothing sent")
            self.connection = connection
        return self.connection

    def call(self, method: str, path: str, value=None, body: bytes | None = None,
             headers: dict | None = None, auth: bool = True) -> bytes:
        sent = dict(headers or {})
        if value is not None:
            body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
            sent["Content-Type"] = "application/json"
        if auth:
            sent["Authorization"] = f"Bearer {self.token}"
        for attempt in range(2):
            connection = self.connect()
            try:
                connection.request(method, path, body=body, headers=sent)
                response = connection.getresponse()
                raw = response.read()
                break
            except (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError):
                self.connection = None
                if attempt:
                    raise
        if response.status >= 400:
            raise Refused(response.status, raw)
        return raw

    def json(self, method: str, path: str, value=None, **kwargs):
        return json.loads(self.call(method, path, value, **kwargs))


def pair(server: Server, invite: dict, state: Path) -> str:
    """Reuses the saved client token for this invite's client and certificate, else pairs once."""
    if state.exists():
        saved = json.loads(state.read_text())
        if saved.get("client_id") == invite["client_id"] and saved.get("certificate_sha256") == server.fingerprint:
            return "reused"
    result = server.json("POST", "/v1/pair", {"pairing_token": invite["pairing_token"],
                                              "client_id": invite["client_id"]}, auth=False)
    descriptor = os.open(state, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        json.dump({"client_id": result["client_id"], "token": result["token"],
                   "certificate_sha256": server.fingerprint}, handle)
    return "paired"


class Book:
    def __init__(self, server: Server, book_id: str, resident: set[str]):
        self.server, self.book_id, self.resident = server, book_id, resident
        self.uploaded: set[str] = set()
        server.json("POST", "/v1/books", {"book_id": book_id})

    def upload(self, reference: dict, objects: Path) -> None:
        sha = reference["sha256"]
        if sha in self.resident or sha in self.uploaded:
            return
        data = (objects / sha).read_bytes()
        if len(data) != reference["byte_length"] or hashlib.sha256(data).hexdigest() != sha:
            raise SystemExit(f"capture object {sha} does not match its reference")
        headers = {"x-artifact-schema-id": reference["schema_id"],
                   "x-artifact-schema-version": str(reference["schema_version"]),
                   "x-artifact-media-type": reference["media_type"],
                   "x-artifact-byte-length": str(reference["byte_length"]),
                   "Content-Type": "application/octet-stream"}
        result = json.loads(self.server.call("PUT", f"/v1/artifacts/{sha}?book_id={self.book_id}",
                                             body=data, headers=headers))
        if result["artifact"] != reference:
            raise SystemExit(f"server registered {sha} under another reference")
        self.uploaded.add(sha)

    def run(self, execution_id: str, request: dict) -> dict:
        """Submits one job and waits for its end; `seconds` runs from the accepted submit to the
        first poll that sees a terminal state (polled every 20 ms)."""
        started = time.monotonic()
        envelope = self.server.json("POST", "/v1/executions", {"execution_id": execution_id,
                                                               "book_id": self.book_id, "request": request})
        while envelope["snapshot"]["state"] not in TERMINAL:
            time.sleep(0.02)
            envelope = self.server.json("GET", f"/v1/executions/{urllib.parse.quote(execution_id)}")
        seconds = time.monotonic() - started
        snapshot = envelope["snapshot"]
        outputs = (snapshot.get("result") or {}).get("output_refs") or []
        return {"execution_id": execution_id, "state": snapshot["state"], "seconds": round(seconds, 3),
                "error": snapshot.get("error"), "outputs": outputs}

    def download(self, reference: dict) -> bytes:
        data = self.server.call("GET", f"/v1/artifacts/{reference['sha256']}?book_id={self.book_id}")
        if hashlib.sha256(data).hexdigest() != reference["sha256"]:
            raise SystemExit(f"downloaded {reference['sha256']} does not match its digest")
        return data


def module(capabilities: dict, adapter_id: str) -> dict:
    for entry in capabilities["modules"]:
        if entry["adapter_id"] == adapter_id:
            return entry
    raise SystemExit(f"the server has no {adapter_id} module")


def output(result: dict, schema_id: str) -> dict | None:
    return next((ref for ref in result["outputs"] if ref["schema_id"] == schema_id), None)


def voice_checks(book: Book, capture: Path, adapter_version: str, run_id: str, phone_take: Path | None) -> dict:
    objects = capture / "store" / "objects"
    prepare = json.loads((capture / "015-voice.prepare-request.json").read_text())["request"]
    expected_audio = None
    events = capture / "016-voice.synthesize-events.ndjson"
    if events.exists():
        last = json.loads(events.read_text().strip().splitlines()[-1])
        audio = next((r for r in last.get("result", {}).get("output_refs", [])
                      if r["schema_id"] == "whisperbook.audio_bytes"), None)
        expected_audio = audio and audio["sha256"]
    for reference in prepare["input_artifacts"]:
        book.upload(reference, objects)
    report: dict = {"capture": str(capture), "adapter_version": adapter_version}

    # The app's own pin first: does the server accept the request shape the app sends?
    app_request = json.loads(json.dumps(prepare))
    app_request["execution_profile"]["adapter_version"] = APP_VOICE_ADAPTER_VERSION
    try:
        app = book.run(f"{run_id}-voice-prepare-app-pin", app_request)
        report["app_pinned_prepare"] = {"adapter_version": APP_VOICE_ADAPTER_VERSION, "state": app["state"],
                                        "error": app["error"]}
    except Refused as refused:
        report["app_pinned_prepare"] = {"adapter_version": APP_VOICE_ADAPTER_VERSION,
                                        "refused": refused.status, "error": refused.error}

    request = json.loads(json.dumps(prepare))
    request["execution_profile"]["adapter_version"] = adapter_version
    prepared = book.run(f"{run_id}-voice-prepare", request)
    report["prepare"] = {k: prepared[k] for k in ("state", "seconds", "error")}
    render = output(prepared, "whisperbook.render_request")
    if prepared["state"] != "completed" or render is None:
        report["check5"] = {"result": "not done", "why": "voice.prepare did not complete"}
        return report
    synthesize = json.loads(json.dumps(request))
    synthesize["operation_id"] = "voice.synthesize"
    synthesize["payload"] = {"render_request": render}
    held = {r["sha256"] for r in synthesize["input_artifacts"]}
    synthesize["input_artifacts"] += [r for r in prepared["outputs"] if r["sha256"] not in held]
    runs = []
    for n in (1, 2):
        result = book.run(f"{run_id}-voice-synthesize-{n}", synthesize)
        audio = output(result, "whisperbook.audio_bytes")
        if audio:
            book.download(audio)
        runs.append({"state": result["state"], "seconds": result["seconds"], "error": result["error"],
                     "audio_sha256": audio and audio["sha256"], "audio_bytes": audio and audio["byte_length"]})
    report["synthesize"] = runs
    report["engine_text"] = json.loads(book.download(render))["engine_text"]
    report["audio_matches_capture"] = {"capture_audio_sha256": expected_audio,
                                       "equal": expected_audio is not None and runs[0]["audio_sha256"] == expected_audio}
    if all(r["state"] == "completed" for r in runs):
        ratio = runs[1]["seconds"] / runs[0]["seconds"]
        report["check5"] = {"first_s": runs[0]["seconds"], "second_s": runs[1]["seconds"],
                            "ratio": round(ratio, 3), "result": "pass" if ratio < 0.2 else "fail"}
    else:
        report["check5"] = {"result": "not done", "why": "a voice.synthesize job did not complete"}
    if phone_take is None:
        report["check3"] = {"result": "not done", "why": "no phone take of this render request on this Mac"}
    else:
        phone = hashlib.sha256(phone_take.read_bytes()).hexdigest()
        report["check3"] = {"phone_audio_sha256": phone, "server_audio_sha256": runs[0]["audio_sha256"],
                            "result": "same bytes" if phone == runs[0]["audio_sha256"]
                            else "differs: run the transcription check"}
    return report


def phone_digests(log: Path | None) -> dict[str, str]:
    """The phone's output digest per invocation file, from a ranker_replay log."""
    if log is None:
        return {}
    digests = {}
    for line in log.read_text().splitlines():
        match = re.match(r"inv/(\S+\.json)\t[^\t]*\tcompleted\t[^:]+:([0-9a-f]{64})", line)
        if match:
            digests[match.group(1)] = match.group(2)
    return digests


def cast_checks(book: Book, capture: Path, run_id: str, phone_log: Path | None) -> dict:
    objects = capture / "objects"
    expected = phone_digests(phone_log)
    reconcile = sorted(capture.glob("*-r.json"))
    attribute = sorted(capture.glob("*-a[0-9]*.json"), key=lambda p: int(p.name.split("-")[0]))
    if not reconcile or not attribute:
        raise SystemExit(f"{capture} holds no reconcile/attribute invocations")
    plan = [(reconcile[0], "cast-reconcile"), (attribute[0], "cast-attribute-cold"),
            (attribute[0], "cast-attribute-warm")] + [(f, "cast-attribute") for f in attribute[1:]]
    jobs, same, compared = [], 0, 0
    for path, label in plan:
        request = json.loads(path.read_text())["request"]
        for reference in request["input_artifacts"]:
            book.upload(reference, objects)
        result = book.run(f"{run_id}-{label}-{path.stem}", request)
        produced = result["outputs"][0]["sha256"] if result["outputs"] else None
        phone = expected.get(path.name)
        if phone is not None and produced is not None:
            compared += 1
            same += produced == phone
        jobs.append({"invocation": path.name, "label": label, "operation": request["operation_id"],
                     "profile": request["execution_profile"]["profile_id"], "state": result["state"],
                     "seconds": result["seconds"], "error": result["error"], "output_sha256": produced,
                     "phone_output_sha256": phone, "equal_to_phone": None if phone is None else produced == phone})
    cold, warm = jobs[1], jobs[2]
    report = {"capture": str(capture), "jobs": jobs,
              "outputs_equal_to_phone": {"equal": same, "compared": compared}}
    if cold["state"] == warm["state"] == "completed":
        ratio = warm["seconds"] / cold["seconds"]
        report["warm"] = {"first_s": cold["seconds"], "second_s": warm["seconds"], "ratio": round(ratio, 3),
                          "result": "pass" if ratio < 0.2 else "fail"}
    return report


QWEN_V3 = "neural-qwen3-4b-instruct-q4-v3"


def qwen_checks(book: Book, capture: Path, run_id: str) -> dict:
    """A captured neural `cast.attribute` (same GGUF), pinned to the v3 profile, run twice."""
    request = json.loads((capture / "013-cast.attribute-request.json").read_text())["request"]
    assets = request["execution_profile"]["model_assets"]
    request["execution_profile"] = {"profile_id": QWEN_V3, "adapter_id": "whisperbook-cast",
                                    "adapter_version": "1.0.0", "model_assets": assets, "settings": {}}
    for reference in request["input_artifacts"]:
        book.upload(reference, capture / "store" / "objects")
    runs = []
    for n in (1, 2):
        result = book.run(f"{run_id}-qwen-attribute-{n}", request)
        runs.append({"state": result["state"], "seconds": result["seconds"], "error": result["error"],
                     "output_sha256": result["outputs"][0]["sha256"] if result["outputs"] else None})
    report = {"capture": str(capture / "013-cast.attribute-request.json"), "profile": QWEN_V3, "runs": runs}
    if all(r["state"] == "completed" for r in runs):
        ratio = runs[1]["seconds"] / runs[0]["seconds"]
        report["warm"] = {"first_s": runs[0]["seconds"], "second_s": runs[1]["seconds"], "ratio": round(ratio, 3),
                          "result": "pass" if ratio < 0.2 else "fail",
                          "same_output": runs[0]["output_sha256"] == runs[1]["output_sha256"]}
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--server", default="https://127.0.0.1:9443")
    parser.add_argument("--invite", type=Path, required=True,
                        help="invite JSON from `whisperbook-companion invite` (client_id, pairing_token, certificate_sha256)")
    parser.add_argument("--state", type=Path, required=True, help="where the paired client token is kept (0600)")
    parser.add_argument("--voice-capture", type=Path,
                        help="a neural pipeline run: 015-voice.prepare-request.json and store/objects")
    parser.add_argument("--cast-capture", type=Path,
                        help="a ranker replay: NNN-r.json, NNN-aK.json and objects/")
    parser.add_argument("--cast-phone-log", type=Path, help="the phone's ranker_replay log for the same invocations")
    parser.add_argument("--qwen-capture", type=Path,
                        help="a neural pipeline run whose 013-cast.attribute-request.json used the Qwen GGUF")
    parser.add_argument("--phone-take", type=Path, help="the phone's audio bytes for the same render request (check 3)")
    parser.add_argument("--out", type=Path, help="write the report JSON here")
    args = parser.parse_args()

    invite = json.loads(args.invite.read_text())
    if not invite.get("certificate_sha256"):
        raise SystemExit("the invite names no certificate fingerprint; start serve and issue it again")
    server = Server(args.server, invite["certificate_sha256"])
    pairing = pair(server, invite, args.state)
    server.token = json.loads(args.state.read_text())["token"]
    capabilities = server.json("GET", "/v1/capabilities")
    resident = {r["sha256"] for m in capabilities["modules"] for r in m.get("resident_model_assets", [])}
    run_id = time.strftime("check-%Y%m%dT%H%M%S")
    book = Book(server, run_id, resident)
    report = {"server": args.server, "certificate_sha256": server.fingerprint, "client_id": invite["client_id"],
              "pairing": pairing, "book_id": run_id, "host_version": capabilities["host_version"],
              "features": capabilities["features"],
              "modules": {m["adapter_id"]: {"adapter_version": m["adapter_version"], "kind": m["kind"],
                                            "resident_model_assets": len(m.get("resident_model_assets", []))}
                          for m in capabilities["modules"]}}
    if args.voice_capture:
        voice = module(capabilities, "whisperbook-voice")
        report["voice"] = voice_checks(book, args.voice_capture, voice["adapter_version"], run_id, args.phone_take)
    if args.cast_capture:
        module(capabilities, "whisperbook-cast")
        report["cast"] = cast_checks(book, args.cast_capture, run_id, args.cast_phone_log)
    if args.qwen_capture:
        module(capabilities, "whisperbook-cast")
        report["qwen"] = qwen_checks(book, args.qwen_capture, run_id)
    text = json.dumps(report, indent=1)
    if args.out:
        args.out.write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
