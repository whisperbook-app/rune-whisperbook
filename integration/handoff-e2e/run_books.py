#!/usr/bin/env python3
"""Character-identity measurement on two real novels, driving the real processors as a host would.

Run with the contracts venv (see README_books.md):
  PYTHONDONTWRITEBYTECODE=1 /Users/chakib/Documents/code/ai/whisperbook-contracts/.venv/bin/python run_books.py
  options: --books en,fr  --runs main,accept-all  --chapters 12  --hear speakers|all  --work DIR  --out DIR  --debug

Measures only.  Nothing in a processor worktree is modified (the four binaries are only executed).

What is real: document capture/extract/prepare, every Cast request exactly as the conductor planned it (grants
untouched), voice.suggest, conductor.plan, voice.prepare of every heard line, every conductor command, receipt and
observation.  What is stood in (see README_books.md): the *audio bytes* of each heard line.  Takes from the
diagnostic profile are refused by design by the conductor (engine id and quality flag), and no model is installed, so the
book is pinned to the macOS `system-say-v1` profile (a real advertised profile of the Voice processor whose prepare step
needs no model), voice.prepare is real, and the take handed to adopt_take is a host-authored take of silent PCM frames
bound to the real render_request.  Nothing is synthesized.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import shutil
import subprocess as _sp
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import wbhost  # noqa: E402
from wbhost import Findings, Host, Store, jcs, key_of, ref_id, refs_in, schema_errors  # noqa: E402

WT = Path("/Users/chakib/Documents/code/ai/wb-worktrees")
LANG = "reading.block_language.v1"
SLICE = "cast.chapter_slice.v1"
PLAN_PROFILE = {"profile_id": "default", "adapter_id": "whisperbook-conductor", "adapter_version": "1.0.0", "model_assets": [], "settings": {}}
NOT_CHARACTERS = ("narrator", "unknown")
VOICE_PROFILE_ID = "system-say-v1"


# ------------------------------------------------------------------ timing shim over subprocess.run
class Shim:
    """Replaces wbhost.subprocess: records the wall time of every process the host starts."""

    def __init__(self):
        self.records: list[dict] = []
        self.ctx: dict = {}

    def __getattr__(self, name):
        return getattr(_sp, name)

    def run(self, argv, *a, **k):
        t = time.perf_counter()
        r = _sp.run(argv, *a, **k)
        dt = time.perf_counter() - t
        op = None
        if len(argv) > 1 and argv[1] == "execute" and k.get("input"):
            try:
                op = json.loads(k["input"])["request"]["operation_id"]
            except Exception:
                pass
        self.records.append({"bin": Path(argv[0]).name, "op": op, "secs": dt, **self.ctx})
        return r


SHIM = Shim()
wbhost.subprocess = SHIM


def use_binaries(debug: bool):
    d = "debug" if debug else "release"
    wbhost.BIN["document"] = WT / f"document-block-language/target/debug/whisperbook-document"
    wbhost.BIN["cast"] = WT / f"cast-chapter-slices/target/{d}/whisperbook-cast"
    wbhost.BIN["voice"] = WT / f"voice-utterance-language/target/{d}/whisperbook-voice"
    wbhost.BIN["conductor"] = WT / f"conductor-slices-language/target/{d}/whisperbook-conductor"
    # WB_BIN_DIR: a folder of frozen binaries (whisperbook-<module>) to use instead of the worktree builds,
    # so a run is not disturbed by a rebuild in a worktree.
    frozen = os.environ.get("WB_BIN_DIR")
    if frozen:
        for module in ("document", "cast", "voice", "conductor"):
            wbhost.BIN[module] = Path(frozen) / f"whisperbook-{module}"


def say(msg):
    print(msg, flush=True)


# ------------------------------------------------------------------ conductor wrapper (revision tracked from receipts)
class Cond:
    def __init__(self, host: Host, book: str):
        self.h, self.book = host, book
        self.db = host.work / "conductor.db"
        self.rev = 0
        self.n = 0
        self.log: list[dict] = []          # compact record of every command
        self.errors: list[dict] = []       # full request/response of every refusal or crash
        self.validated: collections.Counter = collections.Counter()
        self.ctx: dict = {}

    def _run(self, *args, stdin=None):
        return SHIM.run([str(wbhost.BIN["conductor"]), "--db", str(self.db), "--store", str(self.h.store.root), *args],
                        input=stdin, capture_output=True, text=True)

    def observe(self, validate=False):
        t = time.perf_counter()
        p = self._run("observe", self.book, "0")
        dt = time.perf_counter() - t
        if p.returncode:
            raise RuntimeError(f"observe failed: {p.stderr[-300:]}")
        o = json.loads(p.stdout)
        if validate:
            errs = schema_errors("conductor-observation.schema.json", o)
            if errs:
                self.h.findings.add("schema-observation", "contract", "conductor observe violates conductor-observation schema", errors=errs)
        self.rev = o["snapshot"]["revision"]
        self.log.append({"type": "observe", "secs": dt, **self.ctx})
        return o["snapshot"]

    def work(self, validate=False):
        t = time.perf_counter()
        p = self._run("work", self.book)
        dt = time.perf_counter() - t
        if p.returncode:
            raise RuntimeError(f"work failed: {p.stderr[-300:]}")
        w = json.loads(p.stdout)
        if validate:
            errs = schema_errors("conductor-work.schema.json", w)
            if errs:
                self.h.findings.add("schema-work", "contract", "conductor work violates conductor-work schema", errors=errs)
        self.log.append({"type": "work", "secs": dt, **self.ctx})
        return w

    def command(self, ctype, payload, *, retry=True):
        self.h.cmd_n = getattr(self.h, "cmd_n", 0) + 1
        cid = f"cmd-{self.h.cmd_n:05d}"
        expected = 0 if ctype == "open_book" else self.rev
        cmd = {"command_id": cid, "book_id": self.book, "expected_revision": expected, "type": ctype, "payload": payload}
        if self.validated[ctype] < 2:
            self.validated[ctype] += 1
            errs = schema_errors("conductor-command.schema.json", cmd)
            if errs:
                self.h.findings.add(f"schema-command-{ctype}", "contract", f"conductor command {ctype} is not valid under conductor-command.schema.json", errors=errs[:3])
        t = time.perf_counter()
        p = self._run("command", stdin=json.dumps(cmd, ensure_ascii=False))
        dt = time.perf_counter() - t
        if p.returncode:
            self.errors.append({"command": ctype, "payload_keys": list(payload), "exit": p.returncode, "stderr": p.stderr[-800:], "ctx": dict(self.ctx)})
            raise RuntimeError(f"command {ctype} crashed: {p.stderr[-400:]}")
        r = json.loads(p.stdout)
        if self.validated["receipt:" + ctype] < 2:
            self.validated["receipt:" + ctype] += 1
            rerrs = schema_errors("conductor-receipt.schema.json", r)
            if rerrs:
                self.h.findings.add(f"schema-receipt-{ctype}", "contract", f"receipt for {ctype} violates conductor-receipt schema", errors=rerrs[:3])
        self.log.append({"type": ctype, "secs": dt, "accepted": r["accepted"], **self.ctx})
        if r["accepted"]:
            self.rev = r["revision"]
        else:
            stale = r.get("error", {}).get("code") == "conflict" and "revision" in r["error"].get("message", "")
            if stale and retry:
                self.observe()
                return self.command(ctype, payload, retry=False)
            self.errors.append({"command": ctype, "command_json": cmd if len(json.dumps(cmd)) < 6000 else {k: (v if k != "payload" else "(large)") for k, v in cmd.items()},
                                "receipt": r, "ctx": dict(self.ctx)})
        return r


# ------------------------------------------------------------------ small helpers
def exec_profile(entry):
    return {k: v for k, v in entry.items() if k not in ("languages", "features")}


def voice_grants_prepare(host, payload, profile):
    s = host.store.json(payload["script"])
    refs = [payload["script"], s["reading_book"], s["voice_assignment"]]
    if s.get("pronunciations"):
        refs.append(s["pronunciations"])
    refs.append(host.store.json(s["voice_assignment"])["voice_library"])
    refs += list(profile.get("model_assets", []))
    out, seen = [], set()
    for r in refs:
        if ref_id(r) not in seen:
            seen.add(ref_id(r))
            out.append(r)
    return out


def library(lang):
    tag = {"en": "en-US", "fr": "fr-FR"}[lang]
    names = {"en": ["Daniel", "Samantha", "Alex", "Karen", "Fred", "Moira", "Tessa", "Victoria"],
             "fr": ["Thomas", "Amelie", "Audrey", "Aurelie", "Jacques", "Marie", "Nicolas", "Sylvie"]}[lang]
    return {"schema_id": "whisperbook.voice_library", "schema_version": 1,
            "voices": [{"voice_id": f"voice-{i}-{n.lower()}", "engine_id": "system-say", "preset_id": n, "language": tag,
                        "license": "Apple system speech assets (prepare only; nothing is synthesized here)", "model_assets": []} for i, n in enumerate(names)]}


def project_source_map(reading, raw):
    """Map (reading block id, reading byte offset) to an offset in the original source text."""
    raw_start = {b["block_id"]: b["source_range"]["start"] for b in raw["blocks"]}
    segs = collections.defaultdict(list)
    for m in reading["source_map"]:
        segs[m["block_id"]].append((m["reading_range"]["start"], m["reading_range"]["end"], raw_start[m["raw_block_id"]] + m["raw_range"]["start"]))
    for v in segs.values():
        v.sort()

    def at(block_id, off, end=False):
        v = segs.get(block_id)
        if not v:
            return None
        # for an end offset look at the byte before it, then add one back
        o = off - 1 if end else off
        best = None
        for a, b, s in v:
            if a <= o < b:
                return s + (o - a) + (1 if end else 0)
            if a <= o:
                best = s + (b - a)
        return best

    return at


def standin_take(host, render_ref, render, frames=200):
    """A host-authored take bound to the real render_request: silent PCM, `frames` frames at the prepared sample rate."""
    rate = render["settings"]["sample_rate"]
    pcm = bytes(frames * 2)
    audio = host.store.put(pcm, "whisperbook.audio_bytes", 1, "audio/pcm")
    take = {"schema_id": "whisperbook.take", "schema_version": 1, "render_request": render_ref, "audio": audio,
            "take_id": "standin-" + render_ref["sha256"][:16], "sample_rate": rate, "channels": 1, "sample_frames": frames,
            "encoding": "pcm_s16le", "variant_id": render["variant_id"]}
    return host.store.put_json(take), frames


# ------------------------------------------------------------------ one simulated listening session
class Session:
    def __init__(self, book, run, args, work_root, texts):
        self.book, self.run, self.args = book, run, args
        self.N = args.chapters
        self.lang = book[:2]      # "frd" is the French text with paragraph-initial "--" rewritten to an em dash
        self.F = Findings()
        self.F.tag = f"{book}-{run}"
        self.work = work_root / f"{book}-{run}"
        if self.work.exists():
            shutil.rmtree(self.work)
        self.host = Host(self.work, self.F)
        self.host.transcript.log = lambda *a, **k: None  # thousands of calls: keep only the compact logs
        self.cond = Cond(self.host, f"book-{book}-{run}")
        self.text = texts[book]
        self.R: dict = {"book": book, "run": run, "chapters": self.N, "hear": args.hear}
        self.chapters: list[dict] = [{} for _ in range(self.N)]
        self.snaps_meta: list[dict] = []
        self.heard_rec: dict[str, dict] = {}   # lu id -> as heard
        self.heard_order: list[str] = []
        self.p_end = 0                         # furthest heard source offset
        self.merges: list[dict] = []
        self.prev_proposals: set = set()
        self.first_snapshot_validated = False
        self._cl: dict[str, list] = {}

    # -------------------------------------------------- phase A: document + analysis + plan
    def setup(self):
        say(f"\n=== {self.book} / {self.run}: document -> conductor setup")
        host, cond, F = self.host, self.cond, self.F
        d = host.procs["document"]
        # The document adapter version is the one the binary under test describes (1.1.0 before the rebase onto Document 1.1.0, 1.2.0 after).
        DOC = {"profile_id": "default", "adapter_id": "whisperbook-document", "adapter_version": d.describe()["adapter_version"], "model_assets": [], "settings": {}}
        t = time.perf_counter()
        cap = d.execute("document.capture", {"content_utf8": self.text, "media_type": "text/plain", "source_name": f"{self.book}.txt", "language": self.lang}, [], [], DOC, exact_grants=[])
        snap = next(o for o in cap["outputs"] if o["schema_id"] == "whisperbook.source_snapshot")
        ext = d.execute("document.extract", {"source_snapshot": snap}, [], [], DOC, exact_grants=host.store.closure([snap]))
        raw = next(o for o in ext["outputs"] if o["schema_id"] == "whisperbook.raw_book")
        prep = d.execute("document.prepare", {"raw_book": raw, "language": self.lang}, [], [LANG], DOC, exact_grants=host.store.closure([raw]))
        reading = next(o for o in prep["outputs"] if o["schema_id"] == "whisperbook.reading_book")
        self.R["document_secs"] = round(time.perf_counter() - t, 2)
        rb = host.store.json(reading)
        self.reading_ref, self.reading_doc, self.raw_doc = reading, rb, host.store.json(raw)
        self.R["document"] = {"reading_schema_version": rb["schema_version"], "blocks": len(rb["blocks"]), "chapters": len(rb["chapters"]),
                              "chapter_titles": [c["title"] for c in rb["chapters"]], "roles": dict(collections.Counter(b["role"] for b in rb["blocks"]))}
        assert len(rb["chapters"]) == self.N, (len(rb["chapters"]), self.N)
        starts = ("«", "“", '"', "—", "--", "–")
        self.R["document"]["blocks_starting_like_dialogue"] = sum(1 for b in rb["blocks"] if b["text"].lstrip().startswith(starts))
        self.src_text = host.store.read(self.raw_doc["source_text"]).decode()
        self.src_bytes = self.src_text.encode()
        self.to_source = project_source_map(rb, self.raw_doc)
        vcaps = host.procs["voice"].describe()
        self.vcaps = vcaps
        ent = next(p for p in vcaps["operations"][1]["profiles"] if p["profile_id"] == VOICE_PROFILE_ID and p["adapter_version"] == "1.1.0")
        self.profile = exec_profile(ent)
        r = cond.command("open_book", {"source_snapshot": snap, "profile": self.profile, "input_artifacts": host.store.closure([snap])})
        assert r["accepted"], r
        self.R["identity_opt_in"] = wbhost.enable_identity(cond)
        r = cond.command("accept_artifacts", {"artifacts": [reading], "input_artifacts": host.store.closure([reading])})
        assert r["accepted"], r
        ccaps = host.procs["cast"].describe()
        self.ccaps = ccaps
        entry = exec_profile(next(p for p in ccaps["operations"][0]["profiles"] if p["profile_id"] == self.args.cast_profile))
        self.R["cast_profile"] = entry["profile_id"]
        # A model is placed in the stores out of band, as a host installs it, never copied through grants.  The cast
        # processor wants a regular file, so it is an APFS clone (`cp -c`: no extra disk space, its own inode).
        for m in entry.get("model_assets", []):
            for st in (host.store, host.procs["cast"].store):
                if not st.path(m["sha256"]).exists():
                    _sp.run(["cp", "-c", os.environ["WB_CAST_MODEL"], str(st.path(m["sha256"]))], check=True)
        r = cond.command("set_cast_processor", {"profile": entry, "capabilities": ccaps})
        assert r["accepted"], r
        self.R["analysis_mode"] = r["result"]["analysis_mode"]
        r = cond.command("set_voice_capabilities", {"capabilities": vcaps})
        assert r["accepted"], r
        self.R["voice_policy_status"] = cond.work()["voice_language_policy"]["status"]

    def analyse(self):
        say("--- analysis (all chapters ahead)")
        host, cond, F = self.host, self.cond, self.F
        cast = host.procs["cast"]
        self.cast_times: dict[tuple, float] = {}
        self.adopt_times: dict[tuple, float] = {}
        self.ready = []
        for rnd in range(40):
            w = cond.work()
            a = w.get("analysis") or {}
            reqs = a.get("requests", [])
            self.ready = a.get("ready", [])
            if not reqs:
                break
            for q in reqs:
                req = q["request"]
                op, ch = req["operation_id"], q.get("chapter_id") or "book"
                n = len(SHIM.records)
                # The conductor plans cast requests without the profile's model assets among the grants, and the
                # cast processor refuses a model that is not granted.  Derivation ignores grants, so the host adds them.
                missing = [m for m in req["execution_profile"].get("model_assets", []) if m not in req["input_artifacts"]]
                if missing:
                    req = dict(req, input_artifacts=req["input_artifacts"] + missing)
                    self.R["cast_model_grants_added_by_host"] = self.R.get("cast_model_grants_added_by_host", 0) + 1
                res = cast.dispatch(req, f"{op}-{ch}")
                secs = next((r["secs"] for r in SHIM.records[n:] if r["bin"] == wbhost.BIN["cast"].name), None)
                self.cast_times[(op, ch)] = secs
                if res["derivation_key"] != q["derivation_key"]:
                    F.add("analysis-key-mismatch", "blocker", f"derivation_key for {op} {ch} differs from SHA-256(JCS(projection))")
                if not res["ok"]:
                    F.add(f"cast-fail-{op}", "blocker", f"cast {op} {ch} failed on a conductor-planned request", error=res["error"], request_payload_keys=list(req["payload"]))
                    cond.errors.append({"cast_request": {"op": op, "chapter": ch, "payload": req["payload"], "grants": len(req["input_artifacts"])}, "response": res["error"]})
                    continue
                out = res["outputs"][0]
                n = len(cond.log)
                r = cond.command("adopt_analysis", {"operation_id": op, "derivation_key": q["derivation_key"], "output": out, "input_artifacts": host.store.closure([out])})
                self.adopt_times[(op, ch)] = cond.log[-1]["secs"]
                if not r["accepted"]:
                    F.add(f"adopt-analysis-rejected-{op}", "blocker", f"conductor rejected {op} {ch}", error=r["error"])
        self.R["cast_requests"] = len(self.cast_times)
        self.R["cast_total_secs"] = round(sum(v for v in self.cast_times.values() if v), 2)
        self.R["pending_analysis_after"] = len((cond.work().get("analysis") or {}).get("requests", []))

    def plan(self, only=None):
        """Plan and accept Scripts: every chapter (default), or just the chapters named in `only` (progressive run)."""
        say("--- voice.suggest + conductor.plan + accept " + ("every chapter's Script" if only is None else f"Script of {only}"))
        host, cond, F = self.host, self.cond, self.F
        voice, cp = host.procs["voice"], host.procs["conductor"]
        if not hasattr(self, "lib"):
            self.lib = host.store.put_json(library(self.lang))
            self.plan_times, self.script_refs = {}, {}
        lib = self.lib
        order = {c["chapter_id"]: i for i, c in enumerate(self.reading_doc["chapters"])}
        for it in sorted(self.ready, key=lambda x: order[x["chapter_id"]]):
            ch = it["chapter_id"]
            if only is not None and ch not in only:
                continue
            pl = {"cast_candidates": it["cast_candidates"], "voice_library": lib}
            g = host.store.closure(list(refs_in(pl))) + list(self.profile.get("model_assets", []))
            s = voice.execute("voice.suggest", pl, [], [], self.profile, exact_grants=g)
            if not s["ok"]:
                F.add("voice-suggest", "blocker", f"voice.suggest failed for {ch}", error=s["error"])
                continue
            va = next(o for o in s["outputs"] if o["schema_id"] == "whisperbook.voice_assignment")
            payload = {"reading_book": self.reading_ref, "segmentation": it["segmentation"], "attribution": it["attribution"], "voice_assignment": va}
            res = cp.execute("conductor.plan", payload, [], [LANG, SLICE], PLAN_PROFILE, exact_grants=list(refs_in(payload)))
            if not res["ok"]:
                F.add("conductor-plan", "blocker", f"conductor.plan failed for {ch}", error=res["error"])
                cond.errors.append({"plan": ch, "response": res["error"]})
                continue
            sc = next(o for o in res["outputs"] if o["schema_id"] == "whisperbook.script")
            self.cond.ctx = {"phase": "plan", "chapter": order[ch] + 1}
            r = cond.command("accept_artifacts", {"artifacts": [sc], "input_artifacts": host.store.closure([sc])})
            self.plan_times[ch] = cond.log[-1]["secs"]
            if not r["accepted"]:
                F.add("accept-script", "blocker", f"conductor refused its own Script for {ch}", error=r["error"])
            self.script_refs[ch] = sc
            say(f"  {ch}: script accepted={r['accepted']} {self.plan_times[ch]:.2f}s")
        cond.ctx = {}

    # -------------------------------------------------- derived data from the artefacts
    def analysis_stats(self):
        """Per prefix: candidates, named candidates; per chapter: spoken lines by speaker kind and by candidate label."""
        host = self.host
        order = {c["chapter_id"]: i + 1 for i, c in enumerate(self.reading_doc["chapters"])}
        kinds: dict[str, str] = {}
        stats, lines = {}, {}
        self.cands: dict[int, dict] = {}       # chapter -> candidate_id -> {labels, evidence, named}
        self.decisions: dict[int, dict] = {}   # chapter -> span_id -> decision
        self.spans: dict[int, dict] = {}       # chapter -> span_id -> span
        self.mention_texts: dict[str, str] = {}
        for it in self.ready:
            k = order[it["chapter_id"]]
            cs = host.store.json(it["cast_candidates"])
            for m in cs["mention_sets"]:
                if m["sha256"] not in kinds:
                    md = host.store.json(m)
                    kinds[m["sha256"]] = True
                    for mm in md["mentions"]:
                        kinds[mm["mention_id"]] = mm["kind"]
                        self.mention_texts[mm["mention_id"]] = mm["text"]
            cd = {}
            for c in cs["candidates"]:
                ev = [e["mention_id"] for e in c["evidence"]]
                cd[c["candidate_id"]] = {"labels": c["labels"], "n_evidence": len(ev), "named": any(kinds.get(e) == "name" for e in ev),
                                         "evidence_texts": collections.Counter(self.mention_texts.get(e, "?") for e in ev)}
            self.cands[k] = cd
            att = host.store.json(it["attribution"])
            seg = host.store.json(it["segmentation"])
            self.spans[k] = {s["span_id"]: s for s in seg["spans"]}
            self.decisions[k] = {d["span_id"]: d for d in att["decisions"]}
            kc = collections.Counter(kinds.get(e["mention_id"]) for c in cs["candidates"] for e in c["evidence"])
            stats[k] = {"candidates": len(cd), "named": sum(1 for c in cd.values() if c["named"]), "mention_sets": len(cs["mention_sets"]), "evidence_kinds": dict(kc),
                        "speaking_candidates": len({d.get("candidate_id") for d in att["decisions"] if d["speaker_kind"] == "candidate" and self.spans[k][d["span_id"]]["kind"] == "dialogue"})}
        self.R["analysis_per_prefix"] = stats
        # dialogue lines by outcome
        out = {}
        for k in sorted(self.decisions):
            c = collections.Counter()
            for sid, sp in self.spans[k].items():
                if sp["kind"] != "dialogue":
                    continue
                c[self.decisions[k][sid]["speaker_kind"]] += 1
            out[k] = dict(c)
        self.R["dialogue_lines_by_speaker_kind"] = out

    def cl(self, root):
        """Transitive grant closure of one artefact, memoised (the host's job; the store is content addressed so it never changes)."""
        k = root["sha256"]
        if k in self._cl:
            return self._cl[k]
        out, seen = [root], {ref_id(root)}
        if root["media_type"] == "application/json" and self.host.store.has(root):
            for child in refs_in(json.loads(self.host.store.read(root))):
                for g in self.cl(child):
                    if ref_id(g) not in seen:
                        seen.add(ref_id(g))
                        out.append(g)
        self._cl[k] = out
        return out

    def closure_of(self, roots):
        out, seen = [], set()
        for r in roots:
            for g in self.cl(r):
                if ref_id(g) not in seen:
                    seen.add(ref_id(g))
                    out.append(g)
        return out

    # -------------------------------------------------- the listener
    def line_pos(self, snap_u):
        """Source offsets (start, end) of an utterance."""
        a = self.to_source(snap_u["block_id"], snap_u["range"]["start"])
        b = self.to_source(snap_u["block_id"], snap_u["range"]["end"], end=True)
        return a, b

    def hear(self, u, item, snapshot_chars):
        host, cond = self.host, self.cond
        voice = host.procs["voice"]
        res = voice.execute("voice.prepare", item["payload"], [], item.get("required_features", []), item["execution_profile"],
                            exact_grants=voice_grants_prepare(host, item["payload"], item["execution_profile"]))
        if not res["ok"]:
            cond.errors.append({"stage": "voice.prepare", "line": u["text"][:60], "error": res["error"], "payload": item["payload"]})
            return "prepare-failed"
        rr = next(o for o in res["outputs"] if o["schema_id"] == "whisperbook.render_request")
        render = host.store.json(rr)
        r = cond.command("accept_artifacts", {"artifacts": [rr], "input_artifacts": self.closure_of([rr])})
        if not r["accepted"]:
            return "render-refused:" + r["error"]["message"][:60]
        take, frames = standin_take(host, rr, render)
        r = cond.command("adopt_take", {"logical_utterance_id": u["logical_utterance_id"], "take": take, "derivation_key": render["settings"]["effective_key"],
                                        "quality": {"accepted": True, "diagnostic": False, "reason": "stand-in silent PCM take; simulation of listening, not audio"},
                                        "input_artifacts": self.closure_of([take, rr])})
        if not r["accepted"]:
            return "adopt-refused:" + r["error"]["message"][:80]
        r = cond.command("record_playback", {"logical_utterance_id": u["logical_utterance_id"], "take": take, "start_frame": 0, "end_frame": frames})
        if not r["accepted"]:
            return "record-refused:" + r["error"]["message"][:80]
        return "ok"

    def listen(self):
        say("--- listening, chapter by chapter")
        host, cond = self.host, self.cond
        chap_ids = [c["chapter_id"] for c in self.reading_doc["chapters"]]
        self.snaps: dict[str, dict] = {}   # label -> condensed snapshot
        self.stability: list[dict] = []
        self.refusals: collections.Counter = collections.Counter()
        for k in range(1, self.N + 1):
            ch = chap_ids[k - 1]
            if self.run == "progressive":
                cond.ctx = {"phase": "plan", "chapter": k}
                self.plan(only=[ch])
            cond.ctx = {"phase": "listen", "chapter": k}
            s0 = cond.observe(validate=not self.first_snapshot_validated)
            self.first_snapshot_validated = True
            self.record_snapshot(f"start-{k}", s0, k)
            w = cond.work()
            items = {i["logical_utterance_id"]: i for i in w["work"] if i["operation_id"] == "voice.prepare"}
            lines = [u for u in s0["utterances"] if u["chapter_id"] == ch and u["included"] and (self.args.hear == "all" or u["logical_character_id"] not in NOT_CHARACTERS)]
            say(f"  chapter {k}: hearing {len(lines)} lines")
            t0 = time.perf_counter()
            for u in lines:
                item = items.get(u["logical_utterance_id"])
                if not item:
                    self.refusals["no-work-item"] += 1
                    continue
                n_before = len(cond.errors)
                out = self.hear(u, item, None)
                if out != "ok":
                    # state moved under us (e.g. a speaker or voice changed): fetch fresh work once and retry
                    self.refusals[out.split(":")[0]] += 1
                    w = cond.work()
                    items = {i["logical_utterance_id"]: i for i in w["work"] if i["operation_id"] == "voice.prepare"}
                    item = items.get(u["logical_utterance_id"])
                    out2 = self.hear(u, item, None) if item else "no-work-item"
                    self.R.setdefault("hear_retries", []).append({"chapter": k, "line": u["text"][:60], "first": out, "retry": out2})
                    if out2 != "ok":
                        continue
                a, b = self.line_pos(u)
                self.p_end = max(self.p_end, b or 0)
                self.heard_order.append(u["logical_utterance_id"])
                self.heard_rec[u["logical_utterance_id"]] = {"chapter": k, "text": u["text"][:50], "start_speaker": u["logical_character_id"], "start_voice": u["voice_id"], "src_end": b}
            hear_secs = time.perf_counter() - t0
            cond.ctx = {"phase": "chapter-end", "chapter": k}
            s1 = cond.observe()
            self.record_snapshot(f"end-{k}", s1, k, hear_secs=hear_secs)
            if self.run == "accept-all":
                self.accept_all(k)
        cond.ctx = {}

    def accept_all(self, k):
        """The simulated listener accepts every proposal the conductor shows: merge_characters, until none is shown."""
        cond = self.cond
        asked = 0
        for rnd in range(30):
            snap = cond.observe()
            props = snap.get("identity_proposals") or []
            if rnd > 0:
                self.record_snapshot(f"end-{k}-after-merge-{rnd}", snap, k)
            if not props:
                break
            for p in props:
                parties = p["parties"]
                acc = [x for x in parties if x["accepted"]]
                into = (acc[0] if acc else parties[0])["logical_character_id"]
                frm = next(x["logical_character_id"] for x in parties if x["logical_character_id"] != into)
                cond.ctx = {"phase": "accept-proposal", "chapter": k}
                r = cond.command("merge_characters", {"logical_character_id": frm, "into_logical_character_id": into})
                asked += 1
                self.merges.append({"chapter": k, "basis": p.get("basis"), "label": p.get("label"), "from": frm, "into": into, "accepted": r["accepted"], "secs": cond.log[-1]["secs"],
                                    "affected": len((r.get("result") or {}).get("affected_utterance_ids", [])) if r["accepted"] else 0,
                                    "affected_ids": (r.get("result") or {}).get("affected_utterance_ids", []) if r["accepted"] else [],
                                    "error": None if r["accepted"] else r["error"]})
        self.chapters[k - 1]["questions_asked"] = asked

    # -------------------------------------------------- snapshot analysis
    def record_snapshot(self, label, s, k, hear_secs=None):
        """Condense a snapshot and run the spoiler and stability checks against the furthest heard position."""
        chars = s.get("characters", {})
        proposals = s.get("identity_proposals") or []
        utt = {u["logical_utterance_id"]: (u["logical_character_id"], u["voice_id"], u["chapter_id"]) for u in s["utterances"]}
        derived = {u["logical_character_id"] for u in s["utterances"] if u["logical_character_id"] not in NOT_CHARACTERS and u["logical_character_id"] not in chars}
        order = {c["chapter_id"]: i + 1 for i, c in enumerate(self.reading_doc["chapters"])}
        derived_heard_chs = {u["logical_character_id"] for u in s["utterances"] if u["logical_character_id"] not in NOT_CHARACTERS and u["logical_character_id"] not in chars and order[u["chapter_id"]] <= k}
        rec = {"label": label, "chapter": k, "revision": s["revision"], "accepted_characters": len(chars), "derived_identities_book": len(derived),
               "derived_identities_up_to_chapter": len(derived_heard_chs), "proposals_visible": len(proposals), "hear_secs": hear_secs,
               "heard_lines_so_far": sum(1 for u in s["utterances"] if u["heard_complete"])}
        rec["characters"] = {cid: {"aliases": c.get("aliases"), "voice_id": c.get("voice_id"), "n_anchors": len(c.get("anchors", [])), "keys": sorted(c.keys())} for cid, c in chars.items()}
        keyset = set()
        for p in proposals:
            keyset.add((p.get("basis"), tuple(sorted(x["logical_character_id"] for x in p["parties"]))))
        rec["proposals_new"] = len(keyset - self.prev_proposals)
        if label.startswith("end-") and "after-merge" not in label:
            self.prev_proposals |= keyset
        rec["proposals"] = [{"basis": p.get("basis"), "label": p.get("label"), "parties": p["parties"], "n_evidence": len(p.get("evidence", [])), "keys": sorted(p.keys())} for p in proposals]
        # ---- spoiler check against the furthest heard position
        P = self.p_end
        problems = []
        low_src = self.src_bytes[:P].decode(errors="ignore").casefold()

        def scan(obj, where):
            if isinstance(obj, dict):
                r = obj.get("range")
                if isinstance(r, dict) and "start" in r and "end" in r and r["end"] > P:
                    problems.append({"where": where, "what": "anchor_beyond_heard", "range": r, "text": obj.get("text")})
                for kk, v in obj.items():
                    if kk in ("aliases", "labels") and isinstance(v, list):
                        for lab in v:
                            if isinstance(lab, str) and lab.casefold() not in low_src:
                                problems.append({"where": where, "what": "label_not_in_heard_text", "label": lab})
                    elif kk == "label" and isinstance(v, str) and v.casefold() not in low_src:
                        problems.append({"where": where, "what": "label_not_in_heard_text", "label": v})
                    else:
                        scan(v, where + "/" + str(kk))
            elif isinstance(obj, list):
                for i, v in enumerate(obj):
                    scan(v, where + f"[{i}]")

        if True:
            for key in ("characters", "cast_snapshot", "identity_proposals", "candidate_bindings", "candidate_proposals", "cast_proposal"):
                scan(s.get(key), key)
            # a proposal party whose every line lies beyond the heard position
            first_pos = {}
            for u in s["utterances"]:
                cid = u["logical_character_id"]
                if cid in NOT_CHARACTERS:
                    continue
                a, _ = self.line_pos(u)
                if a is not None and (cid not in first_pos or a < first_pos[cid]):
                    first_pos[cid] = a
            for i, p in enumerate(proposals):
                for x in p["parties"]:
                    fp = first_pos.get(x["logical_character_id"])
                    if fp is not None and fp >= P:
                        problems.append({"where": f"identity_proposals[{i}]", "what": "party_has_no_line_in_heard_text", "party": x["logical_character_id"], "first_line_at": fp, "heard_to": P})
        rec["heard_to_source_offset"] = P
        rec["spoiler_problems"] = problems
        # ---- stability: every heard line's (speaker, voice) against how it was first met
        changes = []
        for lu, h in self.heard_rec.items():
            cur = utt.get(lu)
            if cur is None:
                changes.append({"line": h["text"], "what": "line_missing"})
                continue
            if (cur[0], cur[1]) != (h["start_speaker"], h["start_voice"]):
                changes.append({"lu": lu, "line": h["text"], "chapter_heard": h["chapter"], "from": [h["start_speaker"], h["start_voice"]], "to": [cur[0], cur[1]]})
        rec["heard_lines_changed_since_heard"] = changes
        # accepted characters' own voice
        rec["character_voices"] = {cid: c.get("voice_id") for cid, c in chars.items()}
        # the voices of the lines each accepted character speaks (all chapters, heard or not)
        vo = collections.defaultdict(set)
        for lu, (cid, vid, _) in utt.items():
            if cid in chars:
                vo[cid].add(vid)
        rec["accepted_char_line_voices"] = {cid: sorted(v) for cid, v in vo.items()}
        self.snaps[label] = {"utt": utt, "chars": {cid: c.get("voice_id") for cid, c in chars.items()}}
        self.snaps_meta.append(rec)
        if label.startswith("end-") and "after-merge" not in label:
            self.chapters[k - 1].update({"candidates": self.R["analysis_per_prefix"][k]["candidates"], "named": self.R["analysis_per_prefix"][k]["named"],
                                         "accepted": rec["accepted_characters"], "derived": rec["derived_identities_book"], "derived_to_here": rec["derived_identities_up_to_chapter"],
                                         "proposals": rec["proposals_visible"], "proposals_new": rec["proposals_new"],
                                         "spoiler_problems": len(problems), "changed": len(changes)})
        self.last_snapshot_utts = s["utterances"]
        self.last_chars = chars

    # -------------------------------------------------- post analysis
    def finish(self):
        """Voice stability over the whole run, recurrence, quality, cost."""
        cond = self.cond
        R = self.R
        chap_ids = [c["chapter_id"] for c in self.reading_doc["chapters"]]
        order = {c: i + 1 for i, c in enumerate(chap_ids)}
        # --- merge-caused vs spontaneous changes
        merge_affected = {i for m in self.merges for i in m["affected_ids"]}
        spont, by_merge = [], []
        for rec in self.snaps_meta:
            for c in rec["heard_lines_changed_since_heard"]:
                (by_merge if c.get("lu") in merge_affected else spont).append({"snapshot": rec["label"], **c})
        # a heard line may be reported at many later snapshots: keep the first of each
        def uniq(xs):
            seen, out = set(), []
            for x in xs:
                key = (x.get("lu"), tuple(x.get("to", [])))
                if key not in seen:
                    seen.add(key)
                    out.append(x)
            return out
        spont, by_merge = uniq(spont), uniq(by_merge)
        char_voice_changes = []
        seen_voice: dict[str, tuple] = {}
        for rec in self.snaps_meta:
            for cid, v in rec["character_voices"].items():
                if cid in seen_voice and seen_voice[cid][0] != v:
                    char_voice_changes.append({"character": cid, "from": seen_voice[cid][0], "to": v, "at": rec["label"]})
                seen_voice.setdefault(cid, (v, rec["label"]))
        multi_voice = {}
        for rec in self.snaps_meta:
            for cid, v in rec["accepted_char_line_voices"].items():
                if len(v) > 1 and cid not in multi_voice:
                    multi_voice[cid] = {"first_seen_at": rec["label"], "voices": v}
        R["stability"] = {"heard_lines": len(self.heard_rec), "lines_changed_without_command": len(spont), "lines_changed_by_merge_command": len(by_merge),
                          "accepted_character_voice_changes": char_voice_changes, "accepted_characters_whose_lines_ever_used_more_than_one_voice": multi_voice,
                          "spontaneous_samples": spont[:12], "merge_samples": by_merge[:6]}
        R["snapshots"] = [{k: v for k, v in r.items() if k not in ("characters",)} for r in self.snaps_meta]
        R["characters_end"] = self.snaps_meta[-1]["characters"]
        R["merges"] = [{k: v for k, v in m.items() if k != "affected_ids"} for m in self.merges]
        R["questions_total"] = len(self.merges)
        R["hear_refusals"] = dict(self.refusals)
        # --- recurrence: a "name" is the label of the candidate a chapter's own analysis gave the line; look at the
        #     identities and voices those lines had when heard (and in the final state)
        utt_end = {u["logical_utterance_id"]: u for u in self.last_snapshot_utts}
        by_script = {ch: self.host.store.json(sref) for ch, sref in self.script_refs.items()}
        R["script_utterance_keys"] = sorted(next(iter(by_script.values()))["utterances"][0].keys())
        line_name = {}
        for k in range(1, self.N + 1):
            for su in by_script[chap_ids[k - 1]]["utterances"]:
                if su.get("speaker_kind") == "candidate":
                    cid = su.get("candidate_id")
                    lab = (self.cands[k].get(cid) or {}).get("labels") or ["?"]
                    line_name[su["utterance_id"]] = (k, cid, lab[0])
        self.line_name = line_name
        new_e = lambda: {"ids": set(), "voices": set(), "lines": 0}
        heard_by_name = collections.defaultdict(lambda: collections.defaultdict(new_e))
        final_by_name = collections.defaultdict(lambda: collections.defaultdict(new_e))
        for lu, u in utt_end.items():
            nm = line_name.get(u["script_utterance_id"])
            if not nm or not u["included"]:
                continue
            k, cid, lab = nm
            h = self.heard_rec.get(lu)
            if h:
                e = heard_by_name[lab][k]
                e["ids"].add(h["start_speaker"]); e["voices"].add(h["start_voice"]); e["lines"] += 1
            e = final_by_name[lab][k]
            e["ids"].add(u["logical_character_id"]); e["voices"].add(u["voice_id"]); e["lines"] += 1
        tot = {lab: sum(v["lines"] for v in d.values()) for lab, d in final_by_name.items()}
        top = sorted(tot, key=lambda x: -tot[x])[:15]
        rec_tab = []
        for lab in top:
            d, fd = heard_by_name[lab], final_by_name[lab]
            union = lambda dd, attr: set().union(*[dd[k][attr] for k in dd]) if dd else set()

            def stable_from(attr):
                chs = sorted(d)
                for c in chs:
                    if len(set().union(*[d[kk][attr] for kk in chs if kk >= c])) == 1:
                        return c
                return None
            rec_tab.append({"name": lab, "lines": tot[lab], "lines_heard": sum(v["lines"] for v in d.values()), "chapters_with_lines": sorted(fd),
                            "identities_heard": len(union(d, "ids")), "voices_heard": len(union(d, "voices")),
                            "identities_final_state": len(union(fd, "ids")), "voices_final_state": len(union(fd, "voices")),
                            "identity_stable_from_chapter": stable_from("ids"), "voice_stable_from_chapter": stable_from("voices"),
                            "per_chapter": {k: {"identities": len(d[k]["ids"]), "voices": len(d[k]["voices"]), "lines": d[k]["lines"]} for k in sorted(d)}})
        R["recurrence"] = rec_tab
        # --- quality dump of the biggest candidates (labels, lines); judgement is applied afterwards
        cand_lines = collections.defaultdict(lambda: {"lines": 0, "labels": None, "samples": [], "chapters": collections.Counter(), "evidence": collections.Counter(), "n_evidence_last": 0, "named": False})
        for k in range(1, self.N + 1):
            ch = chap_ids[k - 1]
            su_by_id = {su["utterance_id"]: su for su in by_script[ch]["utterances"]}
            for su in su_by_id.values():
                if su.get("speaker_kind") == "candidate":
                    cid = su["candidate_id"]
                    c = self.cands[k].get(cid) or {"labels": ["?"], "evidence_texts": collections.Counter(), "n_evidence": 0, "named": False}
                    e = cand_lines[cid]
                    e["lines"] += 1
                    e["labels"] = c["labels"]
                    e["chapters"][k] += 1
                    e["named"] = e["named"] or c["named"]
                    if len(e["samples"]) < 6:
                        e["samples"].append((k, su["text"][:110]))
        for k in range(self.N, 0, -1):
            for cid, c in self.cands[k].items():
                if cid in cand_lines and not cand_lines[cid]["n_evidence_last"]:
                    cand_lines[cid]["n_evidence_last"] = c["n_evidence"]
                    cand_lines[cid]["evidence"] = c["evidence_texts"]
                    cand_lines[cid]["labels"] = c["labels"]
        total_dialogue = sum(sum(v.values()) for v in R["dialogue_lines_by_speaker_kind"].values())
        R["candidate_lines"] = sorted(
            [{"candidate_id": cid, "labels": v["labels"], "lines": v["lines"], "evidence_in_last_prefix": v["n_evidence_last"], "named": v["named"],
              "chapters": dict(sorted(v["chapters"].items())), "evidence_texts": dict(v["evidence"].most_common(8)), "samples": v["samples"]} for cid, v in cand_lines.items()],
            key=lambda x: -x["lines"])
        R["dialogue_total"] = total_dialogue
        # --- cost
        R["cost"] = self.cost()

    def cost(self):
        cond = self.cond
        out = {}
        out["cast_secs"] = {f"{op}:{ch}": round(v, 3) for (op, ch), v in self.cast_times.items() if v is not None}
        out["adopt_analysis_secs"] = {f"{op}:{ch}": round(v, 3) for (op, ch), v in self.adopt_times.items()}
        out["accept_script_secs"] = {ch: round(v, 3) for ch, v in self.plan_times.items()}
        per = collections.defaultdict(lambda: collections.defaultdict(list))
        for r in cond.log:
            if r.get("phase") in ("listen", "chapter-end", "accept-proposal"):
                per[r["chapter"]][r["type"]].append(r["secs"])
        out["listen_commands_by_chapter"] = {k: {t: {"n": len(v), "mean": round(sum(v) / len(v), 3), "max": round(max(v), 3)} for t, v in d.items()} for k, d in sorted(per.items())}
        over = [{"type": r["type"], "secs": round(r["secs"], 2), "phase": r.get("phase"), "chapter": r.get("chapter")} for r in cond.log if r["secs"] > 1.0]
        out["commands_over_one_second"] = collections.Counter((o["type"], o["phase"]) for o in over)
        out["commands_over_one_second"] = {f"{a}/{b}": n for (a, b), n in out["commands_over_one_second"].items()}
        out["slowest"] = sorted(over, key=lambda x: -x["secs"])[:8]
        out["observe_secs_by_chapter"] = {k: [round(r["secs"], 2) for r in cond.log if r["type"] == "observe" and r.get("chapter") == k][:3] for k in range(1, self.N + 1)}
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--books", default="en,fr")
    ap.add_argument("--runs", default="main,accept-all")
    ap.add_argument("--chapters", type=int, default=12)
    ap.add_argument("--hear", default="all", choices=["all", "speakers"], help="all: every included line is heard, in order (default); speakers: only character-spoken lines (labels heard in narration tags are then missed)")
    ap.add_argument("--work", default=None)
    ap.add_argument("--out", default=str(HERE / "results"))
    ap.add_argument("--debug", action="store_true", help="use the debug builds (default: release)")
    ap.add_argument("--cast-profile", default="default", help="cast profile id from `whisperbook-cast describe`; a profile with a model needs WB_CAST_MODEL=<path to the exact model file>")
    args = ap.parse_args()
    use_binaries(args.debug)
    import tempfile
    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="wb-books-"))
    work.mkdir(parents=True, exist_ok=True)
    say(f"work dir: {work}")
    import books_text
    texts = {}
    meta = {}
    for name, fn in (("en", books_text.english), ("fr", books_text.french), ("frd", books_text.french_dashes)):
        text, m = fn(args.chapters)
        texts[name] = text
        meta[name] = m | {"bytes": len(text.encode()), "words": len(text.split())}
        (HERE / "books").mkdir(exist_ok=True)
        (HERE / "books" / f"book_{name}_{args.chapters}.txt").write_text(text, encoding="utf-8")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    results = {"args": vars(args), "texts": meta, "sessions": {}}
    for book in args.books.split(","):
        for run in args.runs.split(","):
            t0 = time.time()
            S = Session(book, run, args, work, texts)
            try:
                S.setup()
                S.analyse()
                if run != "progressive":
                    S.plan()
                else:
                    S.plan_times, S.script_refs = {}, {}
                S.analysis_stats()
                S.listen()
                S.finish()
            except Exception as e:  # a crash is a result
                import traceback
                traceback.print_exc()
                S.R["crash"] = repr(e)
                S.cond.errors.append({"crash": repr(e), "trace": traceback.format_exc()[-1500:]})
            S.R["wall_secs"] = round(time.time() - t0, 1)
            S.R["errors"] = S.cond.errors
            S.R["findings"] = S.F.items
            results["sessions"][f"{book}-{run}"] = S.R
            (out / f"books-{book}-{run}.json").write_text(json.dumps({"args": vars(args), "texts": meta, "session": S.R}, indent=1, ensure_ascii=False, default=str))
            say(f"  {book}/{run} done in {S.R['wall_secs']}s; errors {len(S.cond.errors)}")
    wt = {}
    for n, d in (("contract", "contracts-round-4"), ("document", "document-block-language"), ("cast", "cast-chapter-slices"), ("voice", "voice-utterance-language"), ("conductor", "conductor-slices-language")):
        g = lambda *a: _sp.run(["git", "-C", str(WT / d), *a], capture_output=True, text=True).stdout.strip()
        wt[n] = {"head": g("rev-parse", "--short", "HEAD"), "git_status_short": g("status", "--short")}
    results["worktrees"] = wt
    (out / f"books-worktrees-{'-'.join(args.books.split(','))}-{'-'.join(args.runs.split(','))}.json").write_text(json.dumps(wt, indent=1))
    say(f"results written to {out}")


if __name__ == "__main__":
    main()
