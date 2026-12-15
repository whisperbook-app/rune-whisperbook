"""Product integration, exercised through independently built executables."""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_isolation import check
from pipeline import Pipeline, run_book


def test_independent_repositories():
    assert check() == []


def test_french_closing_quote_stays_in_its_sentence(tmp_path):
    pipeline = Pipeline(tmp_path)
    text = "Chapitre 1\n\nAlice posa sa tasse. « Allons-nous jusqu’à la mer ? » demanda-t-elle.\n"
    source = pipeline.one("document.capture", {"content_utf8": text, "source_name": "dialogue.txt",
        "media_type": "text/plain", "language": "fr"}, "source_snapshot")
    raw = pipeline.one("document.extract", {"source_snapshot": source}, "raw_book")
    reading_ref = pipeline.one("document.prepare", {"raw_book": raw, "language": "fr"}, "reading_book")
    reading = pipeline.value(reading_ref)
    chapter = reading["chapters"][0]
    chapter_slice = pipeline.chapter_slice_ref(reading, chapter)
    segmentation = pipeline.value(pipeline.one("cast.segment", {"chapter_slice": chapter_slice,
        "chapter_id": chapter["chapter_id"]}, "segmentation"))
    blocks = {block["block_id"]: block["text"] for block in reading["blocks"]}
    sentences = []
    for span in segmentation["spans"]:
        selected = blocks[span["block_id"]].encode()[span["range"]["start"]:span["range"]["end"]].decode()
        assert any(character.isalnum() for character in selected), "Punctuation-only speech passage"
        sentences.append(selected)
    assert any("mer ? »" in sentence for sentence in sentences)


@pytest.mark.parametrize("language", ["en", "fr"])
def test_complete_book_pipeline(tmp_path, language):
    report = run_book(tmp_path / language, language)
    assert report["chapters"] >= 2
    assert report["utterances"] >= 8
    assert {entry["operation"] for entry in report["operations"]} == {
        "document.capture", "document.extract", "document.prepare", "document.reconcile",
        "cast.segment", "cast.mentions", "cast.reconcile", "cast.attribute", "cast.describe",
        "voice.suggest", "conductor.plan", "voice.render", "voice.export"}
    assert report["speech_quality_evidence"] is False


@pytest.mark.parametrize("owner", ["document", "cast", "voice", "conductor"])
def test_required_feature_negotiation(tmp_path, owner):
    pipeline = Pipeline(tmp_path)
    cap = pipeline.describe(owner)
    operation = cap["operations"][0]["operation_id"]
    # Negotiation precedes payload handling. Use that operation's fully typed example.
    from pipeline import ROOT, WORKSPACE, execution_profile_from
    contracts = (ROOT / WORKSPACE["repositories"]["contracts"]["directory"]).resolve()
    import json
    invocation = json.loads((contracts / "examples" / "operations" / f"{operation}.json").read_text())
    invocation["request"]["execution_profile"] = copy.deepcopy(
        execution_profile_from(cap["operations"][0]["profiles"][0])
    )
    invocation["request"]["required_features"] = ["unimplemented.required.semantic.v999"]
    # Examples deliberately use nonresolving refs. Unsupported semantics must fail before I/O.
    pipeline.execute(invocation, expect_error="unsupported")
