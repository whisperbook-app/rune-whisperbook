"""Large-model grants remain integrity checked without whole-file heap copies."""
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pipeline import Pipeline


def test_verified_binary_grant_detects_later_same_size_mutation(tmp_path):
    pipeline = Pipeline(tmp_path)
    original = b"immutable model fixture"
    reference = {"schema_id": "whisperbook.model_asset", "schema_version": 1,
                 "sha256": hashlib.sha256(original).hexdigest(),
                 "media_type": "application/octet-stream", "byte_length": len(original)}
    path = pipeline.store / "objects" / reference["sha256"]
    path.write_bytes(original)
    assert pipeline.references(reference) == [reference]
    assert pipeline.references(reference) == [reference]
    path.write_bytes(b"X" * len(original))
    with pytest.raises(AssertionError):
        pipeline.references(reference)
