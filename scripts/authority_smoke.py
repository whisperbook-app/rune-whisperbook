#!/usr/bin/env python3
"""Exercise saved real speech through durable conductor correction and adoption."""
from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from pipeline import Pipeline


class Authority:
    def __init__(self, pipeline: Pipeline, directory: Path):
        self.pipeline = pipeline
        self.directory = directory.resolve()
        directory.mkdir(parents=True, exist_ok=True)
        self.db = self.directory / "book.db"
        if self.db.exists():
            raise ValueError("Choose a fresh output directory; this smoke preserves its durable state")
        self.revision = 0
        self.sequence = 0
        self.receipts = []

    def command(self, kind: str, payload: dict, accepted: bool = True) -> dict:
        self.sequence += 1
        command = {"book_id": "integration-book", "command_id": f"command-{self.sequence}",
                   "expected_revision": self.revision, "type": kind, "payload": payload}
        self.pipeline.contracts.validate("conductor-command.schema.json", command)
        proc = subprocess.run([str(self.pipeline.binary("conductor")), "command", "--db", str(self.db),
                               "--store", str(self.pipeline.store)], input=json.dumps(command),
                              capture_output=True, text=True, check=True, timeout=30)
        receipt = json.loads(proc.stdout)
        self.pipeline.contracts.validate("conductor-receipt.schema.json", receipt)
        assert receipt["accepted"] is accepted, receipt
        self.revision = receipt["revision"]
        self.receipts.append({"command": command, "receipt": receipt})
        return receipt

    def observe(self) -> dict:
        proc = subprocess.run([str(self.pipeline.binary("conductor")), "observe", "integration-book", "0",
                               "--db", str(self.db), "--store", str(self.pipeline.store)],
                              capture_output=True, text=True, check=True, timeout=30)
        observed = json.loads(proc.stdout)
        self.pipeline.contracts.validate("conductor-observation.schema.json", observed)
        return observed["snapshot"]

    def accept(self, references: list[dict]) -> dict:
        return self.command("accept_artifacts", {"artifacts": references,
                            "input_artifacts": self.pipeline.references(references)})

    def adopt(self, logical: str, take: dict, timing: dict, accepted: bool = True) -> dict:
        render = self.pipeline.value(self.pipeline.value(take)["render_request"])
        return self.command("adopt_take", {"logical_utterance_id": logical, "take": take,
            "timing": timing, "derivation_key": render["settings"]["effective_key"],
            "quality": {"accepted": True, "diagnostic": False,
                        "reason": "Real speech; verified media/timing, perceptual quality unscored"},
            "input_artifacts": self.pipeline.references([take, timing])}, accepted=accepted)


def verify_neural_voice_change(authority: Authority, pipeline: Pipeline, profile: dict) -> dict:
    before = authority.observe()
    target = next((u for u in before["utterances"] if u["logical_character_id"].startswith("accepted-character-")),
                  next(u for u in before["utterances"] if u["logical_character_id"] == "narrator"))
    character = target["logical_character_id"]
    script = pipeline.value(before["script_refs"][target["chapter_id"]])
    assignment = pipeline.value(script["voice_assignment"])
    library = pipeline.value(assignment["voice_library"])
    replacement = next(v for v in library["voices"] if v["voice_id"] != target["voice_id"])
    old = {u["logical_utterance_id"]: u for u in before["utterances"]}
    authority.command("set_voice", {"logical_character_id": character, "voice_id": replacement["voice_id"]})
    changed = authority.observe()
    affected = [u for u in changed["utterances"] if u["logical_character_id"] == character]
    unaffected = [u for u in changed["utterances"] if u["logical_character_id"] != character]
    assert affected and all(u["adopted_take"] is None for u in affected)
    assert all(u["adopted_take"] == old[u["logical_utterance_id"]]["adopted_take"] for u in unaffected)
    for utterance in affected:
        effective = changed["script_refs"][utterance["chapter_id"]]
        prepared, _ = pipeline.run("voice.prepare", {"script": effective,
            "utterance_id": utterance["script_utterance_id"]}, profile=profile)
        render = prepared["render_request"]
        assert pipeline.value(render)["preset_id"] == replacement["preset_id"]
        authority.accept([render])
        rendered, events = pipeline.run("voice.synthesize", {"render_request": render}, profile=profile)
        take = rendered["take"]
        pipeline.check_audio(take, events)
        prior = old[utterance["logical_utterance_id"]]["adopted_take"]
        assert pipeline.value(take)["audio"]["sha256"] != prior["audio"]["sha256"]
        timing = pipeline.one("voice.timing", {"take": take, "render_request": render}, "timing", profile=profile)
        authority.adopt(utterance["logical_utterance_id"], take, timing)
    assert all(u["adopted_take"] for u in authority.observe()["utterances"])
    return {"character": character, "preset_id": replacement["preset_id"],
            "regenerated_passages": len(affected), "unaffected_takes_retained": len(unaffected),
            "different_actual_audio": True, "all_replacements_adopted": True}


def run(source_directory: Path, output: Path) -> dict:
    report = json.loads((source_directory / "report.json").read_text())
    if report["audio_profile"] == "supertonic3-v1":
        from neural_eval import NeuralPipeline
        pipeline = NeuralPipeline(source_directory)
    else:
        pipeline = Pipeline(source_directory)
    pipeline.sequence = 500  # Keep original pipeline evidence files intact.
    assert report["audio_profile"] in {"system-say-v1", "supertonic3-v1"}, "Use actual speech, not diagnostic takes"
    exports = [pipeline.value(e["artifact"]) for e in report["exports"]]
    scripts = [e["script"] for e in exports]
    first_script = pipeline.value(scripts[0])
    reading_ref = first_script["reading_book"]
    reading = pipeline.value(reading_ref)
    source = pipeline.value(reading["raw_book"])["source_snapshot"]
    profile = report.get("execution_profile") or pipeline.profile("voice.prepare", report["audio_profile"])
    authority = Authority(pipeline, output)
    authority.command("open_book", {"source_snapshot": source, "profile": profile,
                                   "input_artifacts": pipeline.references([source, profile["model_assets"]])})
    candidates_ref = pipeline.value(first_script["attribution"])["cast_candidates"]
    candidates = pipeline.value(candidates_ref)
    authority.accept([reading_ref, candidates_ref])
    authority.command("accept_cast", {"proposal": candidates_ref, "base_revision": authority.revision,
        "characters": [{"candidate_id": candidate["candidate_id"],
                        "logical_character_id": f"accepted-character-{index}",
                        "aliases": candidate["labels"]}
                       for index, candidate in enumerate(candidates["candidates"])]})
    authority.accept(scripts)
    initial = authority.observe()
    by_script_id = {u["script_utterance_id"]: u for u in initial["utterances"]}
    adopted = []
    for exported in exports:
        for take, timing in zip(exported["takes"], exported["timings"]):
            render_ref = pipeline.value(take)["render_request"]
            render = pipeline.value(render_ref)
            logical = by_script_id[render["utterance_id"]]["logical_utterance_id"]
            authority.accept([render_ref])
            authority.adopt(logical, take, timing)
            adopted.append((logical, take, timing))
    before = authority.observe()
    assert len([u for u in before["utterances"] if u["adopted_take"]]) == report["utterances"]
    # Correct a nonzero-offset sentence, keeping its immutable source anchor.
    target = next(u for u in before["utterances"] if u["range"]["start"] > 0)
    old_take = next(item for item in adopted if item[0] == target["logical_utterance_id"])
    block = next(b for b in reading["blocks"] if b["block_id"] == target["block_id"])
    start = block["source_ranges"][0]["start"] + target["range"]["start"]
    original = target["text"]
    correction = {"correction_id": "unicode-correction", "logical_target_id": target["logical_utterance_id"],
        "kind": "text", "value": "Elsa ouvrit la porte." if report["language"] == "fr" else "Elsa opened the door.",
        "made_at": datetime.now(timezone.utc).isoformat(), "anchor": {"source_snapshot": source,
            "range": {"start": start, "end": start + len(original.encode())},
            "quote": original, "prefix": "", "suffix": ""}}
    authority.command("correct", {"correction": correction})
    after = authority.observe()
    unaffected = [u for u in after["utterances"] if u["logical_utterance_id"] != target["logical_utterance_id"]]
    assert all(u["adopted_take"] for u in unaffected), "Unrelated correction invalidated existing audio"
    corrected = next(u for u in after["utterances"] if u["logical_utterance_id"] == target["logical_utterance_id"])
    assert corrected["text"] == correction["value"]
    assert corrected["adopted_take"] is None
    authority.adopt(*old_take, accepted=False)
    effective = after["script_refs"][corrected["chapter_id"]]
    prepared, _ = pipeline.run("voice.prepare", {"script": effective,
                               "utterance_id": corrected["script_utterance_id"]}, profile=profile)
    render_ref = prepared["render_request"]
    authority.accept([render_ref])
    rendered, events = pipeline.run("voice.synthesize", {"render_request": render_ref}, profile=profile)
    take = rendered["take"]
    pipeline.check_audio(take, events)
    timing = pipeline.one("voice.timing", {"take": take, "render_request": render_ref}, "timing", profile=profile)
    authority.adopt(corrected["logical_utterance_id"], take, timing)
    final = authority.observe()  # New process; state must survive every call.
    assert all(u["adopted_take"] for u in final["utterances"])
    assert final["corrections"][0]["correction"] == correction
    voice_change = (verify_neural_voice_change(authority, pipeline, profile)
                    if report["audio_profile"] == "supertonic3-v1" else None)
    summary = {"language": report["language"], "utterances_adopted": len(final["utterances"]),
               "source_anchor_preserved": True, "nonzero_utf8_offset": target["range"]["start"],
               "stale_take_rejected": True, "unaffected_takes_retained": len(unaffected),
               "corrected_speech_adopted": True, "process_restart_per_command": True,
               "perceptual_quality_scored": False, "voice_change": voice_change}
    (output / "report.json").write_text(json.dumps(summary, indent=2) + "\n")
    (output / "commands.json").write_text(json.dumps(authority.receipts, ensure_ascii=False, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.output)))
