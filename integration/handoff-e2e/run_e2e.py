#!/usr/bin/env python3
"""End-to-end integration check of the five handoff/* processors, round 2 (testing only).

Run with the contracts venv:
  PYTHONDONTWRITEBYTECODE=1 /Users/chakib/Documents/code/ai/whisperbook-contracts/.venv/bin/python run_e2e.py
See README.md.  Nothing in the processor worktrees is modified.

Scenarios (each a fresh book, fresh stores):
  slice       tagged French book, reading v2, Cast in slice mode, Script v2, diagnostic voice: steps a-e
  whole-v1    reading v1, Cast whole-book, Script v1 (the old path)
  whole-v2    reading v2 with a Cast that cannot use slices: expected explicit `unavailable`, nothing planned
  piper-read-as   tagged French book, voice pinned to the French-only Piper entry: read_as rule, as far as voice.prepare
  piper-blocked   English book with French passages, same Piper entry: voice work must be withheld
No round-1 workaround remains: every grant is the conductor's own, every artefact is the processor's own.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from wbhost import BIN, Conductor, Findings, Host, enable_identity, jcs, key_of, ref_id, refs_in, schema_errors  # noqa: E402

# The document adapter versions are read from the binary under test: its current version, and the prior one it
# still accepts (1.1.0 and 1.0.0 on the builds before the rebase onto Document 1.1.0; 1.2.0 and 1.1.0 after it;
# 1.3.0, 1.2.0 and 1.1.0 from Document 1.3.0). "Prior" here means the newest entry of document.prepare that does
# not honour block language, which is what the negative scenario needs; it is not simply "the one after current".
_DOC_DESC = json.loads(subprocess.run([str(BIN["document"]), "describe"], capture_output=True, text=True, check=True).stdout)
DOC_VERSION = _DOC_DESC["adapter_version"]
DOC_PRIOR_VERSION = next(p["adapter_version"] for o in _DOC_DESC["operations"] if o["operation_id"] == "document.prepare"
                         for p in o["profiles"] if "reading.block_language.v1" not in p["features"])
DOC_PROFILE = {"profile_id": "default", "adapter_id": "whisperbook-document", "adapter_version": DOC_VERSION, "model_assets": [], "settings": {}}
CAST_PROFILE = {"profile_id": "default", "adapter_id": "whisperbook-cast", "adapter_version": "1.0.0", "model_assets": [], "settings": {}}
DIAG_PROFILE = {"profile_id": "diagnostic-v1", "adapter_id": "whisperbook-voice", "adapter_version": "1.1.0", "model_assets": [], "settings": {}}
PLAN_PROFILE = {"profile_id": "default", "adapter_id": "whisperbook-conductor", "adapter_version": "1.0.0", "model_assets": [], "settings": {}}
LANG = "reading.block_language.v1"
SLICE = "cast.chapter_slice.v1"
NAMES = {"Marie": "char-marie", "Pierre": "char-pierre", "Alice": "char-alice", "Tom": "char-tom"}

RESULTS: dict = {"scenarios": {}}


def exec_profile(entry):
    """A capability profile entry minus its capability-only fields is the execution profile."""
    return {k: v for k, v in entry.items() if k not in ("languages", "features")}


def say(msg):
    print(msg, flush=True)


def utf8_slice(text, r):
    return text.encode()[r["start"]:r["end"]].decode()


def block_language_at(reading, block, start, end):
    lang = block.get("language", reading["language"])
    per = [lang] * len(block["text"].encode())
    for lr in block.get("language_ranges", []):
        for i in range(lr["range"]["start"], lr["range"]["end"]):
            per[i] = lr["language"]
    langs = set(per[start:end])
    return langs.pop() if len(langs) == 1 else None


def expected_language(reading, block_id, rng):
    b = next(x for x in reading["blocks"] if x["block_id"] == block_id)
    return block_language_at(reading, b, rng["start"], rng["end"])


# ---------------------------------------------------------------- dereferenced grant sets (docs/payloads.md)
def prepare_set(host, script_ref):
    s = host.store.json(script_ref)
    refs = [script_ref, s["reading_book"], s["voice_assignment"]]
    if s.get("pronunciations"):
        refs.append(s["pronunciations"])
    refs.append(host.store.json(s["voice_assignment"])["voice_library"])
    return refs


def voice_grants(host, op, payload, profile):
    if op == "voice.prepare":
        refs = prepare_set(host, payload["script"])
    elif op == "voice.synthesize":
        rr = host.store.json(payload["render_request"])
        refs = [payload["render_request"]] + prepare_set(host, rr["script"])
    elif op == "voice.timing":
        tk = host.store.json(payload["take"])
        refs = [payload["take"], payload["render_request"], tk["audio"]]
    elif op == "voice.suggest":
        refs = host.store.closure(list(refs_in(payload)))
    else:
        raise ValueError(op)
    refs = refs + list(profile.get("model_assets", []))
    out, seen = [], set()
    for r in refs:
        if ref_id(r) not in seen:
            seen.add(ref_id(r))
            out.append(r)
    return out


def expected_cast_grants(host, op, payload, mode):
    if mode == "whole_book" or op in ("cast.reconcile", "cast.describe"):
        return host.store.closure(list(refs_in(payload)))
    refs = list(refs_in(payload))
    if op == "cast.attribute":
        refs += host.store.json(payload["cast_candidates"])["mention_sets"]
    return refs


def same_set(a, b):
    return {ref_id(x) for x in a} == {ref_id(x) for x in b}


# ---------------------------------------------------------------- pipeline pieces
def doc_pipeline(host, text, name, features, language="fr"):
    d = host.procs["document"]
    g = lambda *r: list(r)
    cap = d.execute("document.capture", {"content_utf8": text, "media_type": "text/plain", "source_name": name, "language": language}, [], [], DOC_PROFILE, label=f"capture-{name}", exact_grants=[])
    if not cap["ok"]:
        return None
    snap = next(o for o in cap["outputs"] if o["schema_id"] == "whisperbook.source_snapshot")
    ext = d.execute("document.extract", {"source_snapshot": snap}, [], [], DOC_PROFILE, label=f"extract-{name}", exact_grants=host.store.closure([snap]))
    if not ext["ok"]:
        return None
    raw = next(o for o in ext["outputs"] if o["schema_id"] == "whisperbook.raw_book")
    prep = d.execute("document.prepare", {"raw_book": raw, "language": language}, [], features, DOC_PROFILE, label=f"prepare-{name}", exact_grants=host.store.closure([raw]))
    if not prep["ok"]:
        return {"snapshot": snap, "raw": raw, "prepare": prep, "reading": None}
    reading = next(o for o in prep["outputs"] if o["schema_id"] == "whisperbook.reading_book")
    host.check_store_json(reading, f"reading {name}")
    return {"snapshot": snap, "raw": raw, "prepare": prep, "reading": reading}


def step_a(host, F, text, features, S, language="fr"):
    say("\n--- a. document capture -> extract -> prepare" + (" (language feature)" if features else " (no feature)"))
    out = doc_pipeline(host, text, "book.txt", features, language)
    if not out or not out["reading"]:
        F.add("a-fail", "blocker", "document pipeline failed", detail=out and out["prepare"].get("error"))
        S["a"] = {"ok": False}
        return None
    rb = host.store.json(out["reading"])
    tb, tr = [], []
    for b in rb["blocks"]:
        if "language" in b:
            tb.append({"block": b["block_id"], "language": b["language"], "text": b["text"][:70]})
        for lr in b.get("language_ranges", []):
            tr.append({"block": b["block_id"], "range": lr["range"], "language": lr["language"], "text": utf8_slice(b["text"], lr["range"])[:70]})
    S["a"] = {"ok": True, "reading_schema_version": rb["schema_version"], "blocks": len(rb["blocks"]), "chapters": [c["chapter_id"] for c in rb["chapters"]],
              "tagged_blocks": tb, "tagged_ranges": tr}
    if language == "fr":
        S["a"].update({"english_paragraph_tagged": any(t["text"].startswith("The train from Paris") for t in tb),
                       "ch1_english_quote_tagged": any("weather in London" in t["text"] for t in tr),
                       "ch2_english_quote_tagged": any("best of times" in t["text"] for t in tr),
                       "three_word_quote_untagged": not any("Good morning" in t["text"] for t in tr)})
    say(f"  reading_book v{rb['schema_version']}: {len(rb['blocks'])} blocks; tagged blocks {len(tb)}, tagged ranges {len(tr)}")
    out["rb"] = rb
    return out


def accept(host, cond, refs, label):
    for r in refs:
        host.check_store_json(r, label)
    return cond.command("accept_artifacts", {"artifacts": refs, "input_artifacts": host.store.closure(refs)})


def cast_caps_for(caps_cast, mode):
    """mode: slice = describe as is; whole = slice feature removed; v1only = reading_book 2 never advertised and no slices."""
    c = copy.deepcopy(caps_cast)
    if mode in ("whole", "noslice"):
        for op in c["operations"]:
            op["features"] = [f for f in op["features"] if f != SLICE]
            for e in op["profiles"]:
                if "features" in e:
                    e["features"] = [f for f in e["features"] if f != SLICE]
    return c


def project_slice(reading, chapter_id):
    ch = next(c for c in reading["chapters"] if c["chapter_id"] == chapter_id)
    by_id = {b["block_id"]: b for b in reading["blocks"]}
    blocks = [{k: by_id[i][k] for k in ("block_id", "text", "role", "language", "language_ranges") if k in by_id[i]} for i in ch["block_ids"]]
    return {"schema_id": "whisperbook.chapter_slice", "schema_version": 1, "chapter_id": chapter_id, "title": ch["title"], "language": reading["language"], "extent": "chapter", "blocks": blocks}


def adopt_analysis(host, cond, q, out):
    return cond.command("adopt_analysis", {"operation_id": q["request"]["operation_id"], "derivation_key": q["derivation_key"], "output": out,
                                           "input_artifacts": host.store.closure([out])})


def run_analysis(host, cond, F, S, label, reuse=False):
    """Dispatch every pending analysis request exactly as the conductor planned it; adopt each result as returned."""
    cast = host.procs["cast"]
    cache = host.__dict__.setdefault("analysis_cache", {})
    executed, adopted, rejected, rounds, reused = [], 0, [], [], []

    def done(w):
        S.setdefault("analysis_runs", []).append({"label": label, "executed": [(e["op"], e["chapter"]) for e in executed], "reused_from_cache": reused,
                                                  "adopted": adopted, "rejected": rejected, "rounds": rounds})
        return executed, w

    for rnd in range(10):
        w = cond.work()
        a = w.get("analysis") or {}
        reqs = a.get("requests", [])
        if not reqs:
            return done(w)
        mode = a.get("mode")
        rounds.append([(q["request"]["operation_id"], q.get("chapter_id") or "book") for q in reqs])
        say(f"  round {rnd} ({mode}): {rounds[-1]}")
        stuck = False
        reading = None
        for q in reqs:
            req = q["request"]
            op, ch = req["operation_id"], q.get("chapter_id") or "book"
            payload, feats = req["payload"], req["required_features"]
            missing = [r for r in refs_in(payload) if not host.store.has(r)]
            if missing:
                F.add("request-artifact-not-in-store", "contract", f"{op}: a payload artefact is not in the store although work returned", count_missing=len(missing))
            for r_ in refs_in(payload):
                host.check_store_json(r_, f"{op} payload")
            exp = expected_cast_grants(host, op, payload, mode)
            if not same_set(exp, req["input_artifacts"]):
                F.add("analysis-grants-differ", "contract", f"{op}: conductor's grants differ from the dereferenced set of payloads.md",
                      mode=mode, extra=len({ref_id(x) for x in req["input_artifacts"]} - {ref_id(x) for x in exp}), missing=len({ref_id(x) for x in exp} - {ref_id(x) for x in req["input_artifacts"]}))
            if mode == "chapter_slice" and "chapter_slice" in payload:
                reading = reading or cond.snapshot()["reading"]
                mine = project_slice(reading, q["chapter_id"])
                S.setdefault("slice_checks", []).append({"chapter": q["chapter_id"], "op": op, "bytes_equal": jcs(mine) == host.store.read(payload["chapter_slice"])})
                if jcs(mine) != host.store.read(payload["chapter_slice"]):
                    F.add("slice-projection", "blocker", "conductor's chapter_slice differs from the normative projection recomputed by the host", chapter=q["chapter_id"])
                if "reading_book" in payload or any(r["schema_id"].split(".")[-1] in ("reading_book", "raw_book", "source_snapshot", "book_revision") for r in req["input_artifacts"]):
                    F.add("slice-grant-leak", "contract", f"{op}: slice-mode request names or grants a book-level artefact")
            if reuse and (op, q["derivation_key"]) in cache:
                out = cache[(op, q["derivation_key"])]
                ar = adopt_analysis(host, cond, q, out)
                if ar["accepted"]:
                    adopted += 1
                    reused.append((op, ch))
                    continue
                F.add("reuse-rejected", "blocker", f"conductor refused a cached {op} result with an identical derivation key", error=ar["error"])
                rejected.append({"op": op, "chapter": ch, "why": "cached adopt rejected", "error": ar["error"]})
                stuck = True
                continue
            res = cast.dispatch(req, f"{label}-{op}-{ch}")
            if res["derivation_key"] != q["derivation_key"]:
                F.add("analysis-key-mismatch", "blocker", f"conductor derivation_key for {op} differs from SHA-256(JCS(projection))", conductor=q["derivation_key"], host=res["derivation_key"])
            executed.append({"op": op, "chapter": ch, "ok": res["ok"]})
            if not res["ok"]:
                F.add(f"cast-fail-{op}", "blocker", f"cast {op} failed on a conductor-planned request, grants as given", error=res["error"])
                rejected.append({"op": op, "chapter": ch, "why": "cast failed", "error": res["error"]})
                stuck = True
                continue
            out = res["outputs"][0]
            if op == "cast.reconcile":
                req_order = [m["sha256"] for m in payload["mention_sets"]]
                out_order = [m["sha256"] for m in host.store.json(out)["mention_sets"]]
                S.setdefault("reconcile_order", []).append({"label": label, "request_order_is_ascending": req_order == sorted(req_order), "output_ascending": out_order == sorted(out_order), "same_set": set(req_order) == set(out_order)})
            ar = adopt_analysis(host, cond, q, out)
            if ar["accepted"]:
                adopted += 1
                cache[(op, q["derivation_key"])] = out
            else:
                F.add(f"adopt-analysis-rejected-{op}", "blocker", f"conductor rejected cast's {op} output", error=ar["error"])
                rejected.append({"op": op, "chapter": ch, "why": "adopt rejected", "error": ar["error"]})
                stuck = True
        if stuck:
            return done(cond.work())
    return done(cond.work())


def step_b(host, cond, F, S, a, caps, cast_mode, voice_profile):
    say("\n--- b. open book, accept reading, pin cast, analyse")
    ok = cond.command("open_book", {"source_snapshot": a["snapshot"], "profile": exec_profile(voice_profile), "input_artifacts": host.store.closure([a["snapshot"]])})
    identity = enable_identity(cond)
    r = accept(host, cond, [a["reading"]], "reading")
    B = {"open_book": ok["accepted"], "identity_opt_in": identity, "accept_reading": r["accepted"], "accept_reading_error": r.get("error")}
    S["b"] = B
    say(f"  open_book {ok['accepted']}; accept reading {r['accepted']} {r.get('error') or ''}")
    if not r["accepted"]:
        F.add("b-accept-reading", "blocker", "conductor refused the reading", error=r.get("error"))
        return None
    cc = cast_caps_for(caps["cast"], cast_mode)
    r = cond.command("set_cast_processor", {"profile": exec_profile(next(p for p in cc["operations"][0]["profiles"] if p["profile_id"] == "default")), "capabilities": cc})
    B["set_cast_processor"] = {"accepted": r["accepted"], "result": r.get("result"), "error": r.get("error")}
    say(f"  set_cast_processor: {r['accepted']} {r.get('result')} {r.get('error') or ''}")
    if not r["accepted"]:
        F.add("b-set-cast", "blocker", "set_cast_processor rejected", error=r.get("error"))
        return None
    B["analysis_mode"] = (r.get("result") or {}).get("analysis_mode")
    w0 = cond.work()
    B["analysis_at_pin"] = {k: v for k, v in (w0.get("analysis") or {}).items() if k not in ("requests", "ready")}
    B["requests_planned_at_pin"] = len((w0.get("analysis") or {}).get("requests", []))
    if B["analysis_mode"] == "unavailable":
        say(f"  analysis unavailable: {B['analysis_at_pin']}; requests planned {B['requests_planned_at_pin']}")
        return w0
    executed, w = run_analysis(host, cond, F, S, "b")
    run = S["analysis_runs"][-1]
    B["requests_run"] = len(executed)
    B["by_operation"] = {}
    for e in executed:
        B["by_operation"][e["op"]] = B["by_operation"].get(e["op"], 0) + 1
    B["adopted"] = run["adopted"]
    B["rejected"] = [(x["op"], x["chapter"], x["error"]["message"] if x.get("error") else "") for x in run["rejected"]]
    B["pending_after"] = len((w.get("analysis") or {}).get("requests", []))
    B["ready_chapters"] = [x["chapter_id"] for x in (w.get("analysis") or {}).get("ready", [])]
    host.ready_first = {x["chapter_id"]: x for x in (w.get("analysis") or {}).get("ready", [])}
    return w


def check_script(host, F, script_ref, reading, tag):
    script = host.store.json(script_ref)
    host.check_artifact(script, f"script {tag}")
    bad, straddle, langs, read_as = [], [], {}, {}
    for u in script["utterances"]:
        if script["schema_version"] == 2:
            exp = expected_language(reading, u["block_id"], u["range"])
            if exp is None:
                straddle.append(u["text"][:50])
            elif exp != u["language"]:
                bad.append((u["text"][:50], u["language"], exp))
            langs[u["language"]] = langs.get(u["language"], 0) + 1
            if "read_as" in u:
                read_as[u["read_as"]] = read_as.get(u["read_as"], 0) + 1
    if bad:
        F.add("plan-language-wrong", "blocker", "conductor.plan utterance language differs from the reading_book tags", samples=bad[:3])
    if straddle:
        F.add("plan-straddle", "blocker", "conductor.plan emitted an utterance that straddles a language boundary", samples=straddle[:3])
    return {"schema_version": script["schema_version"], "utterances": len(script["utterances"]), "languages": langs, "read_as": read_as, "language_mismatches": len(bad), "straddling": len(straddle)}


def step_c(host, cond, F, S, w, plan_features, label, voice_profile, library, fallback=False, do_cast=True, ckey="c"):
    say("\n--- c. cast acceptance -> voice.suggest -> conductor.plan -> accept scripts")
    voice, cp = host.procs["voice"], host.procs["conductor"]
    ready = (w.get("analysis") or {}).get("ready", [])
    C = {"plan_features": plan_features}
    S[ckey] = C
    if not ready:
        C["blocked"] = "no analysis ready"
        return None
    cc = ready[0]["cast_candidates"]
    cands = host.store.json(cc)["candidates"]
    chars = [{"candidate_id": c["candidate_id"], "logical_character_id": NAMES[c["labels"][0]], "aliases": [c["labels"][0]]} for c in cands if c["labels"][0] in NAMES]
    if do_cast:
        accept(host, cond, [cc], "cast_candidates")
        r = cond.command("accept_cast", {"proposal": cc, "base_revision": cond.revision(), "characters": chars})
        C["accept_cast"] = {"accepted": r["accepted"], "bindings": len(chars), "error": r.get("error")}
        say(f"  accept_cast ({len(chars)} bindings): {r['accepted']} {r.get('error') or ''}")
        if not r["accepted"]:
            F.add("c-accept-cast", "blocker", "accept_cast refused real Cast candidates", error=r["error"])
            return None
    lib = host.store.put_json(library)
    host.check_store_json(lib, "voice_library")

    def assignment_for(cc_ref, tagx):
        """A voice_assignment is bound to one cast_candidates artefact; with per-prefix reconciliation every chapter has its own."""
        sug = voice.execute("voice.suggest", {"cast_candidates": cc_ref, "voice_library": lib}, [], [], voice_profile, label=f"{label}-suggest-{tagx}",
                            exact_grants=voice_grants(host, "voice.suggest", {"cast_candidates": cc_ref, "voice_library": lib}, voice_profile))
        if sug["ok"]:
            return next(o for o in sug["outputs"] if o["schema_id"] == "whisperbook.voice_assignment"), sug
        if fallback:
            F.add("c-suggest-needs-model-bytes", "note", "voice.suggest under a neural profile fails `unavailable` because the granted model assets are not in the store (no model files installed here); suggestion only compares refs",
                  error=sug["error"])
            F.workaround("voice_assignment authored by the host (siwis for candidates, tom for narrator) because voice.suggest needs the absent Piper model bytes; environment limitation, not a processor mismatch")
            cs = host.store.json(cc_ref)["candidates"]
            va_ = host.store.put_json({"schema_id": "whisperbook.voice_assignment", "schema_version": 1, "cast_candidates": cc_ref, "voice_library": lib,
                                       "assignments": [{"speaker_kind": "candidate", "candidate_id": c["candidate_id"], "voice_id": "siwis"} for c in cs], "narrator_voice_id": "tom"})
            host.check_store_json(va_, "host voice_assignment")
            return va_, sug
        return None, sug

    vas = {}
    for item in ready:
        va_i, sug = assignment_for(item["cast_candidates"], item["chapter_id"])
        if va_i is None:
            C["suggest_error"] = sug["error"]
            F.add("c-suggest", "blocker", "voice.suggest failed on real Cast candidates", error=sug["error"], scenario=label)
            return None
        vas[item["chapter_id"]] = va_i
    va = vas[ready[0]["chapter_id"]]
    C["suggest_ok"] = True
    C["assignments_per_chapter"] = len(vas)
    S["_va"] = va
    S["_ready"] = ready
    snap = cond.snapshot()
    reading_ref, reading = snap["reading_book"], snap["reading"]
    scripts, C["scripts"] = [], {}
    for item in ready:
        payload = {"reading_book": reading_ref, "segmentation": item["segmentation"], "attribution": item["attribution"], "voice_assignment": vas[item["chapter_id"]]}
        res = cp.execute("conductor.plan", payload, [], plan_features, PLAN_PROFILE, label=f"{label}-plan-{item['chapter_id']}",
                         exact_grants=list(refs_in(payload)))
        if not res["ok"]:
            F.add(f"c-plan-{item['chapter_id']}", "blocker", f"conductor.plan failed for {item['chapter_id']}, grants = payload references", error=res["error"], features=plan_features)
            C["scripts"][item["chapter_id"]] = {"error": res["error"]}
            continue
        sc = next(o for o in res["outputs"] if o["schema_id"] == "whisperbook.script")
        scripts.append(sc)
        C["scripts"][item["chapter_id"]] = check_script(host, F, sc, reading, f"{label}-{item['chapter_id']}")
    if scripts:
        r = accept(host, cond, scripts, "script")
        C["accept_scripts"] = {"accepted": r["accepted"], "error": r.get("error"), "utterances": (r.get("result") or {}).get("utterance_count")}
        say(f"  scripts planned: {[(k, v.get('utterances'), v.get('languages')) for k, v in C['scripts'].items()]}; accepted: {r['accepted']} {r.get('error') or ''}")
        if r["accepted"]:
            return cond.snapshot()
        F.add("c-accept-scripts", "blocker" if not fallback else "note", "conductor refused its own planned Scripts" + (" (Piper model bytes absent from the store)" if fallback else ""), error=r.get("error"), scenario=label)
    return None


def synthesis_projection(render, profile, features):
    settings = {k: v for k, v in render["settings"].items() if k not in ("profile_hash", "effective_key")}
    return {"operation_id": "voice.synthesize", "operation_version": 1, "engine_text": render["engine_text"], "language": render["language"],
            "voice_binding": {"engine_id": render["engine_id"], "preset_id": render["preset_id"], "model_assets": render["model_assets"]},
            "execution_profile": profile, "output_settings": settings, "context": render.get("context", []), "variant_id": render["variant_id"],
            "required_features": sorted(set(features))}


def note_error(D, stage, error, sample):
    e = D["errors"].setdefault(stage, {"count": 0, "first": error, "sample_text": sample[:80]})
    e["count"] += 1


def set_voice_caps(host, cond, caps_voice):
    return cond.command("set_voice_capabilities", {"capabilities": caps_voice})


def step_d(host, cond, F, S, label, caps_voice, *, synthesize=True, sample=None):
    say("\n--- d. set_voice_capabilities -> prepare -> synthesize -> timing -> adopt")
    voice = host.procs["voice"]
    D = {"prepared": 0, "prepare_failed": 0, "synthesized": 0, "synthesize_failed": 0, "timed": 0, "timing_failed": 0, "adopted": 0, "adopt_rejected": 0,
         "render_language_ok": 0, "render_language_bad": 0, "read_as_rendered": 0, "errors": {}}
    S["d"] = D
    r = set_voice_caps(host, cond, caps_voice)
    D["set_voice_capabilities"] = {"accepted": r["accepted"], "result": r.get("result"), "error": r.get("error")}
    if not r["accepted"]:
        F.add("d-set-voice-capabilities", "blocker", "set_voice_capabilities refused the real voice describe", error=r.get("error"))
        return None
    w = cond.work()
    D["policy"] = w.get("voice_language_policy")
    D["binding_check"] = binding_check(host, cond.snapshot())
    D["characters_with_anchors"] = {k: len(c.get("anchors", [])) for k, c in cond.snapshot().get("characters", {}).items()}
    items = [i for i in w["work"] if i["operation_id"] == "voice.prepare"]
    D["work_prepare_items"] = len(items)
    D["work_items_with_required_features"] = sum(1 for i in items if i.get("required_features"))
    say(f"  policy {D['policy']}; {len(items)} prepare items")
    if sample:
        items = items[:sample]
    snap = cond.snapshot()
    reading = snap["reading"]
    prepared = []
    for it in items:
        sref = it["payload"]["script"]
        script = host.store.json(sref)
        feats = it.get("required_features", [])
        if script["schema_version"] == 2 and LANG not in feats:
            F.add("work-item-no-feature", "contract", "voice.prepare work item for a Script v2 lacks required_features")
        res = voice.execute("voice.prepare", it["payload"], [], feats, it["execution_profile"], label=f"{label}-prepare",
                            exact_grants=voice_grants(host, "voice.prepare", it["payload"], it["execution_profile"]))
        if not res["ok"]:
            D["prepare_failed"] += 1
            note_error(D, "prepare", res["error"], it["dependency_scope"]["text"])
            continue
        D["prepared"] += 1
        rr = next(o for o in res["outputs"] if o["schema_id"] == "whisperbook.render_request")
        render = host.store.json(rr)
        su = next(u for u in script["utterances"] if u["utterance_id"] == it["script_utterance_id"])
        if script["schema_version"] == 2:
            text_lang = expected_language(reading, su["block_id"], su["range"])
            exp = su.get("read_as", su["language"])
            if su["language"] != text_lang:
                F.add("script-language-vs-reading", "blocker", "Script utterance language differs from the reading tags", sample=su["text"][:40])
        else:
            exp = None  # library language for version 1
        if exp is not None and render["language"] == exp:
            D["render_language_ok"] += 1
        elif exp is None:
            D["render_language_ok"] += 1
        else:
            D["render_language_bad"] += 1
            F.add("d-render-language", "blocker", "render_request.language differs from read_as/language of the utterance",
                  sample={"text": su["text"][:50], "expected": exp, "render": render["language"], "language": su.get("language"), "read_as": su.get("read_as")})
        if "read_as" in su:
            D["read_as_rendered"] += 1
        prepared.append((it, rr, render, su))
    if prepared:
        r = accept(host, cond, [p[1] for p in prepared], "render_request")
        D["accept_render_requests"] = {"accepted": r["accepted"], "error": r.get("error")}
        say(f"  accept {len(prepared)} render_requests: {r['accepted']} {r.get('error') or ''}")
    if not synthesize:
        say(f"  prepared {D['prepared']}/{len(items)} (render language ok {D['render_language_ok']}, bad {D['render_language_bad']}, read_as utterances {D['read_as_rendered']})")
        return w
    w = cond.work()
    synth = {i["logical_utterance_id"]: i for i in w["work"] if i["operation_id"] == "voice.synthesize"}
    D["work_synthesize_items"] = len(synth)
    km = {"total": 0, "conductor_vs_host": 0, "conductor_vs_effective_key": 0}
    for it, rr, render, su in prepared:
        s_it = synth.get(it["logical_utterance_id"])
        if not s_it:
            continue
        sp = synthesis_projection(render, s_it["execution_profile"], s_it.get("required_features", []))
        perr = schema_errors("synthesis-identity.schema.json", sp)
        if perr:
            F.add("synthesis-identity-schema", "contract", "synthesis projection violates synthesis-identity.schema.json", errors=perr)
        km["total"] += 1
        km["conductor_vs_host"] += int(key_of(sp) == s_it["wanted_key"])
        km["conductor_vs_effective_key"] += int(render["settings"].get("effective_key") == s_it["wanted_key"])
        sres = voice.execute("voice.synthesize", s_it["payload"], [], s_it.get("required_features", []), s_it["execution_profile"], label=f"{label}-synthesize",
                             exact_grants=voice_grants(host, "voice.synthesize", s_it["payload"], s_it["execution_profile"]))
        if not sres["ok"]:
            D["synthesize_failed"] += 1
            note_error(D, "synthesize", sres["error"], su["text"])
            continue
        D["synthesized"] += 1
        take = next(o for o in sres["outputs"] if o["schema_id"] == "whisperbook.take")
        tp = {"take": take, "render_request": rr}
        tres = voice.execute("voice.timing", tp, [], [], DIAG_PROFILE, label=f"{label}-timing", exact_grants=voice_grants(host, "voice.timing", tp, DIAG_PROFILE))
        if not tres["ok"]:
            D["timing_failed"] += 1
            note_error(D, "timing", tres["error"], su["text"])
            continue
        D["timed"] += 1
        timing = next(o for o in tres["outputs"] if o["schema_id"] == "whisperbook.timing")
        ar = cond.command("adopt_take", {"logical_utterance_id": it["logical_utterance_id"], "take": take, "derivation_key": s_it["wanted_key"],
                                         "timing": timing, "input_artifacts": host.store.closure([take, timing, rr]),
                                         "quality": {"accepted": True, "diagnostic": True, "reason": "diagnostic tone from diagnostic-v1; protocol test only"}})
        if ar["accepted"]:
            D["adopted"] += 1
        else:
            D["adopt_rejected"] += 1
            note_error(D, "adopt_take", ar["error"], su["text"])
    D["synthesis_key_check"] = km
    if km["total"] and km["conductor_vs_host"] != km["total"]:
        F.add("synthesis-key-mismatch", "blocker", "conductor wanted_key for voice.synthesize differs from SHA-256(JCS(synthesis-identity projection))", counts=km)
    if D["adopt_rejected"]:
        F.add("d-adopt-diagnostic", "note", "adopt_take refuses diagnostic takes by design, so no take of the diagnostic profile is adopted", error=(D["errors"].get("adopt_take") or {}).get("first"))
    say(f"  prepared {D['prepared']}/{len(items)} (language ok {D['render_language_ok']}, bad {D['render_language_bad']}); synthesized {D['synthesized']}; timed {D['timed']}; adopted {D['adopted']} (rejected {D['adopt_rejected']})")
    return w


def negatives(host, cond, F, S):
    say("\n--- negatives: feature gates and unsupported languages")
    voice, cp, doc, cast = host.procs["voice"], host.procs["conductor"], host.procs["document"], host.procs["cast"]
    N = []
    snap = cond.snapshot()

    def rec(name, res, expect):
        code = (res["error"] or {}).get("code") if not res["ok"] else "completed"
        if not res["events"] and not res["ok"]:
            code = None
        row = {"case": name, "expected": expect, "got": code, "message": (res["error"] or {}).get("message") if not res["ok"] else None, "exit": res["exit"]}
        N.append(row)
        say(f"  {name}: expected {expect}, got {code} {row['message'] or ''}")
        if code != expect:
            F.add(f"negative-{name}", "contract", f"{name}: expected error code {expect}, got {code}", message=row["message"], exit=res["exit"])

    sref = snap["script_refs"][next(iter(snap["script_refs"]))]
    script = host.store.json(sref)
    u0 = script["utterances"][1]
    pp = {"script": sref, "utterance_id": u0["utterance_id"]}
    g = voice_grants(host, "voice.prepare", pp, DIAG_PROFILE)
    rec("voice.prepare-scriptv2-without-feature", voice.execute("voice.prepare", pp, [], [], DIAG_PROFILE, label="neg-nofeature", exact_grants=g, expect_invalid=True), "invalid_input")
    forged = copy.deepcopy(script)
    forged["utterances"][1]["language"] = "de"
    forged.pop("read_as", None)
    fref = host.store.put_json(forged)
    fp = {"script": fref, "utterance_id": u0["utterance_id"]}
    rec("voice.prepare-language-de", voice.execute("voice.prepare", fp, [], [LANG], DIAG_PROFILE, label="neg-de", exact_grants=voice_grants(host, "voice.prepare", fp, DIAG_PROFILE), expect_invalid=True), "unsupported")
    ready, va = S["_ready"], S["_va"]
    reading_ref = snap["reading_book"]
    payload = {"reading_book": reading_ref, "segmentation": ready[0]["segmentation"], "attribution": ready[0]["attribution"], "voice_assignment": va}
    rec("conductor.plan-reading-v2-without-feature", cp.execute("conductor.plan", payload, [], [], PLAN_PROFILE, label="neg-plan-nofeature", exact_grants=list(refs_in(payload)), expect_invalid=True), "invalid_input")
    p100 = dict(DOC_PROFILE, adapter_version=DOC_PRIOR_VERSION)
    raw = S["_raw"]
    rec("document.prepare-feature-under-prior-profile", doc.execute("document.prepare", {"raw_book": raw, "language": "fr"}, [], [LANG], p100, label="neg-doc100", exact_grants=host.store.closure([raw]), expect_invalid=True), "unsupported")
    sl = next(q for q in S["_slice_refs"])
    rec("cast.segment-chapter_slice-without-feature", cast.execute("cast.segment", {"chapter_slice": sl, "chapter_id": "chapter-1"}, [], [], CAST_PROFILE, label="neg-cast-nofeature", exact_grants=[sl], expect_invalid=True), "invalid_input")
    rec("cast.segment-reading-v2-whole-book", cast.execute("cast.segment", {"reading_book": reading_ref, "chapter_id": "chapter-1"}, [], [], CAST_PROFILE, label="neg-cast-v2",
                                                         exact_grants=host.store.closure([reading_ref]), expect_invalid=True), "unsupported")
    S["negatives"] = N


def english_correction(host, cond, F, S, a, E):
    snap = cond.snapshot()
    raw = host.store.json(a["raw"])
    src = host.store.read(raw["source_text"]).decode()
    i = src.index("best of times")
    b0 = len(src[:i].encode())
    target = next(u for u in snap["utterances"] if "best of times" in u["original_text"])
    corr = {"correction_id": "en-finest", "logical_target_id": target["logical_utterance_id"], "kind": "text", "value": "very finest",
            "anchor": {"source_snapshot": a["snapshot"], "range": {"start": b0, "end": b0 + 4}, "quote": "best", "prefix": src[i - 12:i], "suffix": src[i + 4:i + 12]}, "made_at": "2026-11-14T10:05:00Z"}
    r = cond.command("correct", {"correction": corr})
    out = {"accepted": r["accepted"], "error": r.get("error")}
    E["e3_english_correction"] = out
    say(f"  e3 correction inside the English quote (best -> very finest): {r['accepted']} {r.get('error') or ''}")
    if not r["accepted"]:
        F.add("e3-english-correction", "blocker", "conductor rejected a text correction inside an English range", error=r.get("error"))
        return
    sn = cond.snapshot()
    ch = next(k for k, v in sn["script_refs"].items() if any("of times" in u["text"] for u in host.store.json(v)["utterances"]))
    eff_ref = sn["script_refs"][ch]
    eff = host.store.json(eff_ref)
    host.check_artifact(eff, "effective script after correction")
    proj = host.store.json(eff["reading_book"])
    host.check_artifact(proj, "projected reading after correction")
    u = next(u for u in eff["utterances"] if "of times" in u["text"])
    exp = expected_language(proj, u["block_id"], u["range"])
    out.update({"effective_text": u["text"][:60], "utterance_language": u.get("language"), "language_from_projected_reading": exp})
    if exp != u.get("language"):
        F.add("e3-language-after-correction", "blocker", "after a text correction inside an English range the Script utterance language disagrees with the projected reading", detail=out)
    pp = {"script": eff_ref, "utterance_id": u["utterance_id"]}
    res = host.procs["voice"].execute("voice.prepare", pp, [], [LANG] if eff["schema_version"] == 2 else [], DIAG_PROFILE, label="e3-prepare",
                                      exact_grants=voice_grants(host, "voice.prepare", pp, DIAG_PROFILE))
    out["voice_prepare_ok"] = res["ok"]
    if res["ok"]:
        rr = host.store.json(next(o for o in res["outputs"] if o["schema_id"] == "whisperbook.render_request"))
        out["render_language"] = rr["language"]
        if rr["language"] != "en":
            F.add("e3-render-language", "blocker", "render language after a correction inside an English range is not en", detail=out)
    else:
        out["voice_prepare_error"] = res["error"]
    say(f"  e3 {out}")


def speaker_correction(host, cond, F, S, a, E):
    """A speaker correction is the one kind that is a legitimate analysis constraint in slice mode."""
    snap = cond.snapshot()
    raw = host.store.json(a["raw"])
    src = host.store.read(raw["source_text"]).decode()
    quote = "Tu as bien dormi"
    i = src.index(quote)
    b0 = len(src[:i].encode())
    target = next((u for u in snap["utterances"] if u["original_text"].startswith("— Tu as bien dormi")), None)
    if not target:
        return
    corr = {"correction_id": "spk-marie", "logical_target_id": target["logical_utterance_id"], "kind": "speaker", "value": "char-marie",
            "anchor": {"source_snapshot": a["snapshot"], "range": {"start": b0, "end": b0 + len(quote.encode())}, "quote": quote, "prefix": src[i - 12:i], "suffix": src[i + len(quote):i + len(quote) + 8]},
            "made_at": "2026-11-14T10:10:00Z"}
    r = cond.command("correct", {"correction": corr})
    E["e4_speaker_correction"] = {"accepted": r["accepted"], "error": r.get("error")}
    say(f"  e4 speaker correction (chapter 2): {r['accepted']} {r.get('error') or ''}")
    if not r["accepted"]:
        return
    w = cond.work()
    reqs = (w.get("analysis") or {}).get("requests", [])
    E["e4_requests_planned"] = [(q["request"]["operation_id"], q.get("chapter_id")) for q in reqs]
    for q in reqs:
        c = q["request"]["payload"].get("constraints")
        if c:
            E["e4_constraint_kinds"] = sorted({x["kind"] for x in host.store.json(c)["corrections"]})
            E["e4_constraint_grants"] = [x["schema_id"].split(".")[-1] for x in q["request"]["input_artifacts"]]
    say(f"  e4 requests planned: {E['e4_requests_planned']} constraint kinds {E.get('e4_constraint_kinds')} grants {E.get('e4_constraint_grants')}")
    executed, _ = run_analysis(host, cond, F, S, "e4")
    E["e4_run_on_cast"] = [(x["op"], x["chapter"], x["ok"]) for x in executed]
    if not (S["analysis_runs"][-1]["rejected"]):
        E["e4_adopted"] = S["analysis_runs"][-1]["adopted"]


def step_e(host, cond, F, S, a, label, text, caps, cast_mode, reading_features):
    say("\n--- e. second revision: one sentence of chapter 2")
    E = {}
    S["e"] = E
    snap = cond.snapshot()
    new_text = text.replace("la pluie qui tombait sur le quai.", "la pluie qui tombait sur le vieux quai.")
    assert new_text != text
    out2 = doc_pipeline(host, new_text, "book-rev2.txt", reading_features)
    r = accept(host, cond, [out2["reading"]], "reading rev2")
    E["e1_same_book"] = {"accepted": r["accepted"], "error": r.get("error")}
    say(f"  e1a edited text -> document pipeline -> accept_artifacts into the open book: {r['accepted']} {r.get('error') or ''}")
    if not r["accepted"]:
        F.add("e-new-source-rejected", "note", "a revised source re-run through the document pipeline cannot become a revision of the open book (accept_reading requires the opened source snapshot)", error=r["error"])
    cond2 = Conductor(host)
    cond2.book = "book-e2e-rev2"
    cond2.command("open_book", {"source_snapshot": out2["snapshot"], "profile": DIAG_PROFILE, "input_artifacts": host.store.closure([out2["snapshot"]])})
    enable_identity(cond2)
    accept(host, cond2, [out2["reading"]], "reading rev2")
    cc = cast_caps_for(caps["cast"], cast_mode)
    cond2.command("set_cast_processor", {"profile": exec_profile(next(p for p in cc["operations"][0]["profiles"] if p["profile_id"] == "default")), "capabilities": cc})
    w0 = cond2.work()
    first = [(q["request"]["operation_id"], q.get("chapter_id") or "book", q["derivation_key"]) for q in (w0.get("analysis") or {}).get("requests", [])]
    cache = host.__dict__.get("analysis_cache", {})
    old_keys = {k for (_, k) in cache}
    q2 = next((q for q in (w0.get("analysis") or {}).get("requests", []) if q["request"]["operation_id"] == "cast.segment" and q.get("chapter_id") == "chapter-2"), None)
    old_seg = (getattr(host, "ready_first", {}).get("chapter-2") or {}).get("segmentation")
    if q2 and old_seg:
        ar = adopt_analysis(host, cond2, q2, old_seg)
        E["stale_adoption"] = {"accepted": ar["accepted"], "error": ar.get("error")}
        say(f"  e1b stale adoption (old chapter-2 segmentation for the new key): accepted={ar['accepted']} {ar.get('error') or ''}")
        if ar["accepted"]:
            F.add("stale-adopted", "blocker", "conductor adopted a chapter-2 segmentation computed from the old text")
        elif ar["error"]["code"] != "conflict":
            F.add("stale-code", "contract", "stale adoption must be conflict", error=ar["error"])
    E["e1_planned_first_round"] = [(o, c, "same key as revision 1" if k in old_keys else "new key") for o, c, k in first]
    say(f"  e1b second book, first planned requests: {E['e1_planned_first_round']}")
    executed, w2 = run_analysis(host, cond2, F, S, "e1", reuse=True)
    run = S["analysis_runs"][-1]
    E["e1_reused_from_cache"] = run["reused_from_cache"]
    E["e1_run_on_cast"] = run["executed"]
    say(f"  e1c reused (same key): {run['reused_from_cache']}")
    say(f"  e1d run on cast: {run['executed']}")
    ready2 = {x["chapter_id"]: x for x in (w2.get("analysis") or {}).get("ready", [])}
    w_first = getattr(host, "ready_first", None)
    if w_first:
        E["e1_artifacts_vs_revision1"] = {ch: {f: ("identical" if w_first.get(ch, {}).get(f) == ready2.get(ch, {}).get(f) else "different") for f in ("segmentation", "mentions", "cast_candidates", "attribution")} for ch in ("chapter-1", "chapter-2")}
        say(f"  e1e artefacts vs revision 1: {E['e1_artifacts_vs_revision1']}")
    # e2: a plain text correction in the open book
    raw = host.store.json(a["raw"])
    src = host.store.read(raw["source_text"]).decode()
    s0 = src.index("la pluie qui tombait sur le quai.")
    q0 = s0 + len("la pluie qui tombait sur le ")
    qb = len(src[:q0].encode())
    target = next(u for u in snap["utterances"] if u["original_text"].startswith("Marie regarda longuement"))
    corr = {"correction_id": "rev2-port", "logical_target_id": target["logical_utterance_id"], "kind": "text", "value": "port",
            "anchor": {"source_snapshot": a["snapshot"], "range": {"start": qb, "end": qb + 4}, "quote": "quai", "prefix": src[q0 - 20:q0], "suffix": src[q0 + 4:q0 + 8]}, "made_at": "2026-11-14T10:00:00Z"}
    r = cond.command("correct", {"correction": corr})
    E["e2_correct"] = {"accepted": r["accepted"], "error": r.get("error")}
    say(f"  e2 correct (quai -> port, chapter 2) in the open book: {r['accepted']} {r.get('error') or ''}")
    if r["accepted"]:
        after = cond.work()
        E["e2_requests_after_correction"] = [(q["request"]["operation_id"], q.get("chapter_id")) for q in (after.get("analysis") or {}).get("requests", [])]
        say(f"  e2 requests planned after the text correction: {E['e2_requests_after_correction']}")
        speaker_correction(host, cond, F, S, a, E)
        snap2 = cond.snapshot()
        E["e2_script_refs_changed"] = {k: (snap2["script_refs"].get(k) != snap["script_refs"].get(k)) for k in snap["script_refs"]}
    else:
        F.add("e-correct", "blocker", "conductor rejected a plain text correction", error=r.get("error"))


def binding_check(host, snap):
    """snapshot voice_binding.language must be the render language: read_as, else Script language."""
    ok = bad = 0
    ra = 0
    scripts = {k: host.store.json(v) for k, v in snap["script_refs"].items()}
    for u in snap["utterances"]:
        sc = scripts.get(u["chapter_id"])
        su = next((x for x in sc["utterances"] if x["utterance_id"] == u["script_utterance_id"]), None) if sc else None
        if not su or "language" not in su:
            continue
        exp = su.get("read_as", su["language"])
        ra += int("read_as" in su)
        if u["voice_binding"].get("language") == exp:
            ok += 1
        else:
            bad += 1
    return {"binding_language_ok": ok, "binding_language_bad": bad, "with_read_as": ra}


def policy_checks(host, cond, F, S, caps_voice):
    """The same French book, diagnostic voice: narrow the pinned entry's languages and watch read_as appear and vanish."""
    say("\n--- voice language policy (read_as) on the diagnostic book")
    P = {}
    fr_only = copy.deepcopy(caps_voice)
    for op in fr_only["operations"]:
        for e in op["profiles"]:
            if e["profile_id"] == "diagnostic-v1" and e["adapter_version"] == "1.1.0":
                e["languages"] = ["fr"]
    r = cond.command("set_voice_capabilities", {"capabilities": fr_only})
    w = cond.work()
    pol = w["voice_language_policy"]
    snap = cond.snapshot()
    ra = {k: sum(1 for u in host.store.json(v)["utterances"] if "read_as" in u) for k, v in snap["script_refs"].items()}
    P["binding_with_fr_only_entry"] = binding_check(host, snap)
    P["fr_only_entry"] = {"accepted": r["accepted"], "policy": pol, "read_as_in_effective_scripts": ra, "voice_work_items": len(w["work"])}
    say(f"  fr-only diagnostic entry: {pol['status']} read_as_by_chapter {pol.get('read_as_by_chapter')} scripts {ra} work {len(w['work'])}")
    # voice.prepare on the utterances that now carry read_as: render language must be fr while the Script text language stays en
    rows = []
    for it in [i for i in w["work"] if i["operation_id"] == "voice.prepare"]:
        sc = host.store.json(it["payload"]["script"])
        su = next(u for u in sc["utterances"] if u["utterance_id"] == it["script_utterance_id"])
        if "read_as" not in su:
            continue
        res = host.procs["voice"].execute("voice.prepare", it["payload"], [], it.get("required_features", []), it["execution_profile"], label="readas-prepare",
                                          exact_grants=voice_grants(host, "voice.prepare", it["payload"], it["execution_profile"]))
        row = {"text": su["text"][:40], "language": su["language"], "read_as": su["read_as"], "prepare_ok": res["ok"], "error": res["error"]}
        if res["ok"]:
            rr = host.store.json(next(o for o in res["outputs"] if o["schema_id"] == "whisperbook.render_request"))
            row["render_language"] = rr["language"]
            if rr["language"] != su["read_as"]:
                F.add("read-as-render-language", "blocker", "render_request.language differs from the Script read_as", sample=row)
        rows.append(row)
    P["read_as_prepare"] = rows
    say(f"  voice.prepare on read_as utterances: {[(x['language'], x['read_as'], x.get('render_language'), x['prepare_ok']) for x in rows]}")
    r = cond.command("set_voice_capabilities", {"capabilities": caps_voice})
    snap = cond.snapshot()
    ra2 = {k: sum(1 for u in host.store.json(v)["utterances"] if "read_as" in u) for k, v in snap["script_refs"].items()}
    P["restored"] = {"read_as_in_effective_scripts": ra2}
    S["policy"] = P


# ---------------------------------------------------------------- scenarios
FR_LIBRARY = {"schema_id": "whisperbook.voice_library", "schema_version": 1, "voices": [
    {"voice_id": "diag-narrator", "engine_id": "diagnostic", "preset_id": "440hz", "language": "fr", "license": "test-only synthetic tone", "model_assets": []},
    {"voice_id": "diag-a", "engine_id": "diagnostic", "preset_id": "440hz-a", "language": "fr", "license": "test-only synthetic tone", "model_assets": []},
    {"voice_id": "diag-b", "engine_id": "diagnostic", "preset_id": "440hz-b", "language": "fr", "license": "test-only synthetic tone", "model_assets": []}]}


def piper_entry(caps_voice, normalization):
    for p in caps_voice["operations"][1]["profiles"]:
        if p["profile_id"] == "piper-fr-v1" and p["settings"].get("text_normalization") == normalization:
            return p
    raise SystemExit("no piper entry")


def piper_library(entry, assets=True):
    return {"schema_id": "whisperbook.voice_library", "schema_version": 1, "voices": [
        {"voice_id": v, "engine_id": "piper-vits", "preset_id": v, "language": "fr", "license": "see model card", "model_assets": entry["model_assets"] if assets else []} for v in ("siwis", "tom")]}


def piper_library_probe(profile):
    return piper_library(profile, assets=False)


def scenario(tag, F, work_root, text, *, language="fr", reading_features, cast_mode, plan_features, voice_profile=None, library=None, kind="full", d_sample=None):
    say(f"\n================ scenario {tag} ================")
    F.tag = tag
    S = {"reading_features": reading_features, "cast_mode_advertised": cast_mode, "plan_features": plan_features, "book_language": language}
    RESULTS["scenarios"][tag] = S
    host = Host(work_root / tag, F)
    cond = Conductor(host)
    caps = {n: host.procs[n].describe() for n in ("document", "cast", "voice")}
    for n, c in caps.items():
        errs = schema_errors("capabilities.schema.json", c)
        if errs:
            F.add(f"schema-describe-{n}", "contract", f"{n} describe violates capabilities.schema.json", errors=errs)
    import subprocess as sp
    cdesc = json.loads(sp.run([str(BIN["conductor"]), "describe"], capture_output=True, text=True).stdout)
    errs = schema_errors("capabilities.schema.json", cdesc)
    if errs:
        F.add("schema-describe-conductor", "contract", "conductor describe violates capabilities.schema.json", errors=errs)
    voice_profile = exec_profile(voice_profile or DIAG_PROFILE)
    library = library or FR_LIBRARY
    a = step_a(host, F, text, reading_features, S, language)
    if not a:
        return
    S["_raw"] = a["raw"]
    w = step_b(host, cond, F, S, a, caps, cast_mode, voice_profile)
    if w is None or (S["b"].get("analysis_mode") == "unavailable"):
        return
    if kind == "full" and cast_mode == "slice":
        S["_slice_refs"] = [host.store.put_json(project_slice(cond.snapshot()["reading"], "chapter-1"))]
    snap = step_c(host, cond, F, S, w, plan_features, tag, voice_profile, library, fallback=(kind != 'full'))
    if snap is None and kind != "full":
        say("  Piper model bytes are absent, so the conductor cannot accept a Script bound to the real model assets; retrying with a library that names no model assets (host decision, probe only)")
        F.workaround(f"{tag}: second attempt with a Piper voice_library whose entries list model_assets:[] so the conductor can accept the Scripts without the 67 MB archives; this is not a faithful Piper binding")
        S["probe_library_without_assets"] = True
        snap = step_c(host, cond, F, S, w, plan_features, tag, voice_profile, piper_library_probe(voice_profile), fallback=True, do_cast=False, ckey="c2")
    if snap is None:
        S["d"] = {"skipped": "no accepted Script"}
        return
    if kind == "full":
        step_d(host, cond, F, S, tag, caps["voice"], sample=d_sample)
        if cast_mode == "slice":
            negatives(host, cond, F, S)
        step_e(host, cond, F, S, a, tag, text, caps, cast_mode, reading_features)
        if cast_mode == "slice":
            policy_checks(host, cond, F, S, caps["voice"])
    else:  # piper scenarios: stop at voice.prepare
        P = {}
        r = set_voice_caps(host, cond, caps["voice"])
        w = cond.work()
        pol = w.get("voice_language_policy")
        snap = cond.snapshot()
        ra = {k: [u.get("read_as") for u in host.store.json(v)["utterances"] if "read_as" in u] for k, v in snap["script_refs"].items()}
        P["set_voice_capabilities"] = {"accepted": r["accepted"], "error": r.get("error")}
        P["policy"] = pol
        P["voice_work_items"] = len(w["work"])
        P["read_as_in_scripts_handed_to_voice"] = {k: len(v) for k, v in ra.items()}
        P["policy_in_snapshot"] = snap.get("voice_language_policy")
        P["binding_check"] = binding_check(host, snap)
        say(f"  policy {pol}; voice work items {len(w['work'])}; read_as per script {P['read_as_in_scripts_handed_to_voice']}")
        S["piper"] = P
        if kind == "piper-read-as":
            D = step_d(host, cond, F, S, tag, caps["voice"], synthesize=False, sample=d_sample)
            items = [i for i in cond.work()["work"] if i["operation_id"] == "voice.synthesize"]
            if items:
                it = items[0]
                res = host.procs["voice"].execute("voice.synthesize", it["payload"], [], it.get("required_features", []), it["execution_profile"], label=f"{tag}-synthesize",
                                                  exact_grants=voice_grants(host, "voice.synthesize", it["payload"], it["execution_profile"]))
                S["piper"]["synthesize_attempt"] = {"ok": res["ok"], "error": res["error"]}
                say(f"  synthesize attempt: {res['ok']} {res['error']}")
            else:
                S["piper"]["synthesize_attempt"] = "no synthesize work item"
    S["work_dir"] = str(host.work)
    for k in [k for k in S if k.startswith("_")]:
        S.pop(k)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=None, help="work dir (default: fresh temp dir)")
    ap.add_argument("--only", default=None, help="comma list: slice,whole-v1,whole-v2,piper-read-as,piper-blocked")
    ap.add_argument("--d-sample", type=int, default=None)
    ap.add_argument("--out", default=str(HERE / "results"))
    args = ap.parse_args()
    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="wb-e2e-"))
    if args.work and work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)
    say(f"work dir: {work}")
    text = (HERE / "book_fr.txt").read_text()
    text_en = (HERE / "book_en.txt").read_text()
    F = Findings()
    only = set(args.only.split(",")) if args.only else {"slice", "whole-v1", "whole-v2", "piper-read-as", "piper-blocked"}
    vcaps = subprocess.run([str(BIN["voice"]), "describe"], capture_output=True, text=True).stdout
    vcaps = json.loads(vcaps)
    piper = piper_entry(vcaps, "enfr-reading-v1")
    if "slice" in only:
        scenario("slice", F, work, text, reading_features=[LANG], cast_mode="slice", plan_features=[LANG, SLICE], d_sample=args.d_sample)
    if "whole-v1" in only:
        scenario("whole-v1", F, work, text, reading_features=[], cast_mode="whole", plan_features=[], d_sample=args.d_sample)
    if "whole-v2" in only:
        scenario("whole-v2", F, work, text, reading_features=[LANG], cast_mode="noslice", plan_features=[LANG])
    if "piper-read-as" in only:
        scenario("piper-read-as", F, work, text, reading_features=[LANG], cast_mode="slice", plan_features=[LANG, SLICE], voice_profile=piper, library=piper_library(piper), kind="piper-read-as", d_sample=args.d_sample)
    if "piper-blocked" in only:
        scenario("piper-blocked", F, work, text_en, language="en", reading_features=[LANG], cast_mode="slice", plan_features=[LANG, SLICE], voice_profile=piper, library=piper_library(piper), kind="piper-blocked")
    wt = {}
    for n, d in (("contract", "contracts-round-4"), ("document", "document-block-language"), ("cast", "cast-chapter-slices"),
                 ("voice", "voice-utterance-language"), ("conductor", "conductor-slices-language")):
        path = f"/Users/chakib/Documents/code/ai/wb-worktrees/{d}"
        g = lambda *a: subprocess.run(["git", "-C", path, *a], capture_output=True, text=True).stdout.strip()
        wt[n] = {"branch": g("branch", "--show-current"), "head": g("rev-parse", "--short", "HEAD"), "git_status_short": g("status", "--short")}
    RESULTS["worktrees"] = wt
    RESULTS["findings"] = F.items
    RESULTS["workarounds"] = F.notes
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(RESULTS, indent=1, ensure_ascii=False, default=str))
    say(f"\nresults written to {out / 'results.json'}")
    say(f"findings: {len(F.items)}; workarounds: {len(F.notes)}")
    for f in F.items:
        say(f"  [{f['severity']}] {f['id']} (x{f.get('count', 1)}; {','.join(sorted(f.get('scenarios', [])))}): {f['title'][:170]}")


if __name__ == "__main__":
    main()
