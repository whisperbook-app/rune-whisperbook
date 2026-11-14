#!/usr/bin/env python3
"""Independent, opt-in real-model Cast evaluation through the public CLI."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import time
from pathlib import Path

from pipeline import Pipeline, ROOT

QWEN_REF = {
    "schema_id": "whisperbook.model_asset", "schema_version": 1,
    "sha256": "2fde00ce69dd4899c70d020845e2638353015bba0fdf161b3eb965f2bca4464e",
    "media_type": "application/vnd.gguf", "byte_length": 2497280736,
}
QWEN_PROFILE = {
    "profile_id": "neural-qwen3-4b-instruct-q4-v2", "adapter_id": "whisperbook-cast",
    "adapter_version": "0.1.0", "model_assets": [QWEN_REF], "settings": {},
}


class NeuralPipeline(Pipeline):
    def binary(self, owner: str) -> Path:
        path = super().binary(owner)
        if owner in {"cast", "voice", "conductor"}:
            path = path.parent.parent / "release" / path.name
            if not path.is_file():
                raise RuntimeError(f"Build the real model processor with --release: {path}")
        return path


def provision(pipeline: Pipeline, source: Path, reference: dict) -> None:
    """Install an explicit local pack; never fetch weights or invoke a hosted model."""
    destination = pipeline.store / "objects" / reference["sha256"]
    if not destination.exists():
        try:
            os.link(source, destination)
        except OSError:
            shutil.copyfile(source, destination)
    pipeline.verify_binary(reference)


def span_text(book: dict, span: dict) -> str:
    block = next(b for b in book["blocks"] if b["block_id"] == span["block_id"])
    raw = block["text"].encode()
    start, end = span["range"]["start"], span["range"]["end"]
    assert 0 <= start < end <= len(raw), "Evidence must stay inside its source block"
    return raw[start:end].decode()


def score(pipeline: Pipeline, book: dict, segmentation: dict, candidates: dict,
          attribution: dict, expected: list[dict]) -> list[dict]:
    spans = {s["span_id"]: s for s in segmentation["spans"]}
    decisions = {d["span_id"]: d for d in attribution["decisions"]}
    assert len(decisions) == len(attribution["decisions"]), "Duplicate decisions"
    names = {c["candidate_id"]: c["labels"] for c in candidates["candidates"]}
    for decision in attribution["decisions"]:
        assert decision["span_id"] in spans
        assert decision["confidence"] is None, "No calibrated neural confidence established"
        if decision["speaker_kind"] == "candidate":
            assert decision["candidate_id"] in names
            assert decision["evidence"], "Speaker claim needs exact source evidence"
        for evidence in decision["evidence"]:
            assert span_text(book, evidence), "Evidence must be nonempty valid UTF-8"
    scores = []
    for gold in expected:
        matching = [s for s in spans.values() if gold["contains"] in span_text(book, s)]
        assert len(matching) == 1, (gold, matching)
        decision = decisions[matching[0]["span_id"]]
        labels = names.get(decision.get("candidate_id"), [])
        correct = (decision["speaker_kind"] == "unknown" if gold["speaker"] is None
                   else decision["speaker_kind"] == "candidate" and gold["speaker"] in labels)
        scores.append({"text": gold["contains"], "expected": gold["speaker"],
                       "actual_kind": decision["speaker_kind"], "actual_labels": labels,
                       "correct": correct, "evidence": decision["evidence"]})
    return scores


def evaluate(directory: Path, model: Path, profile: dict = QWEN_PROFILE,
             cases_path: Path = ROOT / "fixtures/model-cast/cases.json") -> dict:
    pipeline = NeuralPipeline(directory)
    provision(pipeline, model, profile["model_assets"][0])
    corpus = json.loads(cases_path.read_text())
    cases = []
    for case in corpus["cases"]:
        source = pipeline.one("document.capture", {"content_utf8": case["text"],
            "source_name": case["id"] + ".txt", "media_type": "text/plain",
            "language": case["language"]}, "source_snapshot")
        raw = pipeline.one("document.extract", {"source_snapshot": source}, "raw_book")
        reading = pipeline.one("document.prepare", {"raw_book": raw, "language": case["language"]}, "reading_book")
        book = pipeline.value(reading)
        assert len(book["chapters"]) == 1
        segmentation = pipeline.one("cast.segment", {"reading_book": reading,
            "chapter_id": book["chapters"][0]["chapter_id"]}, "segmentation")
        mentions = pipeline.one("cast.mentions", {"reading_book": reading,
            "segmentation": segmentation}, "mentions")
        candidates = pipeline.one("cast.reconcile", {"mention_sets": [mentions]}, "cast_candidates")
        payload = {"reading_book": reading, "segmentation": segmentation, "cast_candidates": candidates}
        rule_ref = pipeline.one("cast.attribute", payload, "attribution", profile_id="rules-en-fr-v1")
        started = time.monotonic()
        neural_ref = pipeline.one("cast.attribute", payload, "attribution", profile=profile)
        wall = time.monotonic() - started
        args = (pipeline, book, pipeline.value(segmentation), pipeline.value(candidates))
        row = {"id": case["id"], "language": case["language"], "neural_wall_seconds": round(wall, 3),
            "rules": score(*args, pipeline.value(rule_ref), case["expected"]),
            "neural": score(*args, pipeline.value(neural_ref), case["expected"]),
            "reading_book": reading, "segmentation": segmentation,
            "cast_candidates": candidates, "rule_attribution": rule_ref, "neural_attribution": neural_ref}
        cases.append(row)
        print(json.dumps({"id": case["id"], "neural_correct": sum(r["correct"] for r in row["neural"]),
            "targets": len(row["neural"]), "seconds": row["neural_wall_seconds"]}), flush=True)
    summary = {engine: {"correct": sum(s["correct"] for c in cases for s in c[engine]),
                       "total": sum(len(c[engine]) for c in cases)} for engine in ["rules", "neural"]}
    report = {"model_profile": profile, "scope": corpus["purpose"], "summary": summary,
              "cases": cases, "operations": pipeline.report,
              "quality_claim": "Small authored evaluation only; no novel-level accuracy guarantee."}
    (directory / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path, help="Explicit local pinned Qwen GGUF")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/neural-cast")
    parser.add_argument("--profile", type=Path, help="Optional exact public profile JSON")
    parser.add_argument("--cases", type=Path, default=ROOT / "fixtures/model-cast/cases.json")
    args = parser.parse_args()
    profile = json.loads(args.profile.read_text()) if args.profile else QWEN_PROFILE
    result = evaluate(args.output.resolve(), args.model.resolve(), profile, args.cases.resolve())
    print(json.dumps(result["summary"]))
