"""Export the Mini's French model inputs (tokens, style row, speed) for the 12 phone sentences, plus a Mac reference.

    .venv-kitten/bin/python phone/kitten_mini_export.py .cache/phone-kitten Camille [int4]
"""
import json, struct, sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kitten2
from kittenml.kittentts2_tiny import KittenTTS2Tiny
out = Path(sys.argv[1]); voice = sys.argv[2]; weights = sys.argv[3] if len(sys.argv) > 3 else None
m = KittenTTS2Tiny(str(kitten2.snapshot("mini")), threads=2)
if weights:  # the Mac reference uses the same graph as the phone (int8 or int4)
    for entry in m.config["languages"].values():
        entry["model_file"] = entry["model_files"][weights]
texts = json.loads((Path(kitten2.HERE) / "texts.json").read_text())["fr"]
lang, key = m.resolve_voice(voice, "fr")
pack = m._pack(lang, key)
recs = []
with open(out / "inputs.bin", "wb") as f:
    chunks = [(i, ps) for i, t in enumerate(texts, 1) for ps in m.frontend(t, lang)[0]]
    f.write(struct.pack("<i", len(chunks)))
    for i, ps in chunks:
        tok = m._tokens(ps)
        style = pack[min(len(tok) - 1, pack.shape[0] - 1)].astype(np.float32)
        f.write(struct.pack("<ii", i, len(tok))); f.write(np.asarray(tok, np.int64).tobytes())
        f.write(style.tobytes()); f.write(struct.pack("<f", 1.0))
        t0 = time.perf_counter(); wav, dur = m._run(lang, tok, style[None], 1.0); dt = time.perf_counter() - t0
        recs.append({"i": i, "tokens": len(tok), "samples": int(wav.size), "dur": [int(x) for x in np.asarray(dur).ravel()], "mac_s": round(dt, 3)})
(out / "mac-reference.json").write_text(json.dumps({"voice": voice, "texts": texts, "chunks": recs}, ensure_ascii=False))
print(len(texts), "sentences,", len(recs), "chunks; tokens", [r["tokens"] for r in recs])
print("mac 2 threads speed", round(sum(r["mac_s"] for r in recs) / (sum(r["samples"] for r in recs) / 24000), 3))
