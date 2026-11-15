"""Published CLI/C ABI conformance for bounded Script v1 windows.

Only authored synthetic inputs are used. The large case samples two windows;
it deliberately never collects a whole large Script or all of its windows.
Build the independently owned modules before running this integration suite.
WHISPERBOOK_CONDUCTOR_BINARY / WHISPERBOOK_CONDUCTOR_LIBRARY may select the
frozen host release under test (otherwise the root Pipeline debug paths apply).
"""
from __future__ import annotations

import copy
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import rfc8785

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pipeline import Pipeline  # noqa: E402


TOKEN = "conductor.script_windows.v1"
DEREFERENCED = "grants.dereferenced.v1"
CAP = 131072
BOOK = "authored-window-book"
CHAPTER = "original-chapter"


class WindowPipeline(Pipeline):
    """Keep the existing integration harness and separate advertised features."""

    def binary(self, owner):
        override = os.environ.get(f"WHISPERBOOK_{owner.upper()}_BINARY")
        return Path(override).resolve() if override else super().binary(owner)

    def profile(self, operation, profile_id=None):
        profile = dict(super().profile(operation, profile_id))
        profile.pop("features", None)  # Capability metadata, not ExecutionProfile.
        return profile


class Local:
    """The documented local JSON envelope over either public transport."""

    def __init__(self, pipeline, transport, directory):
        self.pipeline = pipeline
        self.transport = transport
        directory.mkdir(parents=True, exist_ok=True)
        self.db = directory / "book.db"
        self.revision = 0
        self.sequence = 0
        self.library = None
        if transport == "cabi":
            suffix = "dylib" if sys.platform == "darwin" else "so"
            path = Path(os.environ.get("WHISPERBOOK_CONDUCTOR_LIBRARY",
                        str(pipeline.binary("conductor").parent / f"libwhisperbook_conductor.{suffix}")))
            if not path.is_file():
                pytest.skip(f"Build the independent Conductor C ABI first: {path}")
            self.library = ctypes.CDLL(str(path))
            self.library.wb_conductor_call.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
            self.library.wb_conductor_call.restype = ctypes.c_void_p
            self.library.wb_conductor_free.argtypes = [ctypes.c_void_p]
            self.library.wb_conductor_free.restype = None

    def call(self, action, *, error=None, validate=True, **payload):
        request = {"schema_version": 1, "action": action,
                   "store_path": str(self.pipeline.store), **payload}
        # Invalid requests are sent intentionally by a few rejection tests.
        if error is None and validate:
            self.pipeline.contracts.validate("conductor-local-call.schema.json", request)
        data = rfc8785.dumps(request)
        if self.library is not None:
            pointer = self.library.wb_conductor_call(os.fsencode(self.db), data)
            assert pointer, "C ABI returned a null response"
            try:
                wire = ctypes.string_at(pointer)
            finally:
                self.library.wb_conductor_free(pointer)
        else:
            result = subprocess.run([str(self.pipeline.binary("conductor")), "call", "--db", str(self.db)],
                                    input=data, capture_output=True, check=True, timeout=180)
            wire = result.stdout.rstrip(b"\n")
        response = json.loads(wire)
        self.pipeline.contracts.validate("conductor-local-response.schema.json", response)
        if error:
            assert response["ok"] is False, response
            assert response["error"]["code"] == error, response
            return response["error"]
        assert response["ok"] is True, response
        if action in {"head", "page", "command_bounded"}:
            assert len(wire) <= payload.get("max_bytes", CAP), (len(wire), action)
            assert len(rfc8785.dumps(response)) <= payload.get("max_bytes", CAP)
        return response["result"]

    def command(self, kind, payload, *, accepted=True, command=None):
        if command is None:
            self.sequence += 1
            command = {"book_id": BOOK, "command_id": f"window-command-{self.sequence}",
                       "expected_revision": self.revision, "type": kind, "payload": payload}
        self.pipeline.contracts.validate("conductor-command.schema.json", command)
        ack = self.call("command_bounded", command=command, max_bytes=4096)
        receipt_artifact = self.pipeline.value(ack["receipt_ref"])
        self.pipeline.contracts.validate("artifacts/command_receipt.schema.json", receipt_artifact)
        assert self.pipeline.read(ack["receipt_ref"]) == rfc8785.dumps(receipt_artifact)
        receipt = receipt_artifact["receipt"]
        assert receipt["accepted"] is accepted, receipt
        for key in ["book_id", "command_id", "accepted", "revision", "event_cursor"]:
            assert ack[key] == receipt[key]
        if not accepted:
            assert ack["error"]["code"] == receipt["error"]["code"]
            assert ack["error"]["retryable"] == receipt["error"]["retryable"]
            assert len(ack["error"]["message"]) <= 512
        self.revision = receipt["revision"]
        return command, ack, receipt

    def head(self, **kwargs):
        return self.call("head", book_id=BOOK, snapshot_versions=[3], max_bytes=4096, **kwargs)

    def page(self, collection, **kwargs):
        return self.call("page", book_id=BOOK, revision=self.revision,
                         collection=collection, max_items=2, max_bytes=CAP, **kwargs)

    def adopt(self, fragment, *, grants=None, **kwargs):
        return self.command("adopt_script_fragment", {"fragment": fragment,
                            "input_artifacts": (self.pipeline.references(fragment)
                                                if grants is None else grants)}, **kwargs)


def authored(pipeline, language, count=6, block_count=None):
    """Real UTF-8 ranges and source maps, with stable source placement IDs."""
    sentences = (["The door opened. ", "Snow fell softly. ", "A lamp glowed. ",
                  "The owl waited. ", "A star shone ✨. ", "Morning came. "] if language == "en" else
                 ["La porte s’ouvrit. ", "La neige tombait. ", "Une lampe brillait. ",
                  "Le hibou attendait. ", "Une étoile brillait ✨. ", "Le matin arriva. "])
    # The large case uses independent blocks, avoiding an indivisibly huge page row.
    blocks, raw_blocks, maps, spans, decisions = [], [], [], [], []
    content, offset = [], 0
    block_count = count if block_count is None else block_count
    assert 1 <= block_count <= count
    ordinal = 0
    for i in range(block_count):
        sentence_count = count // block_count + (i < count % block_count)
        pieces = [sentences[(ordinal + j) % len(sentences)] for j in range(sentence_count)]
        text = "".join(pieces)
        size = len(text.encode())
        block = f"block-{i:06d}"
        content.append(text)
        raw_blocks.append({"block_id": block, "text": text,
                           "source_range": {"start": offset, "end": offset + size}})
        blocks.append({"block_id": block, "text": text, "role": "narration",
                       "source_ranges": [{"start": offset, "end": offset + size}]})
        maps.append({"block_id": block, "reading_range": {"start": 0, "end": size},
                     "raw_block_id": block, "raw_range": {"start": 0, "end": size}})
        local_offset = 0
        for piece in pieces:
            end = local_offset + len(piece.encode())
            spans.append({"span_id": f"span-{ordinal:06d}", "block_id": block,
                          "range": {"start": local_offset, "end": end}, "kind": "narration"})
            decisions.append({"span_id": f"span-{ordinal:06d}", "speaker_kind": "narrator",
                              "confidence": 1, "alternatives": [], "evidence": []})
            local_offset = end
            ordinal += 1
        offset += size
    source_bytes = pipeline.put("source_bytes", "".join(content).encode(), "text/plain")
    source = pipeline.put("source_snapshot", {"source_name": f"authored-{language}.txt",
        "media_type": "text/plain", "language": language, "content": source_bytes})
    raw = pipeline.put("raw_book", {"source_snapshot": source, "source_text": source_bytes,
        "language": language, "blocks": raw_blocks, "coverage": {"status": "complete"}})
    reading = pipeline.put("reading_book", {"raw_book": raw, "language": language,
        "chapters": [{"chapter_id": CHAPTER, "title": "Authored chapter",
                      "block_ids": [b["block_id"] for b in blocks]}],
        "blocks": blocks, "source_map": maps, "coverage": {"status": "complete"}})
    segmentation = pipeline.put("segmentation", {"reading_book": reading,
        "chapter_id": CHAPTER, "spans": spans})
    candidates = pipeline.put("cast_candidates", {"mention_sets": [], "candidates": [], "base_cast": None})
    attribution = pipeline.put("attribution", {"reading_book": reading,
        "segmentation": segmentation, "cast_candidates": candidates, "decisions": decisions})
    library = pipeline.put("voice_library", {"voices": [{"voice_id": f"diagnostic-{language}",
        "engine_id": "diagnostic", "preset_id": "tone", "language": language,
        "license": "MIT; authored diagnostic test", "model_assets": []}]})
    assignment = pipeline.put("voice_assignment", {"cast_candidates": candidates,
        "voice_library": library, "assignments": [], "narrator_voice_id": f"diagnostic-{language}"})
    return {"source": source, "inputs": {"reading_book": reading, "segmentation": segmentation,
            "attribution": attribution, "voice_assignment": assignment}, "count": count}


def plan(pipeline, local, book, *, error=None, features=None, grants=None, **limits):
    payload = {**book["inputs"], **limits}
    if "start_ordinal" not in limits and "cursor" not in limits:
        payload["start_ordinal"] = 0
    if "invocation_template" in book:
        # The large immutable authored DAG was checked once by Pipeline. Avoid
        # making Python revalidate ~75k rows for each sampled native request.
        pipeline.sequence += 1
        invocation = copy.deepcopy(book["invocation_template"])
        invocation.update(execution_id=f"integration-{pipeline.sequence}",
                          attempt_id=f"attempt-{pipeline.sequence}")
    else:
        # Construct a valid envelope through Pipeline before installing a
        # deliberately malformed operation payload for native rejection tests.
        invocation = pipeline.invocation("conductor.plan_window",
            {**book["inputs"], "start_ordinal": 0},
            features=[TOKEN])
    invocation["request"]["payload"] = payload
    invocation["request"]["required_features"] = [TOKEN] if features is None else features
    if grants is not None:
        invocation["request"]["input_artifacts"] = grants
    if error is None:
        pipeline.contracts.validate("invocation.schema.json", invocation)
    events = local.call("execute", invocation=invocation, validate=error is None)
    assert events
    for sequence, event in enumerate(events):
        pipeline.contracts.validate("event.schema.json", event)
        assert (event["sequence"], event["execution_id"], event["attempt_id"]) == (
            sequence, invocation["execution_id"], invocation["attempt_id"])
    assert [e for e in events if e["type"] in {"completed", "failed", "cancelled"}] == [events[-1]]
    if error:
        assert events[-1]["type"] == "failed", events[-1]
        assert events[-1]["error"]["code"] == error, events[-1]
        return None
    assert events[-1]["type"] == "completed", events[-1]
    result = events[-1]["result"]
    assert result["input_dependencies"] == invocation["request"]["input_artifacts"]
    fragment_ref, script_ref = result["output_refs"]
    assert fragment_ref["schema_id"] == "whisperbook.script_fragment"
    assert script_ref["schema_id"] == "whisperbook.script"
    fragment, script = pipeline.value(fragment_ref), pipeline.value(script_ref)
    for kind, ref, value in [("script_fragment", fragment_ref, fragment), ("script", script_ref, script)]:
        pipeline.contracts.validate(f"artifacts/{kind}.schema.json", value)
        assert pipeline.read(ref) == rfc8785.dumps(value)
    assert fragment["script"] == script_ref
    assert script["schema_version"] == 1
    assert fragment["inputs"] == book["inputs"]
    assert {key: script[key] for key in book["inputs"]} == book["inputs"]
    key = hashlib.sha256(rfc8785.dumps({"semantics": "whisperbook.conductor.plan_window.v1",
                                     "inputs": book["inputs"]})).hexdigest()
    assert fragment["plan_key"] == key
    assert fragment["chapter_id"] == script["chapter_id"] == CHAPTER
    assert fragment["total_utterances"] == book["count"]
    assert fragment["end_ordinal"] - fragment["start_ordinal"] == len(script["utterances"])
    final = fragment["end_ordinal"] == book["count"]
    assert fragment["status"] == ("final" if final else "partial")
    assert fragment["next_cursor"] == (None if final else {"plan_key": key, "ordinal": fragment["end_ordinal"]})
    complete = fragment["start_ordinal"] == 0 and final
    assert result["coverage"]["status"] == ("complete" if complete else "partial")
    assert len(script["utterances"]) <= limits.get("max_utterances", 64)
    assert script_ref["byte_length"] <= limits.get("max_script_bytes", CAP)
    return fragment_ref, fragment, script_ref, script


def open_actor(pipeline, local, book):
    profile = pipeline.profile("voice.prepare", "diagnostic-v1")
    local.command("open_book", {"source_snapshot": book["source"], "profile": profile,
                              "input_artifacts": pipeline.references([book["source"], profile["model_assets"]])})
    refs = list(book["inputs"].values())
    grants = (book["invocation_template"]["request"]["input_artifacts"]
              if "invocation_template" in book else pipeline.references(refs))
    local.command("accept_artifacts", {"artifacts": refs, "input_artifacts": grants})


@pytest.fixture(params=["cli", "cabi"])
def runtime(tmp_path, request):
    pipeline = WindowPipeline(tmp_path / "pipeline")
    local = Local(pipeline, request.param, tmp_path / "authority")
    return pipeline, local


@pytest.mark.parametrize("language", ["en", "fr"])
def test_window_rows_limits_negotiation_and_voice(runtime, language):
    pipeline, local = runtime
    capabilities = local.call("describe")
    assert capabilities == pipeline.describe("conductor")
    for operation in ["conductor.plan", "conductor.plan_window"]:
        cap = next(o for o in capabilities["operations"] if o["operation_id"] == operation)
        assert TOKEN in cap["features"]
        if operation == "conductor.plan_window":
            assert any(TOKEN in p.get("features", []) for p in cap["profiles"])
        else:
            assert all("features" not in p for p in cap["profiles"])
    book = authored(pipeline, language)
    legacy = pipeline.one("conductor.plan", book["inputs"], "script")
    legacy_bytes = pipeline.read(legacy)
    first = plan(pipeline, local, book, max_utterances=2)
    second = plan(pipeline, local, book, cursor=first[1]["next_cursor"], max_utterances=3)
    third = plan(pipeline, local, book, cursor=second[1]["next_cursor"], max_utterances=64)
    assert first[3]["utterances"] + second[3]["utterances"] + third[3]["utterances"] == pipeline.value(legacy)["utterances"]
    assert plan(pipeline, local, book, max_utterances=6)[2] == legacy
    assert pipeline.read(legacy) == legacy_bytes
    exact = plan(pipeline, local, book, max_script_bytes=first[2]["byte_length"])
    assert exact[2] == first[2]
    smaller = plan(pipeline, local, book, max_script_bytes=first[2]["byte_length"] - 1)
    assert len(smaller[3]["utterances"]) == 1
    empty = plan(pipeline, local, book, start_ordinal=6)
    assert empty[3]["utterances"] == [] and empty[1]["next_cursor"] is None
    for payload, code in [({"max_script_bytes": 1}, "resource_exhausted"),
                          ({"max_utterances": 65}, "invalid_input"),
                          ({"max_utterances": 0}, "invalid_input"),
                          ({"max_script_bytes": CAP + 1}, "invalid_input"),
                          ({"constraints": {}}, "invalid_input"),
                          ({"start_ordinal": 7}, "invalid_input"),
                          ({"cursor": {"plan_key": "f" * 64, "ordinal": 0}}, "conflict")]:
        plan(pipeline, local, book, error=code, **payload)
    plan(pipeline, local, book, features=[], error="invalid_input")
    plan(pipeline, local, book, features=[TOKEN, "authored.unknown.feature"], error="unsupported")
    # Direct-only authorization follows the exact operation's advertised capability.
    direct = list(book["inputs"].values())
    window_cap = next(o for o in capabilities["operations"] if o["operation_id"] == "conductor.plan_window")
    if DEREFERENCED in window_cap["features"]:
        assert plan(pipeline, local, book, features=[TOKEN], grants=direct, max_utterances=2)[2] == first[2]
        # This advertises which inputs may be dereferenced; it is not requested
        # output semantics and must never enter required_features.
        plan(pipeline, local, book, features=[TOKEN, DEREFERENCED], grants=direct, error="unsupported")
    else:
        plan(pipeline, local, book, grants=direct, error="invalid_input")
        plan(pipeline, local, book, features=[TOKEN, DEREFERENCED], grants=direct, error="unsupported")
    aliased = copy.deepcopy(pipeline.references(book["inputs"]))
    next(r for r in aliased if r == book["inputs"]["reading_book"])["byte_length"] += 1
    plan(pipeline, local, book, grants=aliased, error="invalid_input")
    aliased_book = copy.deepcopy(book)
    aliased_book["inputs"]["reading_book"]["byte_length"] += 1
    # Construct this request without recursively resolving an intentionally bad ref.
    invocation = pipeline.invocation("conductor.plan_window", {**book["inputs"], "start_ordinal": 0}, features=[TOKEN])
    invocation["request"]["payload"]["reading_book"] = aliased_book["inputs"]["reading_book"]
    invocation["request"]["input_artifacts"].append(aliased_book["inputs"]["reading_book"])
    events = local.call("execute", invocation=invocation)
    assert events[-1]["type"] == "failed" and events[-1]["error"]["code"] == "integrity_failure"
    # An invalid decision after the requested interval must still be validated.
    bad = copy.deepcopy(book)
    attribution = pipeline.value(book["inputs"]["attribution"])
    attribution["decisions"].append({**attribution["decisions"][-1], "span_id": "unknown-outside-window"})
    bad["inputs"]["attribution"] = pipeline.put("attribution", attribution)
    plan(pipeline, local, bad, max_utterances=1, error="invalid_input")
    attribution["decisions"][-1] = attribution["decisions"][-2]
    bad["inputs"]["attribution"] = pipeline.put("attribution", attribution)
    plan(pipeline, local, bad, max_utterances=1, error="invalid_input")
    voice = pipeline.profile("voice.prepare", "diagnostic-v1")
    invocation = pipeline.invocation("voice.prepare", {"script": first[2],
        "utterance_id": first[3]["utterances"][0]["utterance_id"]}, profile=voice)
    assert TOKEN not in invocation["request"]["required_features"]
    events = pipeline.execute(invocation)
    render = next(r for r in events[-1]["result"]["output_refs"] if r["schema_id"] == "whisperbook.render_request")
    assert pipeline.value(render)["script"] == first[2]


@pytest.mark.parametrize("language", ["en", "fr"])
def test_fragment_adoption_gaps_replay_overlap_and_bounded_reads(runtime, language):
    pipeline, local = runtime
    book = authored(pipeline, language)
    prefix = plan(pipeline, local, book, max_utterances=2)
    tail = plan(pipeline, local, book, start_ordinal=4, max_utterances=2)
    overlap = plan(pipeline, local, book, start_ordinal=1, max_utterances=2)
    open_actor(pipeline, local, book)
    command, ack, receipt = local.adopt(tail[0])
    assert receipt["result"]["accepted_through"] == 0
    assert receipt["result"]["coverage_complete"] is False
    assert receipt["result"]["added_utterance_count"] == 2
    assert local.command(None, None, command=command)[1:] == (ack, receipt)
    _, duplicate_ack, duplicate = local.adopt(tail[0])
    assert duplicate["result"]["added_utterance_count"] == 0
    assert duplicate_ack["revision"] == ack["revision"] + 1
    local.adopt(prefix[0])
    before = local.head()
    assert before["script_mode"] == "windowed"
    assert before["counts"]["utterances"] == 4
    assert before["contiguous_ready_utterances"] == 0
    chapters = local.page("chapters")["items"]
    assert chapters[0]["coverage"] == {"plan_key": prefix[1]["plan_key"], "accepted_through": 2,
                                         "total_utterances": 6, "complete": False}
    first_page = local.page("utterances", chapter_id=CHAPTER)
    assert [r["ordinal"] for r in first_page["items"]] == [0, 1]
    assert all(r["script"] == prefix[2] for r in first_page["items"])
    next_page = local.page("utterances", chapter_id=CHAPTER, cursor=first_page["next_cursor"])
    assert [r["ordinal"] for r in next_page["items"]] == [4, 5]
    assert all(r["script"] == tail[2] for r in next_page["items"])
    anchored = local.call("page", book_id=BOOK, revision=local.revision,
                          collection="utterances", chapter_id=CHAPTER,
                          anchor_logical_utterance_id=next_page["items"][0]["utterance"]["logical_utterance_id"],
                          max_items=1, max_bytes=4096)
    assert anchored["items"] == next_page["items"][:1]
    # Covered collection position is 2; the canonical source ordinal is 4.
    assert anchored["resolved_cursor"] == {"book_id": BOOK, "revision": local.revision,
        "collection": "utterances", "chapter_id": CHAPTER, "offset": 2}
    assert anchored["next_cursor"]["offset"] == 3
    missing = local.call("page", book_id=BOOK, revision=local.revision,
                         collection="utterances", anchor_logical_utterance_id="not-a-current-placement")
    assert missing["reset_required"] and missing["reset_reason"] == "anchor_missing"
    assert missing["items"] == [] and missing["next_cursor"] is None
    assert "resolved_cursor" not in missing
    _, _, rejected = local.adopt(overlap[0], accepted=False)
    assert rejected["error"]["code"] == "conflict"
    assert local.head() == before
    stale_command = {**command, "command_id": "stale-expected-revision"}
    _, _, rejected = local.command(None, None, command=stale_command, accepted=False)
    assert rejected["error"]["code"] == "conflict"
    assert local.head() == before
    assert local.page("utterances", chapter_id=CHAPTER) == first_page
    assert local.page("utterances", chapter_id=CHAPTER, cursor=first_page["next_cursor"]) == next_page
    reading = pipeline.value(book["inputs"]["reading_book"])
    assert local.page("reading_blocks")["items"] == [
        {"chapter_id": CHAPTER, "block": block,
         "source_map": [m for m in reading["source_map"] if m["block_id"] == block["block_id"]]}
        for block in reading["blocks"][:2]]
    for collection in ["work", "readiness", "reading_blocks", "fragments", "events", "accepted_artifacts"]:
        page = local.page(collection)
        assert len(page["items"]) <= 2
        assert not (page["has_more"] and not page["items"])
        if collection == "work":
            assert isinstance(page["runnable"], bool)
    local.call("observe", book_id=BOOK, error="unsupported")
    local.call("work", book_id=BOOK, error="unsupported")
    local.call("head", book_id=BOOK, snapshot_versions=[999], error="unsupported")
    ahead = {"book_id": BOOK, "revision": local.revision, "collection": "utterances",
             "chapter_id": CHAPTER, "offset": 999}
    reset = local.page("utterances", chapter_id=CHAPTER, cursor=ahead)
    assert reset["reset_required"] and reset["reset_reason"] == "cursor_ahead"
    assert reset["items"] == [] and not reset["has_more"] and reset["next_cursor"] is None
    local.call("page", book_id=BOOK, revision=local.revision, collection="readiness",
               cursor=first_page["next_cursor"], error="invalid_input")
    old_revision = local.revision
    middle = plan(pipeline, local, book, start_ordinal=2, max_utterances=2)
    _, _, completed = local.adopt(middle[0])
    assert completed["result"]["accepted_through"] == 6
    assert completed["result"]["coverage_complete"] is True
    reset = local.call("page", book_id=BOOK, revision=old_revision, collection="utterances",
                       chapter_id=CHAPTER, cursor=first_page["next_cursor"], max_bytes=4096)
    assert reset["reset_reason"] == "revision_changed" and reset["items"] == []
    # A fresh process / C ABI handle sees durable coverage, without legacy flattening.
    restarted = Local(pipeline, local.transport, local.db.parent)
    assert restarted.head() == local.head()
    restarted.call("observe", book_id=BOOK, error="unsupported")


def test_stale_basis_legacy_script_and_indivisible_page(runtime):
    pipeline, local = runtime
    book = authored(pipeline, "fr")
    first = plan(pipeline, local, book, max_utterances=2)
    tail = plan(pipeline, local, book, start_ordinal=4)
    open_actor(pipeline, local, book)
    # The supplied manifest marks the carrier as a partial window, preventing a
    # host from presenting that known carrier as a complete legacy chapter.
    _, _, rejected = local.command("accept_artifacts", {"artifacts": [first[2]],
        "input_artifacts": pipeline.references(first[0])}, accepted=False)
    assert rejected["error"]["code"] == "unsupported"
    local.adopt(first[0])
    _, _, rejected = local.command("accept_artifacts", {"artifacts": [first[2]],
        "input_artifacts": pipeline.references(first[2])}, accepted=False)
    assert rejected["error"]["code"] == "unsupported"
    script = pipeline.one("conductor.plan", book["inputs"], "script")
    _, _, rejected = local.command("accept_artifacts", {"artifacts": [script],
        "input_artifacts": pipeline.references(script)}, accepted=False)
    assert rejected["error"]["code"] == "unsupported"
    reading = pipeline.value(book["inputs"]["reading_book"])
    reading["chapters"][0]["title"] = "Explicit new reading basis"
    changed = pipeline.put("reading_book", reading)
    local.command("accept_artifacts", {"artifacts": [changed], "input_artifacts": pipeline.references(changed)})
    before = local.head()
    _, _, rejected = local.adopt(tail[0], accepted=False)
    assert rejected["error"]["code"] == "conflict"
    assert local.head() == before
    # A separate actor retains the full legacy plan and rejects fragment arrival.
    whole = Local(pipeline, local.transport, local.db.parent / "legacy")
    open_actor(pipeline, whole, book)
    whole.command("accept_artifacts", {"artifacts": [script], "input_artifacts": pipeline.references(script)})
    legacy_before = whole.call("observe", book_id=BOOK)
    _, _, rejected = whole.adopt(first[0], accepted=False)
    assert rejected["error"]["code"] == "conflict"
    assert whole.call("observe", book_id=BOOK) == legacy_before
    assert whole.head()["script_mode"] == "whole"
    # An ordinary Script with no manifest association retains legacy behavior;
    # content alone is not enough to infer that a chapter was planned partially.
    unmarked = Local(pipeline, local.transport, local.db.parent / "unmarked")
    open_actor(pipeline, unmarked, book)
    unmarked.command("accept_artifacts", {"artifacts": [first[2]],
        "input_artifacts": pipeline.references(first[2])})
    assert len(unmarked.call("observe", book_id=BOOK)["snapshot"]["utterances"]) == 2
    _, _, rejected = unmarked.adopt(tail[0], accepted=False)
    assert rejected["error"]["code"] == "conflict"
    # UTF-8 byte count, not character count, controls an indivisible block row.
    big = authored(pipeline, "fr", count=1200, block_count=1)
    oversized = Local(pipeline, local.transport, local.db.parent / "oversized")
    open_actor(pipeline, oversized, big)
    oversized.call("page", book_id=BOOK, revision=oversized.revision, collection="reading_blocks",
                   max_items=1, max_bytes=4096, error="resource_exhausted")


def test_large_75117_utterance_windows_are_bounded(tmp_path):
    pipeline = WindowPipeline(tmp_path / "pipeline")
    local = Local(pipeline, "cli", tmp_path / "authority")
    book = authored(pipeline, "fr", count=75117, block_count=39923)
    book["invocation_template"] = pipeline.invocation("conductor.plan_window",
        {**book["inputs"], "start_ordinal": 0}, features=[TOKEN])
    first = plan(pipeline, local, book)
    tail = plan(pipeline, local, book, start_ordinal=75116)
    assert len(first[3]["utterances"]) == 64
    assert len(tail[3]["utterances"]) == 1
    assert first[1]["end_ordinal"] == 64 and tail[1]["end_ordinal"] == 75117
    assert first[3]["utterances"][0]["block_id"] == "block-000000"
    assert tail[3]["utterances"][0]["block_id"] == "block-039922"
    open_actor(pipeline, local, book)
    def fragment_grants(window):
        # Native adoption still verifies the full closure on every command.
        refs = book["invocation_template"]["request"]["input_artifacts"] + [window[0], window[2]]
        return sorted(refs, key=lambda r: (r["sha256"], r["schema_id"]))

    _, _, receipt = local.adopt(tail[0], grants=fragment_grants(tail))
    assert receipt["result"]["accepted_through"] == 0
    assert receipt["result"]["coverage_complete"] is False
    local.adopt(first[0], grants=fragment_grants(first))
    head = local.head()
    assert head["counts"]["utterances"] == 65
    assert head["counts"]["reading_blocks"] == 39923
    for collection in ["chapters", "reading_blocks", "utterances", "readiness", "work", "fragments"]:
        page = local.page(collection)
        assert len(page["items"]) <= 2
        assert not (page["has_more"] and not page["items"])
