"""Measure Cast attribution on real chapters: rules against the Qwen v3 profile.

Runs the frozen command-line processors the way the Android app does (whole-book
mode): Document prepares the book, Cast segments and finds mentions per chapter,
reconciles once, then attributes chapter by chapter under the chosen profile.
Every attribute call is timed. Writes one JSON file with, per chapter, every
dialogue span (text and place), every decision (speaker kind and candidate
labels), the call's seconds and any refusal.

    WB_BIN_DIR=.../.frozen-bins/r17 python measure.py --book en --profile rules --out out/en-rules.json

It measures and reports; it never edits a processor.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "handoff-e2e"))
# WB_WORKSPACE: the folder holding the sibling checkouts (default: this repository's parent, as in workspace.json).
WORKSPACE = Path(os.environ.get("WB_WORKSPACE", HERE.parents[2]))
os.environ.setdefault("WB_BIN_DIR", str(WORKSPACE / "wb-worktrees/.frozen-bins/r17"))

import wbhost  # noqa: E402
from wbhost import Findings, Host  # noqa: E402

BOOKS = {
    "en": (HERE.parent / "handoff-e2e/books/book_en_12.txt", "en"),
    "fr": (HERE.parent / "handoff-e2e/books/book_fr_12.txt", "fr"),
    "frd": (HERE.parent / "handoff-e2e/books/book_frd_12.txt", "fr"),
}
MODEL_SHA = "2fde00ce69dd4899c70d020845e2638353015bba0fdf161b3eb965f2bca4464e"
# WB_NEURAL_PACKS: the local neural-pack store holding the pinned Qwen GGUF under objects/<sha256>.
NEURAL_PACKS = Path(os.environ.get("WB_NEURAL_PACKS", Path.home() / "Documents/Codex/2026-11-14/neural-packs"))
MODEL_FILE = NEURAL_PACKS / "objects" / MODEL_SHA


def profile_entry(binary, operation, profile_id):
    desc = json.loads(os.popen(f"{binary} describe").read())
    op = next(o for o in desc["operations"] if o["operation_id"] == operation)
    entry = next(p for p in op["profiles"] if p["profile_id"] == profile_id)
    return {k: v for k, v in entry.items() if k not in ("languages", "features")}


def link_model(store):
    """Hard-link the 2.5 GB model into a store instead of copying it."""
    target = store.path(MODEL_SHA)
    if not target.exists():
        os.link(MODEL_FILE, target)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", choices=BOOKS, required=True)
    ap.add_argument("--profile", choices=["rules", "neural"], required=True)
    ap.add_argument("--chapters", type=int, default=12)
    ap.add_argument("--keep", default="", help="JSON file: per book and chapter, the candidate labels to keep")
    ap.add_argument("--only", default="", help="comma-separated chapter numbers to attribute (default: all)")
    ap.add_argument("--work", default=os.environ.get("WB_EVAL_WORK", str(HERE / "work")))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    text_path, language = BOOKS[a.book]
    work = Path(a.work) / f"{a.book}-{a.profile}"
    host = Host(work, Findings())
    doc, cast = host.procs["document"], host.procs["cast"]
    doc_profile = profile_entry(doc.bin, "document.prepare", "default")
    rules = profile_entry(cast.bin, "cast.attribute", "default")
    neural = profile_entry(cast.bin, "cast.attribute", "neural-qwen3-4b-instruct-q4-v3")
    attr_profile = neural if a.profile == "neural" else rules
    if a.profile == "neural":
        link_model(host.store)
        link_model(cast.store)

    text = text_path.read_text()
    cap = doc.execute("document.capture", {"content_utf8": text, "media_type": "text/plain",
                      "source_name": text_path.name, "language": language}, [], [], doc_profile, exact_grants=[])
    snap = next(o for o in cap["outputs"] if o["schema_id"] == "whisperbook.source_snapshot")
    ext = doc.execute("document.extract", {"source_snapshot": snap}, [], [], doc_profile,
                      exact_grants=host.store.closure([snap]))
    raw = next(o for o in ext["outputs"] if o["schema_id"] == "whisperbook.raw_book")
    prep = doc.execute("document.prepare", {"raw_book": raw, "language": language}, [], [], doc_profile,
                       exact_grants=host.store.closure([raw]))
    reading = next(o for o in prep["outputs"] if o["schema_id"] == "whisperbook.reading_book")
    book = host.store.json(reading)
    blocks = {b["block_id"]: b for b in book["blocks"]}
    chapters = book["chapters"][: a.chapters]

    segs, mentions = [], []
    for ch in chapters:
        s = cast.execute("cast.segment", {"reading_book": reading, "chapter_id": ch["chapter_id"]}, [reading], [], rules)
        seg = next(o for o in s["outputs"] if o["schema_id"] == "whisperbook.segmentation")
        m = cast.execute("cast.mentions", {"reading_book": reading, "segmentation": seg}, [reading, seg], [], rules)
        segs.append(seg)
        mentions.append(next(o for o in m["outputs"] if o["schema_id"] == "whisperbook.mentions"))
    rec = cast.execute("cast.reconcile", {"mention_sets": mentions}, mentions, [], rules)
    cands_ref = next(o for o in rec["outputs"] if o["schema_id"] == "whisperbook.cast_candidates")
    candidates_doc = host.store.json(cands_ref)
    labels = {c["candidate_id"]: c["labels"] for c in candidates_doc["candidates"]}
    keep = json.loads(Path(a.keep).read_text())[a.book] if a.keep else None
    chapter_of = {}
    for m in mentions:
        chapter_of[m["sha256"]] = host.store.json(m)["chapter_id"]

    def candidates_for(chapter_id):
        """The reconciled candidates, or only the kept ones of this chapter (a host-filtered copy)."""
        if keep is None:
            return cands_ref
        wanted = set(keep.get(chapter_id, []))
        kept = [c for c in candidates_doc["candidates"]
                if " / ".join(c["labels"]) in wanted
                and any(chapter_of.get(e["mentions"]["sha256"]) == chapter_id for e in c["evidence"])]
        return host.store.put_json(dict(candidates_doc, candidates=kept))

    out = {"book": a.book, "profile": a.profile, "execution_profile": attr_profile,
           "cast_binary": str(cast.bin), "chapters": []}
    only = {int(n) for n in a.only.split(",") if n}
    for number, (ch, seg) in enumerate(zip(chapters, segs), start=1):
        if only and number not in only:
            continue
        spans = host.store.json(seg)["spans"]
        dialogue = [s for s in spans if s["kind"] == "dialogue"]
        chapter_cands = candidates_for(ch["chapter_id"])
        grants = list(host.store.closure([reading, seg, chapter_cands]))
        extra = attr_profile.get("model_assets", [])
        started = time.monotonic()
        r = cast.execute("cast.attribute", {"reading_book": reading, "segmentation": seg, "cast_candidates": chapter_cands},
                         [], [], attr_profile, exact_grants=grants + list(extra))
        seconds = time.monotonic() - started
        decisions = {}
        if r["ok"]:
            att = host.store.json(next(o for o in r["outputs"] if o["schema_id"] == "whisperbook.attribution"))
            decisions = {d["span_id"]: d for d in att["decisions"]}
        rows = []
        for s in dialogue:
            d = decisions.get(s["span_id"], {})
            cid = d.get("candidate_id")
            rows.append({
                "span_id": s["span_id"], "block_id": s["block_id"], "range": s["range"],
                "text": blocks[s["block_id"]]["text"].encode()[s["range"]["start"]:s["range"]["end"]].decode(),
                "speaker_kind": d.get("speaker_kind"), "candidate_id": cid, "labels": labels.get(cid),
            })
        out["chapters"].append({
            "chapter_id": ch["chapter_id"], "title": ch.get("title"), "dialogue_spans": len(dialogue),
            "spans": len(spans), "seconds": round(seconds, 3), "ok": r["ok"], "error": r.get("error"),
            "dialogue": rows,
        })
        named = sum(1 for x in rows if x["speaker_kind"] == "candidate")
        print(f"{a.book} {a.profile} {ch['chapter_id']}: {len(dialogue)} dialogue, {named} named, "
              f"{seconds:.1f} s, ok={r['ok']} {(r.get('error') or {}).get('code', '')}", flush=True)
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    # the full ordered block list, for building scene prompts and for labelling
    out["blocks"] = [{"block_id": b, "role": blocks[b]["role"], "text": blocks[b]["text"]}
                     for ch in chapters for b in ch["block_ids"]]
    out["chapter_blocks"] = {ch["chapter_id"]: ch["block_ids"] for ch in chapters}
    out["candidates"] = labels
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
