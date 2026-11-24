#!/usr/bin/env python3
"""Host check for the remote engine (part 1): real Cast and Voice requests through a paired Companion.

It pairs through a one-time invite, pinning the certificate fingerprint the invite names before any
secret is sent, creates its own book, uploads the requests' inputs (never a model file: the server
holds those) and submits:

- Voice: a captured `voice.prepare` pinned to the app's Voice adapter version (1.1.0 unless
  --voice-adapter-version says otherwise), then the `voice.synthesize` of its render request three times.
- Cast: a captured `en-speaker-ranker-v1` `cast.reconcile` and every chapter's `cast.attribute`,
  the first chapter twice, each output digest compared with the phone's own run when its log is given;
  and, optionally, a captured Qwen `cast.attribute` pinned to the v3 profile, twice.

Check 5 (controller ruling 26): a module's second job loads no model, so its time is within 20% of the
processor's own in-process warm time for the same request. That baseline is measured here when the
module's library and host store are given: the same request runs repeatedly in one fresh process that
loads the library, on one store hard-linked from the capture and the host store (no model file is
copied), after waiting 2.1 s so no file is within two seconds of its last change. Job times run from
the accepted submit to the first poll that sees the job end (polled every 20 ms).

Check 3 (the same voice as the phone) needs a phone take of the same render request; without one it
is reported as not done. The client token is kept in --state (mode 0600), never printed.
Standard library only.

The 2026-11-24 run (paths relative to the workspace root, server state in ~/whisperbook-server):

    python3 scripts/remote_engine_check.py \\
      --invite ~/whisperbook-server/host-check-invite.json --state ~/whisperbook-server/host-check-client.json \\
      --voice-capture rune-whisperbook/artifacts/neural-pipeline/en \\
      --cast-capture whisperbook-speaker-model/work/phase3/phone-harness-en12 \\
      --cast-phone-log whisperbook-speaker-model/work/phase3/phone-harness-en12/phone/log.txt \\
      --qwen-capture rune-whisperbook/artifacts/neural-pipeline/en \\
      --voice-library ~/whisperbook-server/bin/libwhisperbook_voice.dylib --voice-store ~/whisperbook-server/voice-store \\
      --cast-library ~/whisperbook-server/bin/libwhisperbook_cast.dylib --cast-store ~/whisperbook-server/cast-store \\
      --ort-dylib ~/whisperbook-server/runtime/libonnxruntime.1.32.0.dylib \\
      --baseline-dir ~/whisperbook-server --out ~/whisperbook-server/host-check.json
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

TERMINAL = {"completed", "failed", "cancelled"}
APP_VOICE_ADAPTER_VERSION = "1.1.0"  # VoiceRouting.defaultAdapterVersion("voice") in the app
QWEN_V3 = "neural-qwen3-4b-instruct-q4-v3"
WARM_MARGIN = 1.2  # ruling 26: within 20% of the in-process warm time
BASELINE_MARK = "remote-engine-check-baseline "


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
        result = snapshot.get("result") or {}
        provenance = result.get("implementation_provenance") or {}
        return {"execution_id": execution_id, "state": snapshot["state"], "seconds": round(seconds, 3),
                "error": snapshot.get("error"), "outputs": result.get("output_refs") or [],
                "ran_adapter_version": provenance.get("adapter_version"),
                "profile_adapter_version": (provenance.get("execution_profile") or {}).get("adapter_version")}

    def download(self, reference: dict) -> bytes:
        data = self.server.call("GET", f"/v1/artifacts/{reference['sha256']}?book_id={self.book_id}")
        if hashlib.sha256(data).hexdigest() != reference["sha256"]:
            raise SystemExit(f"downloaded {reference['sha256']} does not match its digest")
        return data


class Baseline:
    """The processor's own in-process time for one request: a fresh process loads the library and
    calls it `repeat` times on one store."""

    def __init__(self, root: Path, library: Path, prefix: str, env: dict | None = None):
        self.root, self.library, self.prefix, self.env = root, library, prefix, env

    def measure(self, request: dict, sources: list[Path], extra: dict[str, bytes],
                profiles: Path | None, repeat: int) -> dict:
        store = Path(tempfile.mkdtemp(prefix="baseline-", dir=self.root))
        try:
            (store / "objects").mkdir()
            for reference in request["input_artifacts"]:
                sha, target = reference["sha256"], store / "objects" / reference["sha256"]
                if target.exists():
                    continue
                if sha in extra:
                    target.write_bytes(extra[sha])
                    continue
                source = next((d / sha for d in sources if (d / sha).is_file()), None)
                if source is None:
                    raise SystemExit(f"baseline: no local copy of {sha}")
                os.link(source, target)  # never a copy: model files are large and read-only
            if profiles is not None and profiles.is_dir():
                (store / "profiles").mkdir()
                for entry in profiles.iterdir():
                    if entry.is_file():
                        os.link(entry, store / "profiles" / entry.name)
            time.sleep(2.1)  # past the processors' two-second "recently changed" rule
            plan = {"library": str(self.library), "prefix": self.prefix, "store": str(store),
                    "request": request, "repeat": repeat}
            env = dict(os.environ, **(self.env or {}))
            child = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--baseline-child"],
                                   input=json.dumps(plan), capture_output=True, text=True, env=env, timeout=3600)
            line = next((ln for ln in reversed(child.stdout.splitlines()) if ln.startswith(BASELINE_MARK)), None)
            if line is None:
                return {"error": f"exit {child.returncode}; stderr tail {child.stderr[-800:]!r}"}
            found = json.loads(line[len(BASELINE_MARK):])
            if "seconds" in found and len(found["seconds"]) > 1:
                found["cold_s"] = found["seconds"][0]
                found["warm_s"] = round(statistics.median(found["seconds"][1:]), 3)
            return found
        finally:
            shutil.rmtree(store, ignore_errors=True)


def baseline_child() -> None:
    plan = json.load(sys.stdin)
    library = ctypes.CDLL(plan["library"])
    call = getattr(library, plan["prefix"] + "_call")
    call.restype, call.argtypes = ctypes.c_void_p, [ctypes.c_char_p, ctypes.c_char_p]
    free = getattr(library, plan["prefix"] + "_free")
    free.argtypes = [ctypes.c_void_p]
    seconds, outputs, error = [], [], None
    for n in range(plan["repeat"]):
        invocation = {"execution_id": f"baseline-{n}", "attempt_id": f"baseline-{n}-attempt-1",
                      "request": plan["request"]}
        started = time.monotonic()
        pointer = call(plan["store"].encode(), json.dumps(invocation).encode())
        elapsed = time.monotonic() - started
        if not pointer:
            error = "the library returned null"
            break
        text = ctypes.string_at(pointer).decode()
        free(pointer)
        last = json.loads(text.strip().splitlines()[-1])
        if last.get("type") != "completed":
            error = last.get("error") or last
            break
        seconds.append(round(elapsed, 3))
        outputs.append(sorted(r["sha256"] for r in last["result"]["output_refs"]))
    # Voice's take carries a fresh take_id per call, so its output sets differ while the audio is equal.
    found = {"seconds": seconds, "distinct_output_sets": len({json.dumps(o) for o in outputs}),
             "output_sha256": outputs[0] if outputs else None}
    if error is not None:
        found["error"] = error
    sys.stdout.write(BASELINE_MARK + json.dumps(found) + "\n")
    sys.stdout.flush()
    os._exit(0)  # skip native destructors at exit, as Cast's replay tools do


def warm_check(remote: list[dict], baseline: dict | None) -> dict:
    """Ruling 26: the second remote job within 20% of the in-process warm time."""
    report = {"remote_s": [r["seconds"] for r in remote]}
    if len(remote) < 2 or any(r["state"] != "completed" for r in remote[:2]):
        report["result"] = "not done: a remote job did not complete"
        return report
    if not baseline or "warm_s" not in baseline:
        report["result"] = "not done: no in-process baseline"
        if baseline:
            report["baseline_error"] = baseline.get("error")
        return report
    limit = baseline["warm_s"] * WARM_MARGIN
    report.update({"remote_cold_s": remote[0]["seconds"], "remote_second_s": remote[1]["seconds"],
                   "baseline_cold_s": baseline["cold_s"], "baseline_warm_s": baseline["warm_s"],
                   "baseline_s": baseline["seconds"], "limit_s": round(limit, 3),
                   "second_over_baseline_warm": round(remote[1]["seconds"] / baseline["warm_s"], 3),
                   "result": "pass" if remote[1]["seconds"] <= limit else "fail"})
    return report


def module(capabilities: dict, adapter_id: str) -> dict:
    for entry in capabilities["modules"]:
        if entry["adapter_id"] == adapter_id:
            return entry
    raise SystemExit(f"the server has no {adapter_id} module")


def output(result: dict, schema_id: str) -> dict | None:
    return next((ref for ref in result["outputs"] if ref["schema_id"] == schema_id), None)


def voice_checks(book: Book, capture: Path, adapter_version: str, run_id: str, phone_take: Path | None,
                 baseline: Baseline | None, host_store: Path | None) -> dict:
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

    request = json.loads(json.dumps(prepare))
    request["execution_profile"]["adapter_version"] = adapter_version
    try:
        prepared = book.run(f"{run_id}-voice-prepare", request)
    except Refused as refused:
        report["prepare"] = {"refused": refused.status, "error": refused.error}
        report["check5"] = {"result": "not done: voice.prepare was refused"}
        return report
    report["prepare"] = {k: prepared[k] for k in ("state", "seconds", "error", "ran_adapter_version",
                                                  "profile_adapter_version")}
    render = output(prepared, "whisperbook.render_request")
    if prepared["state"] != "completed" or render is None:
        report["check5"] = {"result": "not done: voice.prepare did not complete"}
        return report
    synthesize = json.loads(json.dumps(request))
    synthesize["operation_id"] = "voice.synthesize"
    synthesize["payload"] = {"render_request": render}
    held = {r["sha256"] for r in synthesize["input_artifacts"]}
    synthesize["input_artifacts"] += [r for r in prepared["outputs"] if r["sha256"] not in held]
    runs = []
    for n in (1, 2, 3):
        try:
            result = book.run(f"{run_id}-voice-synthesize-{n}", synthesize)
        except Refused as refused:
            runs.append({"state": "refused", "seconds": None, "error": refused.error})
            break
        audio = output(result, "whisperbook.audio_bytes")
        if audio:
            book.download(audio)
        runs.append({"state": result["state"], "seconds": result["seconds"], "error": result["error"],
                     "ran_adapter_version": result["ran_adapter_version"],
                     "profile_adapter_version": result["profile_adapter_version"],
                     "audio_sha256": audio and audio["sha256"], "audio_bytes": audio and audio["byte_length"]})
    report["synthesize"] = runs
    report["engine_text"] = json.loads(book.download(render))["engine_text"]
    report["audio_matches_capture"] = {"capture_audio_sha256": expected_audio,
                                       "equal": expected_audio is not None and runs[0].get("audio_sha256") == expected_audio}
    measured = None
    if baseline is not None and host_store is not None:
        extra = {r["sha256"]: book.download(r) for r in prepared["outputs"]}
        measured = baseline.measure(synthesize, [objects, host_store / "objects"], extra,
                                    host_store / "profiles", repeat=5)
        report["baseline"] = measured
        report["baseline_audio_equal"] = (measured.get("output_sha256") is not None and runs[0].get("audio_sha256")
                                          in measured["output_sha256"])
    report["check5"] = warm_check(runs, measured)
    if phone_take is None:
        report["check3"] = {"result": "not done", "why": "no phone take of this render request on this Mac"}
    else:
        phone = hashlib.sha256(phone_take.read_bytes()).hexdigest()
        report["check3"] = {"phone_audio_sha256": phone, "server_audio_sha256": runs[0].get("audio_sha256"),
                            "result": "same bytes" if phone == runs[0].get("audio_sha256")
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


def cast_checks(book: Book, capture: Path, run_id: str, phone_log: Path | None,
                baseline: Baseline | None, host_store: Path | None) -> dict:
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
    report = {"capture": str(capture), "jobs": jobs,
              "outputs_equal_to_phone": {"equal": same, "compared": compared}}
    measured = None
    if baseline is not None and host_store is not None:
        first = json.loads(attribute[0].read_text())["request"]
        measured = baseline.measure(first, [objects, host_store / "objects"], {}, None, repeat=4)
        report["baseline"] = {"invocation": attribute[0].name, **measured}
    report["check5"] = warm_check([jobs[1], jobs[2]], measured)
    return report


def qwen_checks(book: Book, capture: Path, run_id: str, baseline: Baseline | None,
                host_store: Path | None) -> dict:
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
    report = {"capture": str(capture / "013-cast.attribute-request.json"), "profile": QWEN_V3, "runs": runs,
              "same_output": runs[0]["output_sha256"] == runs[1]["output_sha256"]}
    measured = None
    if baseline is not None and host_store is not None:
        measured = baseline.measure(request, [capture / "store" / "objects", host_store / "objects"], {},
                                    None, repeat=2)
        report["baseline"] = measured
    report["check5"] = warm_check(runs, measured)
    return report


def main() -> int:
    if sys.argv[1:] == ["--baseline-child"]:
        baseline_child()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--server", default="https://127.0.0.1:9443")
    parser.add_argument("--invite", type=Path, required=True,
                        help="invite JSON from `whisperbook-companion invite` (client_id, pairing_token, certificate_sha256)")
    parser.add_argument("--state", type=Path, required=True, help="where the paired client token is kept (0600)")
    parser.add_argument("--voice-capture", type=Path,
                        help="a neural pipeline run: 015-voice.prepare-request.json and store/objects")
    parser.add_argument("--voice-adapter-version", default=APP_VOICE_ADAPTER_VERSION,
                        help="the Voice adapter_version the requests pin (default: the app's, 1.1.0)")
    parser.add_argument("--cast-capture", type=Path,
                        help="a ranker replay: NNN-r.json, NNN-aK.json and objects/")
    parser.add_argument("--cast-phone-log", type=Path, help="the phone's ranker_replay log for the same invocations")
    parser.add_argument("--qwen-capture", type=Path,
                        help="a neural pipeline run whose 013-cast.attribute-request.json used the Qwen GGUF")
    parser.add_argument("--phone-take", type=Path, help="the phone's audio bytes for the same render request (check 3)")
    parser.add_argument("--voice-library", type=Path, help="Voice's C library, for the in-process baseline")
    parser.add_argument("--voice-store", type=Path, help="the Voice module's host store (objects/, profiles/)")
    parser.add_argument("--cast-library", type=Path, help="Cast's C library, for the in-process baseline")
    parser.add_argument("--cast-store", type=Path, help="the Cast module's host store (objects/)")
    parser.add_argument("--ort-dylib", type=Path, help="ORT_DYLIB_PATH for the Cast baseline process")
    parser.add_argument("--baseline-dir", type=Path,
                        help="where baseline stores are made and removed; same filesystem as the stores")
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
    voice_baseline = cast_baseline = None
    if args.baseline_dir and args.voice_library:
        voice_baseline = Baseline(args.baseline_dir, args.voice_library, "wb_voice")
    if args.baseline_dir and args.cast_library:
        env = {"ORT_DYLIB_PATH": str(args.ort_dylib)} if args.ort_dylib else None
        cast_baseline = Baseline(args.baseline_dir, args.cast_library, "wb_cast", env)
    if args.voice_capture:
        module(capabilities, "whisperbook-voice")
        report["voice"] = voice_checks(book, args.voice_capture, args.voice_adapter_version, run_id,
                                       args.phone_take, voice_baseline, args.voice_store)
    if args.cast_capture:
        module(capabilities, "whisperbook-cast")
        report["cast"] = cast_checks(book, args.cast_capture, run_id, args.cast_phone_log,
                                     cast_baseline, args.cast_store)
    if args.qwen_capture:
        module(capabilities, "whisperbook-cast")
        report["qwen"] = qwen_checks(book, args.qwen_capture, run_id, cast_baseline, args.cast_store)
    text = json.dumps(report, indent=1)
    if args.out:
        args.out.write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
