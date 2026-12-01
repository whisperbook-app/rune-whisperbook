"""Minimal Whisperbook host used by run_e2e.py.

It owns everything a real host owns: one object store per processor, grant
closure computation, copying artefacts between stores, schema validation of
every request/event/artefact seen, canonical-bytes verification, and the
conductor command/observe/work wrappers.  Nothing here edits a processor.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import rfc8785
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

# WB_WORKSPACE: the folder holding the sibling checkouts (default: this repository's parent, as in workspace.json).
WORKSPACE = Path(os.environ.get("WB_WORKSPACE", Path(__file__).resolve().parents[3]))
WT = WORKSPACE / "wb-worktrees"
# WB_CONTRACT_DIR: the contract tree to validate against (default: the round-4 hand-off worktree).
CONTRACT = Path(os.environ.get("WB_CONTRACT_DIR", WT / "contracts-round-4"))
BIN = {
    "document": WT / "document-block-language/target/debug/whisperbook-document",
    "cast": WT / "cast-chapter-slices/target/debug/whisperbook-cast",
    "voice": WT / "voice-utterance-language/target/debug/whisperbook-voice",
    "conductor": WT / "conductor-slices-language/target/debug/whisperbook-conductor",
}
# WB_BIN_DIR: a folder of frozen binaries (whisperbook-<module>) used instead of the worktree builds.
if os.environ.get("WB_BIN_DIR"):
    BIN = {m: Path(os.environ["WB_BIN_DIR"]) / f"whisperbook-{m}" for m in BIN}
REF_KEYS ={"schema_id", "schema_version", "sha256", "media_type", "byte_length"}

SCHEMAS = {
    p.relative_to(CONTRACT / "schemas").as_posix(): json.loads(p.read_text())
    for p in (CONTRACT / "schemas").rglob("*.schema.json")
}
REGISTRY = Registry().with_resources(
    (s["$id"], Resource.from_contents(s)) for s in SCHEMAS.values()
)


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def jcs(v) -> bytes:
    return rfc8785.dumps(v)


def key_of(v) -> str:
    return sha256(jcs(v))


def command_in_contract(ctype: str) -> bool:
    """Whether the contract tree under test knows this conductor command type."""
    return f'"{ctype}"' in json.dumps(SCHEMAS.get("conductor-command.schema.json", {}))


def enable_identity(cond) -> str:
    """Switch a book to the character identity rules (decision record 0018), right after open_book.

    A conductor built before that rule has no such command and applies the identity rules to every book.  Its
    refusal is returned as "refused:<code>" and is not an error of the run.  Returns "switched" otherwise.
    Works with both command wrappers (this module's Conductor and run_books' session)."""
    ctype = "enable_character_identity"
    known = command_in_contract(ctype)
    try:
        if hasattr(cond, "validated"):  # run_books session: validates the first two commands of each type
            if not known:
                cond.validated[ctype] = cond.validated["receipt:" + ctype] = 2
            before = len(cond.errors)
            r = cond.command(ctype, {})
            if not r["accepted"]:
                del cond.errors[before:]
        else:
            r = cond.command(ctype, {}, expect_ok=False, validate=known)
    except RuntimeError as e:  # the binary could not parse the command at all
        return f"refused:crash:{str(e)[:80]}"
    return "switched" if r["accepted"] else f"refused:{(r.get('error') or {}).get('code')}"


def schema_errors(name: str, value) -> list[str]:
    v = Draft202012Validator(SCHEMAS[name], registry=REGISTRY, format_checker=FormatChecker())
    from jsonschema.exceptions import best_match
    errs = []
    for e in sorted(v.iter_errors(value), key=lambda e: list(e.absolute_path)):
        path = "/".join(str(p) for p in e.absolute_path)
        deep = best_match([e]) or e
        msg = e.message if not e.context else (e.message[:60] + " | best: " + "/".join(str(x) for x in best_match(e.context).absolute_path) + ": " + best_match(e.context).message)
        errs.append(f"{path or '<root>'}: {msg[:260]}")
    return errs[:8]


def refs_in(value):
    """Every complete ArtifactRef tuple nested in a JSON value."""
    if isinstance(value, dict):
        if REF_KEYS <= value.keys():
            yield {k: value[k] for k in ("schema_id", "schema_version", "sha256", "media_type", "byte_length")}
        else:
            for c in value.values():
                yield from refs_in(c)
    elif isinstance(value, list):
        for c in value:
            yield from refs_in(c)


def ref_id(r):
    return (r["schema_id"], r["schema_version"], r["sha256"], r["media_type"], r["byte_length"])


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)
        (self.root / "objects").mkdir(parents=True, exist_ok=True)

    def path(self, sha: str) -> Path:
        return self.root / "objects" / sha

    def has(self, r) -> bool:
        return self.path(r["sha256"]).exists()

    def read(self, r) -> bytes:
        return self.path(r["sha256"]).read_bytes()

    def put(self, data: bytes, schema_id, version, media_type) -> dict:
        r = {"schema_id": schema_id, "schema_version": version, "sha256": sha256(data),
             "media_type": media_type, "byte_length": len(data)}
        p = self.path(r["sha256"])
        if not p.exists():
            p.write_bytes(data)
        return r

    def put_json(self, obj) -> dict:
        return self.put(jcs(obj), obj["schema_id"], obj["schema_version"], "application/json")

    def json(self, r):
        return json.loads(self.read(r))

    def closure(self, roots) -> list[dict]:
        """Full transitive grant set for `roots` (the host's job)."""
        seen, out, stack = {}, [], list(roots)
        while stack:
            r = stack.pop()
            if ref_id(r) in seen:
                continue
            seen[ref_id(r)] = r
            out.append(r)
            if r["media_type"] == "application/json" and self.has(r):
                stack.extend(refs_in(json.loads(self.read(r))))
        return out


def copy_objects(refs, src: Store, dst: Store):
    n = 0
    for r in refs:
        if src.has(r) and not dst.has(r):
            dst.path(r["sha256"]).write_bytes(src.read(r))
            n += 1
    return n


class Transcript:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.n = 0

    def log(self, label: str, obj):
        self.n += 1
        safe = "".join(c if c.isalnum() or c in "-._" else "_" for c in label)[:80]
        (self.root / f"{self.n:04d}-{safe}.json").write_text(json.dumps(obj, indent=1, ensure_ascii=False))


class Findings:
    def __init__(self):
        self.items: list[dict] = []
        self.notes: list[str] = []  # workarounds
        self.tag = ""

    def add(self, fid, severity, title, **detail):
        for it in self.items:
            if it["id"] == fid and it["title"] == title:
                it["count"] = it.get("count", 1) + 1
                for e in detail.get("errors", []):
                    if e not in it.get("errors", []) and len(it.get("errors", [])) < 12:
                        it.setdefault("errors", []).append(e)
                if self.tag not in it["scenarios"]:
                    it["scenarios"].append(self.tag)
                return
        self.items.append({"id": fid, "severity": severity, "title": title, "scenarios": [self.tag], **detail})
        print(f"  !! [{self.tag}] [{fid}] {title[:200]}")

    def workaround(self, text):
        text = f"[{self.tag}] {text}" if not text.startswith(f"{self.tag}:") else f"[{self.tag}] {text[len(self.tag) + 1:].strip()}"
        if text in self.notes:
            return
        self.notes.append(text)
        print(f"  ~~ workaround: {text}")


class Proc:
    """One processor binary with its own object store."""

    def __init__(self, name, host: "Host", store=None):
        self.name = name
        self.host = host
        self.bin = BIN[name]
        self.store = store or Store(host.work / "stores" / name)
        self.exec_n = 0

    def describe(self):
        out = subprocess.run([str(self.bin), "describe"], capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def execute(self, operation_id, payload, roots, features, profile, *, label=None, extra_grants=(), exact_grants=None, expect_invalid=False):
        """Run one Invocation.  `roots` are host-store refs whose closure is granted."""
        h = self.host
        grants = list(exact_grants) if exact_grants is not None else h.store.closure(list(roots) + list(extra_grants))
        self.exec_n += 1
        request = {
            "operation_id": operation_id, "operation_version": 1, "payload": payload,
            "input_artifacts": grants, "required_features": list(features),
            "execution_profile": profile,
        }
        inv = {"execution_id": f"{self.name}-{self.exec_n}", "attempt_id": "1", "request": request}
        tag = label or operation_id
        return self.run_invocation(inv, tag, grants, expect_invalid)

    def dispatch(self, request, label, *, expect_invalid=False):
        """Dispatch a complete Request exactly as the conductor planned it (grants untouched)."""
        self.exec_n += 1
        inv = {"execution_id": f"{self.name}-{self.exec_n}", "attempt_id": "1", "request": request}
        return self.run_invocation(inv, label, request["input_artifacts"], expect_invalid)

    def run_invocation(self, inv, tag, grants, expect_invalid=False):
        h = self.host
        op = inv["request"]["operation_id"]
        res = {"operation": op, "tag": tag, "invocation": inv}
        errs = schema_errors("invocation.schema.json", inv)
        res["request_schema_errors"] = errs
        res["expect_invalid"] = expect_invalid
        if errs and not expect_invalid:
            h.findings.add(f"schema-request-{op}", "contract", f"{tag}: request violates invocation schema", errors=errs)
        # the key a conformant host would derive (projection hashed with JCS)
        proj = {"operation_id": op, "operation_version": inv["request"]["operation_version"],
                "payload": inv["request"]["payload"], "execution_profile": inv["request"]["execution_profile"],
                "required_features": sorted(set(inv["request"]["required_features"]))}
        derr = schema_errors("derivation-identity.schema.json", proj)
        res["derivation_key"] = key_of(proj)
        if derr and not expect_invalid:
            h.findings.add(f"schema-derivation-{op}", "contract", f"{tag}: derivation projection violates schema", errors=derr)
        copied = copy_objects(grants, h.store, self.store)
        res["grants_copied"] = copied
        p = subprocess.run([str(self.bin), "execute", "--store", str(self.store.root)],
                           input=json.dumps(inv, ensure_ascii=False), capture_output=True, text=True)
        res["exit"] = p.returncode
        res["stderr"] = p.stderr[-1500:]
        events = []
        for line in p.stdout.splitlines():
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except Exception:
                h.findings.add(f"stdout-not-json-{self.name}", "contract", f"{tag}: non-JSON stdout line", line=line[:200])
        res["events"] = events
        res["ok"] = False
        res["outputs"] = []
        res["error"] = None
        # event-level checks
        if not events:
            h.findings.add(f"exit-without-event-{self.name}", "blocker",
                           f"{self.name} {op}: process wrote no event at all (exit {p.returncode}); protocol requires a typed failed event on stdout",
                           stderr=p.stderr[-300:], exit=p.returncode)
        seqs = [e.get("sequence") for e in events]
        if events and seqs != list(range(len(events))):
            h.findings.add(f"sequence-{self.name}", "contract", f"{tag}: sequence not contiguous from 0", seqs=seqs)
        terminals = [e for e in events if e.get("type") in ("completed", "failed", "cancelled")]
        if events and (len(terminals) != 1 or events[-1] is not terminals[-1]):
            h.findings.add(f"terminal-{self.name}", "contract", f"{tag}: expected exactly one terminal event, last", types=[e.get("type") for e in events])
        for e in events:
            ee = schema_errors("event.schema.json", e)
            if ee:
                h.findings.add(f"schema-event-{self.name}-{e.get('type')}", "contract",
                               f"{tag}: {e.get('type')} event violates event schema", errors=ee, event=e if len(json.dumps(e)) < 1500 else "(large)")
            if e.get("execution_id") != inv["execution_id"] or e.get("attempt_id") != inv["attempt_id"]:
                h.findings.add(f"event-ids-{self.name}", "contract", f"{tag}: event ids do not echo the invocation")
        term = terminals[-1] if terminals else None
        if term and term["type"] == "completed":
            res["ok"] = True
            result = term["result"]
            res["result"] = result
            outs = result.get("output_refs", [])
            art_events = [e["artifact"] for e in events if e.get("type") == "artifact"]
            if {ref_id(a) for a in art_events} != {ref_id(a) for a in outs}:
                h.findings.add(f"outputs-vs-artifact-events-{self.name}", "contract",
                               f"{tag}: artifact events and result.output_refs differ",
                               events=[a["schema_id"] for a in art_events], output_refs=[a["schema_id"] for a in outs])
            res["outputs"] = outs
            self._verify_outputs(outs, tag, res)
            # copy outputs (and audio chunks) back to the host store
            audio = [e["audio"] for e in events if e.get("type") == "audio_chunk"]
            copy_objects(outs + audio, self.store, h.store)
            allowed = {ref_id(g) for g in grants}
            for d in result.get("input_dependencies", []):
                if ref_id(d) not in allowed:
                    h.findings.add(f"dep-outside-grants-{self.name}", "contract", f"{tag}: input_dependencies names an artefact that was not granted", ref=d)
            if result.get("implementation_provenance", {}).get("diagnostic") is not None:
                res["diagnostic"] = result["implementation_provenance"]["diagnostic"]
        elif term:
            res["error"] = term.get("error")
            err = term.get("error", {})
            if err.get("code") not in {"invalid_input", "unsupported", "unavailable", "resource_exhausted",
                                        "conflict", "integrity_failure", "cancelled"}:
                h.findings.add(f"error-code-{self.name}", "contract", f"{tag}: error code {err.get('code')!r} is outside the seven normative codes", error=err)
        h.transcript.log(f"{self.name}-{tag}", {k: v for k, v in res.items() if k != "invocation"} | {"request": inv["request"]})
        return res

    def _verify_outputs(self, outs, tag, res):
        h = self.host
        for r in outs:
            if not self.store.has(r):
                h.findings.add(f"output-missing-{self.name}", "contract", f"{tag}: advertised output not in store", ref=r)
                continue
            data = self.store.read(r)
            if sha256(data) != r["sha256"] or len(data) != r["byte_length"]:
                h.findings.add(f"output-hash-{self.name}", "contract", f"{tag}: output bytes do not match ref", ref=r)
            if r["media_type"] == "application/json":
                try:
                    obj = json.loads(data)
                except Exception as e:
                    h.findings.add(f"output-json-{self.name}", "contract", f"{tag}: output not JSON: {e}", ref=r)
                    continue
                if jcs(obj) != data:
                    h.findings.add(f"output-jcs-{self.name}", "contract", f"{tag}: output {r['schema_id']} is not RFC 8785 canonical bytes", ref=r)
                if obj.get("schema_id") != r["schema_id"] or obj.get("schema_version") != r["schema_version"]:
                    h.findings.add(f"output-identity-{self.name}", "contract", f"{tag}: ref schema identity differs from document", ref=r,
                                   doc={"schema_id": obj.get("schema_id"), "schema_version": obj.get("schema_version")})
                self.host.check_artifact(obj, f"{tag} output")


class Host:
    def __init__(self, work: Path, findings: Findings):
        self.work = Path(work)
        self.work.mkdir(parents=True, exist_ok=True)
        self.findings = findings
        self.store = Store(self.work / "stores" / "host")  # also the conductor's store
        self.transcript = Transcript(self.work / "transcript")
        self.procs = {n: Proc(n, self) for n in ("document", "cast", "voice")}
        # conductor.plan executes against the host/conductor store itself (no copy needed)
        self.procs["conductor"] = Proc("conductor", self, store=self.store)
        self.seen_artifacts = set()

    def check_artifact(self, obj, where):
        sid = obj.get("schema_id", "")
        name = "artifacts/" + sid.split(".", 1)[-1] + ".schema.json"
        key = (where.split()[0], sid, obj.get("schema_version"), key_of(obj))
        if key in self.seen_artifacts:
            return []
        self.seen_artifacts.add(key)
        if name not in SCHEMAS:
            return []
        errs = schema_errors(name, obj)
        if errs:
            self.findings.add(f"schema-artifact-{sid}", "contract", f"{where}: {sid} v{obj.get('schema_version')} violates its contract schema", errors=errs)
        return errs

    def check_store_json(self, r, where):
        if r["media_type"] == "application/json" and self.store.has(r):
            return self.check_artifact(self.store.json(r), where)


class Conductor:
    def __init__(self, host: Host):
        self.h = host
        self.db = host.work / "conductor.db"
        self.n = 0
        self.book = "book-e2e"

    def _run(self, *args, stdin=None):
        p = subprocess.run([str(BIN["conductor"]), "--db", str(self.db), "--store", str(self.h.store.root), *args],
                           input=stdin, capture_output=True, text=True)
        return p

    def observe(self, cursor=0):
        p = self._run("observe", self.book, str(cursor))
        if p.returncode:
            raise RuntimeError(f"observe failed: {p.stderr}")
        o = json.loads(p.stdout)
        errs = schema_errors("conductor-observation.schema.json", o)
        if errs:
            self.h.findings.add("schema-observation", "contract", "conductor observe violates conductor-observation schema", errors=errs)
        return o

    def snapshot(self):
        return self.observe()["snapshot"]

    def revision(self):
        return self.snapshot()["revision"]

    def work(self):
        p = self._run("work", self.book)
        if p.returncode:
            raise RuntimeError(f"work failed: {p.stderr}")
        w = json.loads(p.stdout)
        errs = schema_errors("conductor-work.schema.json", w)
        if errs:
            self.h.findings.add("schema-work", "contract", "conductor work violates conductor-work schema", errors=errs)
        self.h.transcript.log("conductor-work", w)
        return w

    def command(self, ctype, payload, *, expected_revision=None, expect_ok=True, validate=True):
        self.h.cmd_n = getattr(self.h, "cmd_n", 0) + 1
        self.n = self.h.cmd_n  # command ids are global idempotency keys across books
        if expected_revision is None:
            expected_revision = 0 if ctype == "open_book" else self.revision()
        cmd = {"command_id": f"cmd-{self.n:03d}", "book_id": self.book, "expected_revision": expected_revision,
               "type": ctype, "payload": payload}
        if validate:
            errs = schema_errors("conductor-command.schema.json", cmd)
            if errs:
                self.h.findings.add(f"schema-command-{ctype}", "contract",
                                    f"conductor command {ctype} is not valid under conductor-command.schema.json", errors=errs[:3])
        p = self._run("command", stdin=json.dumps(cmd, ensure_ascii=False))
        if p.returncode:
            self.h.transcript.log(f"command-{ctype}-CRASH", {"cmd": cmd, "stderr": p.stderr})
            raise RuntimeError(f"command {ctype} crashed: {p.stderr[-500:]}")
        r = json.loads(p.stdout)
        rerrs = schema_errors("conductor-receipt.schema.json", r) if validate else []
        if rerrs:
            self.h.findings.add(f"schema-receipt-{ctype}", "contract", f"receipt for {ctype} violates conductor-receipt schema", errors=rerrs[:3])
        self.h.transcript.log(f"command-{ctype}", {"command": cmd, "receipt": r})
        if expect_ok and not r["accepted"]:
            print(f"  command {ctype} rejected: {r.get('error')}")
        return r
