"""Released Document C ABI: real PDF batches, wire events and cancellation."""
import ctypes
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pipeline import Pipeline, ROOT, WORKSPACE


def pdf_fixture(pages):
    """Generate synthetic input; no book, parser source or sibling test helper is shared."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for page in range(1, pages + 1):
        page_id = len(objects) + 1
        kids.append(f"{page_id} 0 R")
        content = f"BT /F1 12 Tf 50 700 Td (Synthetic page {page}.) Tj ET".encode()
        objects.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] "
                        f"/Resources << /Font << /F1 3 0 R >> >> /Contents {page_id + 1} 0 R >>").encode())
        objects.append(f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream")
    objects[1] = f"<< /Type /Pages /Count {pages} /Kids [{' '.join(kids)}] >>".encode()
    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, value in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f"{number} 0 obj\n".encode() + value + b"\nendobj\n")
    xref = len(data)
    data.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        data.extend(f"{offset:010} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(data)


class DocumentAbi:
    event_type = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t)
    cancel_type = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)

    def __init__(self, pipeline):
        directory = (ROOT / WORKSPACE["repositories"]["document"]["directory"]).resolve()
        extension = "dylib" if sys.platform == "darwin" else "so"
        path = Path(os.environ.get("WHISPERBOOK_DOCUMENT_LIBRARY",
                    str(directory / "target" / "release" / f"libwhisperbook_document.{extension}")))
        if not path.exists():
            pytest.skip("Build the independent Document release library before ABI integration")
        self.lib = ctypes.CDLL(str(path))
        self.lib.wb_document_call.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        self.lib.wb_document_call.restype = ctypes.c_void_p
        self.lib.wb_document_free.argtypes = [ctypes.c_void_p]
        self.lib.wb_document_call_with_events.argtypes = [
            ctypes.c_char_p, ctypes.c_char_p, self.event_type, self.cancel_type, ctypes.c_void_p]
        self.lib.wb_document_call_with_events.restype = ctypes.c_void_p
        self.pipeline = pipeline
        binary = Path(os.environ.get("WHISPERBOOK_DOCUMENT_BINARY",
                      str(directory / "target" / "release" / "whisperbook-document")))
        capability = json.loads(subprocess.check_output([str(binary), "describe"], text=True))
        pipeline.contracts.validate("capabilities.schema.json", capability)
        pipeline.capabilities["document"] = capability

    def decode(self, pointer):
        assert pointer
        try:
            return ctypes.string_at(pointer).decode("utf-8")
        finally:
            self.lib.wb_document_free(pointer)

    def call(self, invocation):
        payload = invocation if isinstance(invocation, str) else json.dumps(invocation)
        return self.decode(self.lib.wb_document_call(str(self.pipeline.store).encode(), payload.encode()))

    def extract(self, invocation, cancel_at=None):
        callbacks, errors = [], []
        state = {"inside": True, "cancel": False}

        @self.event_type
        def progress(_user, pointer, length):
            # A callback exception must never escape the C boundary.
            try:
                assert state["inside"]
                raw = ctypes.string_at(pointer, length)
                value = json.loads(raw)
                self.pipeline.contracts.validate("event.schema.json", value)
                callbacks.append((raw, value))
                if cancel_at is not None and value["done"] >= cancel_at:
                    state["cancel"] = True
            except Exception as error:
                errors.append(str(error))
                state["cancel"] = True

        @self.cancel_type
        def cancelled(_user):
            return int(state["cancel"])

        pointer = self.lib.wb_document_call_with_events(
            str(self.pipeline.store).encode(), json.dumps(invocation).encode(), progress, cancelled, None)
        state["inside"] = False
        raw_stream = self.decode(pointer)
        assert not errors, errors
        events = [json.loads(line) for line in raw_stream.splitlines() if line]
        for sequence, value in enumerate(events):
            self.pipeline.contracts.validate("event.schema.json", value)
            assert value["sequence"] == sequence
            assert value["execution_id"] == invocation["execution_id"]
            assert value["attempt_id"] == invocation["attempt_id"]
        replay = [line.encode() for line in raw_stream.splitlines() if json.loads(line).get("type") == "progress"]
        assert replay == [raw for raw, _ in callbacks]
        return events, [value for _, value in callbacks]


def captured(pipeline, abi, pages):
    source_bytes = pipeline.put("source_bytes", pdf_fixture(pages), "application/pdf")
    invocation = pipeline.invocation("document.capture", {"content_artifact": source_bytes,
        "source_name": "synthetic-batches.pdf", "media_type": "application/pdf", "language": "en"})
    events = [json.loads(line) for line in abi.call(invocation).splitlines()]
    assert events[-1]["type"] == "completed"
    return next(event["artifact"] for event in events if event.get("artifact", {}).get("schema_id") == "whisperbook.source_snapshot")


def test_pdf_2390_pages_through_released_streaming_abi(tmp_path):
    pipeline = Pipeline(tmp_path)
    abi = DocumentAbi(pipeline)
    source = captured(pipeline, abi, 2390)
    events, progress = abi.extract(pipeline.invocation("document.extract", {"source_snapshot": source}))
    assert progress[0]["done"] == 0 and progress[-1]["done"] == 2390
    assert all(event["total"] == 2390 for event in progress)
    counts = [event["done"] for event in progress]
    assert counts == sorted(counts) and len(counts) > 2
    assert all(right - left <= 32 for left, right in zip(counts, counts[1:]))
    assert [event["type"] for event in events if event["type"] in {"completed", "failed", "cancelled"}] == ["completed"]
    raw_ref = next(event["artifact"] for event in events if event.get("artifact", {}).get("schema_id") == "whisperbook.raw_book")
    raw = pipeline.value(raw_ref)
    pipeline.contracts.validate("artifacts/raw_book.schema.json", raw)
    assert len(raw["source_units"]) == 2390
    assert [unit["page"] for unit in raw["source_units"]] == list(range(1, 2391))
    text = pipeline.read(raw["source_text"]).decode()
    assert "Synthetic page 1." in text and "Synthetic page 2390." in text


def test_stream_callback_can_cancel_before_publishing_pdf_artifacts(tmp_path):
    pipeline = Pipeline(tmp_path)
    abi = DocumentAbi(pipeline)
    source = captured(pipeline, abi, 96)
    events, progress = abi.extract(pipeline.invocation("document.extract", {"source_snapshot": source}), cancel_at=32)
    assert progress[-1]["done"] == 32
    assert [event["type"] for event in events if event["type"] in {"completed", "failed", "cancelled"}] == ["cancelled"]
    assert not any(event["type"] == "artifact" for event in events)
