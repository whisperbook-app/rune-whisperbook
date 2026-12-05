#!/usr/bin/env python3
"""Black-box Contracts v2.1 integration driver. Test tooling, never a product SDK."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import subprocess
import time
import wave
from pathlib import Path
from typing import Any

import rfc8785
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = json.loads((ROOT / "workspace.json").read_text())
REF_KEYS = {"schema_id", "schema_version", "sha256", "media_type", "byte_length"}

EXECUTION_PROFILE_KEYS = (
    "profile_id",
    "adapter_id",
    "adapter_version",
    "model_assets",
    "semantic_settings",
)


def execution_profile_from(profile_entry: dict[str, Any]) -> dict[str, Any]:
    """Strip capability-only metadata (features, languages, pack, option_values, licences)."""
    out = {key: profile_entry[key] for key in EXECUTION_PROFILE_KEYS if key in profile_entry}
    out.setdefault("semantic_settings", {})
    out.setdefault("model_assets", [])
    return out


class Contracts:
    def __init__(self) -> None:
        directory = (ROOT / WORKSPACE["repositories"]["contracts"]["directory"]).resolve()
        self.schemas = {}
        resources = []
        for path in sorted((directory / "schemas").rglob("*.schema.json")):
            schema = json.loads(path.read_text())
            self.schemas[str(path.relative_to(directory / "schemas"))] = schema
            resources.append((schema["$id"], Resource.from_contents(schema)))
        self.registry = Registry().with_resources(resources)

    def validate(self, name: str, value: Any) -> None:
        schema = self.schemas[name]
        if name == "common.schema.json":
            schema = {"$ref": schema["$id"] + "#/$defs/artifact_ref"}
        validator = Draft202012Validator(schema, registry=self.registry)
        errors = list(validator.iter_errors(value))
        if errors:
            error = errors[0]
            leaves = error.context or [error]
            detail = "; ".join(f"{list(e.absolute_path)}: {e.message}" for e in leaves[:4])
            raise AssertionError(f"{name}: {detail}")


class Pipeline:
    def __init__(self, directory: Path) -> None:
        self.directory = directory.resolve()
        self.store = self.directory / "store"
        (self.store / "objects").mkdir(parents=True, exist_ok=True)
        self.contracts = Contracts()
        self.sequence = 0
        self.report: list[dict[str, Any]] = []
        self.capabilities: dict[str, Any] = {}
        self.verified_binary_artifacts: dict[tuple, tuple] = {}

    def binary(self, owner: str) -> Path:
        released = os.environ.get(f"WHISPERBOOK_{owner.upper()}_BINARY")
        if released:
            binary = Path(released).resolve()
            if not binary.is_file():
                raise RuntimeError(f"Released {owner} binary is missing: {binary}")
            return binary
        entry = WORKSPACE["repositories"][owner]
        for profile in ("release", "debug"):
            binary = (ROOT / entry["directory"] / "target" / profile / entry["binary"]).resolve()
            if binary.is_file():
                return binary
        raise RuntimeError(f"Build {owner} independently before integration")

    def describe(self, owner: str) -> dict:
        if owner not in self.capabilities:
            proc = subprocess.run(
                [str(self.binary(owner)), "describe"],
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            value = json.loads(proc.stdout)
            self.contracts.validate("capabilities.schema.json", value)
            self.capabilities[owner] = value
        return self.capabilities[owner]

    def profile(self, operation: str, profile_id: str | None = None) -> dict:
        capability = self.describe(operation.split(".")[0])
        operation_cap = next(
            op for op in capability["operations"] if op["operation_id"] == operation
        )
        profiles = operation_cap["profiles"]
        chosen = (
            profiles[0]
            if profile_id is None
            else next(p for p in profiles if p["profile_id"] == profile_id)
        )
        return execution_profile_from(chosen)

    def put(self, kind: str, value: Any, media_type: str = "application/json") -> dict:
        if isinstance(value, bytes):
            data = value
        else:
            value = {"schema_id": f"whisperbook.{kind}", "schema_version": 2, **value}
            self.contracts.validate(f"artifacts/{kind}.schema.json", value)
            data = rfc8785.dumps(value)
        digest = hashlib.sha256(data).hexdigest()
        path = self.store / "objects" / digest
        if path.exists():
            assert path.read_bytes() == data
        else:
            path.write_bytes(data)
        return {
            "schema_id": f"whisperbook.{kind}",
            "schema_version": 2,
            "sha256": digest,
            "media_type": media_type,
            "byte_length": len(data),
        }

    def read(self, reference: dict) -> bytes:
        data = (self.store / "objects" / reference["sha256"]).read_bytes()
        assert len(data) == reference["byte_length"], reference
        assert hashlib.sha256(data).hexdigest() == reference["sha256"], reference
        return data

    def value(self, reference: dict) -> Any:
        return json.loads(self.read(reference))

    def verify_binary(self, reference: dict) -> None:
        """Hash large immutable packs without loading them into the test driver heap."""
        path = self.store / "objects" / reference["sha256"]
        stat = path.stat()
        identity = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
        key = tuple(reference[k] for k in sorted(REF_KEYS))
        if self.verified_binary_artifacts.get(key) == identity:
            return
        assert stat.st_size == reference["byte_length"], reference
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        assert digest.hexdigest() == reference["sha256"], reference
        after = path.stat()
        assert (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        ) == identity, "Artifact changed while being verified"
        self.verified_binary_artifacts[key] = identity

    def direct_refs(self, value: Any) -> list[dict]:
        found: dict[tuple, dict] = {}

        def visit(item: Any) -> None:
            if isinstance(item, dict) and REF_KEYS <= item.keys():
                key = tuple(item[k] for k in sorted(REF_KEYS))
                found[key] = item
            elif isinstance(item, dict):
                for child in item.values():
                    visit(child)
            elif isinstance(item, list):
                for child in item:
                    visit(child)

        visit(value)
        return sorted(found.values(), key=lambda r: (r["sha256"], r["schema_id"]))

    def references(self, value: Any) -> list[dict]:
        """Resolve full verified DAG closure."""
        found: dict[tuple, dict] = {}

        def visit(item: Any) -> None:
            if isinstance(item, dict) and REF_KEYS <= item.keys():
                key = tuple(item[k] for k in sorted(REF_KEYS))
                if key in found:
                    return
                self.contracts.validate("common.schema.json", item)
                found[key] = item
                if item["media_type"] == "application/json":
                    data = self.read(item)
                    decoded = json.loads(data)
                    kind = item["schema_id"].removeprefix("whisperbook.")
                    assert decoded["schema_id"] == item["schema_id"]
                    assert decoded["schema_version"] == item["schema_version"]
                    self.contracts.validate(f"artifacts/{kind}.schema.json", decoded)
                    assert data == rfc8785.dumps(decoded), f"Noncanonical artifact {item}"
                    visit(decoded)
                else:
                    self.verify_binary(item)
            elif isinstance(item, dict):
                for child in item.values():
                    visit(child)
            elif isinstance(item, list):
                for child in item:
                    visit(child)

        visit(value)
        return sorted(found.values(), key=lambda r: (r["sha256"], r["schema_id"]))

    def dereferenced_grants(self, operation: str, payload: dict, model_assets: list[dict]) -> list[dict]:
        """Minimal Contracts v2.1 dereferenced grants matching `grants.dereferenced`."""
        direct = self.direct_refs(payload)
        out: dict[tuple, dict] = {}

        def add(*refs: dict | None) -> None:
            for ref in refs:
                if ref is None:
                    continue
                key = tuple(ref[k] for k in sorted(REF_KEYS))
                out[key] = ref

        def add_prepare_set(script_ref: dict) -> None:
            add(script_ref)
            script = self.value(script_ref)
            add(script["reading_book"])
            va_ref = script["voice_assignment"]
            add(va_ref)
            add(self.value(va_ref)["voice_library"])
            add(script.get("pronunciations"))

        if operation in {
            "cast.segment",
            "cast.mentions",
            "conductor.plan",
            "conductor.plan_window",
            "voice.suggest",
            "voice.preview",
        }:
            add(*direct)
        elif operation == "cast.attribute":
            add(*direct)
            candidates = self.value(payload["cast_candidates"])
            add(*candidates.get("mention_sets", []))
        elif operation in {"voice.prepare", "voice.render"}:
            add_prepare_set(payload["script"])
            add(payload.get("pronunciations"))
        elif operation == "voice.synthesize":
            rr_ref = payload["render_request"]
            rr = self.value(rr_ref)
            add(rr_ref, rr.get("pronunciations"))
            add_prepare_set(rr["script"])
        elif operation == "voice.timing":
            take_ref = payload["take"]
            take = self.value(take_ref)
            add(take_ref, payload["render_request"], take["audio"])
        elif operation == "voice.export":
            add(*direct)
            for sref in payload["scripts"]:
                add_prepare_set(sref)
            for tref in payload["takes"]:
                take = self.value(tref)
                rr_ref = take["render_request"]
                add(tref, take["audio"], rr_ref, self.value(rr_ref).get("pronunciations"))
        else:
            add(*self.references(payload))
        add(*model_assets)
        return sorted(out.values(), key=lambda r: (r["sha256"], r["schema_id"]))

    def invocation(
        self,
        operation: str,
        payload: dict,
        profile_id: str | None = None,
        profile: dict | None = None,
        features: list[str] | None = None,
    ) -> dict:
        self.sequence += 1
        chosen = profile or self.profile(operation, profile_id)
        grants = self.dereferenced_grants(operation, payload, chosen.get("model_assets", []))
        invocation = {
            "execution_id": f"integration-{self.sequence}",
            "attempt_id": f"attempt-{self.sequence}",
            "request": {
                "operation_id": operation,
                "operation_version": 2,
                "payload": payload,
                "input_artifacts": grants,
                "required_features": features or [],
                "execution_profile": chosen,
            },
        }
        self.contracts.validate("invocation.schema.json", invocation)
        return invocation

    def execute(self, invocation: dict, expect_error: str | None = None) -> list[dict]:
        operation = invocation["request"]["operation_id"]
        label = f"{self.sequence:03d}-{operation}"
        (self.directory / f"{label}-request.json").write_bytes(rfc8785.dumps(invocation))
        started = time.monotonic()
        proc = self.invoke(invocation)
        elapsed = time.monotonic() - started
        (self.directory / f"{label}-events.ndjson").write_text(proc.stdout)
        if proc.stderr:
            (self.directory / f"{label}-stderr.txt").write_text(proc.stderr)
        events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        assert events, f"{operation}: no events; exit {proc.returncode}: {proc.stderr}"
        terminal = []
        for sequence, event in enumerate(events):
            self.contracts.validate("event.schema.json", event)
            assert event["sequence"] == sequence, event
            assert event["execution_id"] == invocation["execution_id"]
            assert event["attempt_id"] == invocation["attempt_id"]
            if event["type"] in {"completed", "failed", "cancelled"}:
                terminal.append(event)
        assert terminal == [events[-1]], f"{operation}: exactly one terminal event required"
        if expect_error:
            assert terminal[0]["type"] == "failed", terminal
            assert terminal[0]["error"]["code"] == expect_error, terminal
        else:
            assert (
                terminal[0]["type"] == "completed"
            ), f"{operation}: {terminal[0]} stderr:{proc.stderr}"
            assert proc.returncode == 0, f"{operation}: exit {proc.returncode}"
            assert (
                terminal[0]["result"]["input_dependencies"]
                == invocation["request"]["input_artifacts"]
            )
            for out_ref in terminal[0]["result"]["output_refs"]:
                self.contracts.validate("common.schema.json", out_ref)
                if out_ref["media_type"] == "application/json":
                    decoded = self.value(out_ref)
                    kind = out_ref["schema_id"].removeprefix("whisperbook.")
                    self.contracts.validate(f"artifacts/{kind}.schema.json", decoded)
                else:
                    self.verify_binary(out_ref)
        self.report.append(
            {
                "operation": operation,
                "elapsed_seconds": round(elapsed, 4),
                "events": len(events),
                "grants": len(invocation["request"]["input_artifacts"]),
                "terminal": terminal[0]["type"],
            }
        )
        return events

    def invoke(self, invocation: dict) -> subprocess.CompletedProcess:
        owner = invocation["request"]["operation_id"].split(".")[0]
        return subprocess.run(
            [str(self.binary(owner)), "execute", "--store", str(self.store)],
            input=json.dumps(invocation, ensure_ascii=False),
            text=True,
            capture_output=True,
            timeout=180,
        )

    def run(
        self, operation: str, payload: dict, **kwargs: Any
    ) -> tuple[dict[str, dict], list[dict]]:
        events = self.execute(self.invocation(operation, payload, **kwargs))
        outputs = {
            ref["schema_id"].removeprefix("whisperbook."): ref
            for ref in events[-1]["result"]["output_refs"]
        }
        return outputs, events

    def one(self, operation: str, payload: dict, kind: str, **kwargs: Any) -> dict:
        return self.run(operation, payload, **kwargs)[0][kind]

    def chapter_slice_ref(self, reading_book: dict, chapter: dict) -> dict:
        blocks_by_id = {b["block_id"]: b for b in reading_book["blocks"]}
        slice_blocks = [
            {
                "block_id": blocks_by_id[bid]["block_id"],
                "text": blocks_by_id[bid]["text"],
                "role": blocks_by_id[bid]["role"],
            }
            for bid in chapter["block_ids"]
            if bid in blocks_by_id
        ]
        return self.put(
            "chapter_slice",
            {
                "chapter_id": chapter["chapter_id"],
                "title": chapter["title"],
                "language": reading_book["language"],
                "extent": "chapter",
                "blocks": slice_blocks,
            },
        )

    def check_audio(self, take_ref: dict) -> int:
        take = self.value(take_ref)
        data = self.read(take["audio"])
        assert take["sample_frames"] > 0 and len(data) > 0
        if take.get("encoding") == "wav":
            with wave.open(io.BytesIO(data), "rb") as audio:
                assert audio.getframerate() == take["sample_rate"]
                assert audio.getnchannels() == take["channels"]
                assert audio.getnframes() == take["sample_frames"]
                assert audio.getsampwidth() == 2
        else:
            assert data[:4] == b"OggS", "Opus take must be valid OggS container"
        return take["sample_frames"]


def run_book(
    directory: Path,
    language: str,
    speech: bool = False,
    pipeline: Pipeline | None = None,
    voice_profile: dict | None = None,
    voice_library: dict | None = None,
    cast_profile: dict | None = None,
) -> dict:
    pipeline = pipeline or Pipeline(directory)
    text = (ROOT / "fixtures" / "stories" / f"{language}.txt").read_text()
    source = pipeline.one(
        "document.capture",
        {
            "content_utf8": text,
            "source_name": f"{language}.txt",
            "media_type": "text/plain",
            "language": language,
        },
        "source_snapshot",
    )
    raw = pipeline.one("document.extract", {"source_snapshot": source}, "raw_book")
    reading = pipeline.one(
        "document.prepare", {"raw_book": raw, "language": language}, "reading_book"
    )
    reading_doc = pipeline.value(reading)
    chapters = reading_doc["chapters"]
    assert len(chapters) >= 2, "Authored fixture chapter structure was lost"

    slices = [pipeline.chapter_slice_ref(reading_doc, ch) for ch in chapters]
    segmentations = [
        pipeline.one(
            "cast.segment",
            {"chapter_slice": sl, "chapter_id": ch["chapter_id"]},
            "segmentation",
            profile=cast_profile,
        )
        for ch, sl in zip(chapters, slices)
    ]
    mentions = [
        pipeline.one(
            "cast.mentions",
            {"chapter_slice": sl, "segmentation": seg},
            "mentions",
            profile=cast_profile,
        )
        for sl, seg in zip(slices, segmentations)
    ]
    candidates = pipeline.one(
        "cast.reconcile", {"mention_sets": mentions}, "cast_candidates", profile=cast_profile
    )
    labels = {
        label
        for c in pipeline.value(candidates)["candidates"]
        for label in c.get("labels", [])
    }
    assert {"Elsa", "Tom"} <= labels, labels
    for candidate in pipeline.value(candidates)["candidates"]:
        pipeline.one(
            "cast.describe",
            {"cast_candidates": candidates, "candidate_id": candidate["candidate_id"]},
            "character_sheet",
            profile=cast_profile,
        )

    engine = "system-say" if speech else "diagnostic"
    preset = ("Samantha" if language == "en" else "Thomas") if speech else "tone"
    voice_library = voice_library or pipeline.put(
        "voice_library",
        {
            "voices": [
                {
                    "voice_id": f"{engine}-{language}",
                    "engine_id": engine,
                    "preset_id": preset,
                    "language": language,
                    "gender": "female",
                    "license": (
                        "Apple system voice license"
                        if speech
                        else "MIT; diagnostic tone, not speech"
                    ),
                    "model_assets": [],
                }
            ]
        },
    )
    v_features = [] if speech else ["diagnostic.audio"]
    profile = voice_profile or pipeline.profile("voice.render", f"{engine}-v2")
    assignment = pipeline.one(
        "voice.suggest",
        {"cast_candidates": candidates, "voice_library": voice_library},
        "voice_assignment",
        profile=profile,
        features=v_features,
    )

    scripts, all_takes, all_timings = [], [], []
    utterance_count, sample_frames = 0, 0
    for chapter, sl, segmentation in zip(chapters, slices, segmentations):
        attribution = pipeline.one(
            "cast.attribute",
            {
                "chapter_slice": sl,
                "segmentation": segmentation,
                "cast_candidates": candidates,
            },
            "attribution",
            profile=cast_profile,
        )
        script = pipeline.one(
            "conductor.plan",
            {
                "reading_book": reading,
                "segmentation": segmentation,
                "attribution": attribution,
                "voice_assignment": assignment,
            },
            "script",
        )
        scripts.append(script)
        for utterance in pipeline.value(script)["utterances"]:
            outputs, _ = pipeline.run(
                "voice.render",
                {
                    "script": script,
                    "utterance_id": utterance["utterance_id"],
                    "return_timing": True,
                },
                profile=profile,
                features=v_features,
            )
            take = outputs["take"]
            timing = outputs["timing"]
            sample_frames += pipeline.check_audio(take)
            all_takes.append(take)
            all_timings.append(timing)
            utterance_count += 1

    exported = pipeline.one(
        "voice.export",
        {
            "scripts": scripts,
            "takes": all_takes,
            "timings": all_timings,
            "format": "wav",
            "metadata": {"title": f"Story ({language})", "author": "Whisperbook"},
        },
        "export_manifest",
        profile=profile,
        features=v_features,
    )
    artifact = pipeline.value(exported)
    filename = f"{language}-full.wav"
    (pipeline.directory / filename).write_bytes(pipeline.read(artifact["audio"]))
    corrections = pipeline.put("corrections", {"corrections": []})
    pipeline.one(
        "document.reconcile",
        {"reading_book": reading, "corrections": corrections},
        "reconciliation",
    )
    report = {
        "language": language,
        "wire_version": pipeline.capabilities["document"]["wire_version"],
        "speech_quality_evidence": False,
        "audio_profile": profile["profile_id"],
        "execution_profile": profile,
        "cast_profile": cast_profile,
        "chapters": len(chapters),
        "utterances": utterance_count,
        "sample_frames": sample_frames,
        "export": {"artifact": exported, "filename": filename},
        "operations": pipeline.report,
        "capabilities": pipeline.capabilities,
    }
    (directory / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "pipeline")
    parser.add_argument("--language", choices=["en", "fr", "both"], default="both")
    parser.add_argument(
        "--speech", action="store_true", help="Explicit macOS system speech; no neural model claim"
    )
    args = parser.parse_args()
    for language in ["en", "fr"] if args.language == "both" else [args.language]:
        report = run_book(args.output / language, language, args.speech)
        print(
            json.dumps(
                {
                    key: report[key]
                    for key in [
                        "language",
                        "wire_version",
                        "audio_profile",
                        "chapters",
                        "utterances",
                        "sample_frames",
                    ]
                }
            )
        )
