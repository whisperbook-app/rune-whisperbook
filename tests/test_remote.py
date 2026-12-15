import copy
import json
import sys
import time
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pipeline import Pipeline, run_book
from remote import Companion, RemotePipeline


@pytest.fixture
def companion(tmp_path):
    local = Pipeline(tmp_path / "local")
    host = Companion(tmp_path / "companion", local)
    try:
        yield host
    finally:
        host.close()


def test_real_processors_through_https(tmp_path, companion):
    remote = RemotePipeline(tmp_path / "remote", companion)
    report = run_book(remote.directory, "fr", pipeline=remote)
    assert report["chapters"] == 2
    assert report["utterances"] >= 8
    assert report["export"]["artifact"]["schema_id"] == "whisperbook.export_manifest"
    assert (remote.directory / report["export"]["filename"]).is_file()


def test_lost_submission_duplicate_restart_and_exact_transfer(tmp_path, companion):
    pipeline = Pipeline(tmp_path / "client")
    invocation = pipeline.invocation("document.capture", {"content_utf8": "Été 🌿.\nChapter 2\nHello.",
        "media_type": "text/plain", "source_name": "fixture.txt", "language": "fr"})
    body = {"execution_id": "lost-response", "book_id": companion.book, "request": invocation["request"]}
    companion.request("POST", "/v2/executions", body)  # Simulate discarding the receipt.
    duplicate = companion.request("POST", "/v2/executions", body)
    assert duplicate["snapshot"]["execution_id"] == "lost-response"
    changed = copy.deepcopy(body)
    changed["request"]["payload"]["content_utf8"] = "Different content"
    with pytest.raises(urllib.error.HTTPError) as conflict:
        companion.request("POST", "/v2/executions", changed)
    assert conflict.value.code == 409
    with pytest.raises(urllib.error.HTTPError) as denied:
        companion.request("GET", "/v2/capabilities", token="invalid-integration-bearer")
    assert denied.value.code == 401
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        observed = companion.request("GET", "/v2/executions/lost-response")
        if observed["snapshot"]["state"] == "completed":
            break
        time.sleep(0.05)
    else:
        pytest.fail(str(observed))
    result = observed["snapshot"]["result"]
    companion.stop()
    companion.start()
    recovered = companion.request("GET", "/v2/executions/lost-response")
    assert recovered["snapshot"]["state"] == "completed"
    assert recovered["snapshot"]["result"] == result
    for reference in result["output_refs"]:
        companion.download(reference, pipeline)
        pipeline.references(reference)
    reference = next(r for r in result["output_refs"] if r["schema_id"] == "whisperbook.source_snapshot")
    source = pipeline.value(reference)
    assert pipeline.read(source["content"]) == body["request"]["payload"]["content_utf8"].encode()
    raw = pipeline.read(source["content"])
    part = companion.request("GET", f"/v2/artifacts/{source['content']['sha256']}?book_id={companion.book}",
                             headers={"Range": "bytes=0-3"})
    assert part == raw[:4]
