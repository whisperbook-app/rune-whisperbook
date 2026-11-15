#!/usr/bin/env python3
"""Transcribe a folder of takes written by pocket_april.py and score them like roundtrip.py.

    .venv/bin/python score_wavs.py --dir samples/pocket-april/fr --lang fr
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import roundtrip as rt  # noqa: E402
from summarize import flag  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--lang", required=True)
    ap.add_argument("--threads", type=int, default=6)
    a = ap.parse_args()

    import sherpa_onnx as so
    import soundfile as sf

    meta = json.loads((a.dir / "meta.json").read_text())
    w = HERE / ".cache" / "models" / "sherpa-onnx-whisper-turbo"
    rec = so.OfflineRecognizer.from_whisper(
        encoder=str(w / "turbo-encoder.int8.onnx"), decoder=str(w / "turbo-decoder.int8.onnx"),
        tokens=str(w / "turbo-tokens.txt"), language=a.lang, task="transcribe", num_threads=a.threads)
    rows = []
    for r in meta["rows"]:
        x, sr = sf.read(str(a.dir / f"{r['i']:03d}.wav"), dtype="float32")
        s = rec.create_stream()
        s.accept_waveform(sr, x)
        rec.decode_stream(s)
        heard = s.result.text.strip()
        al = rt.align(rt.norm(r["text"]), rt.norm(heard))
        fail = []
        length = flag(len(r["text"]), r["audio_s"])
        if length:
            fail.append(f"length: {length}")
        if al["del_run"] >= rt.RUN:
            fail.append(f"{al['del_run']} words missing in a row")
        if al["ins_run"] >= rt.RUN:
            fail.append(f"{al['ins_run']} extra words in a row")
        rows.append({**r, "heard": heard, **al, "fail": fail})
    out = {"engine": meta["engine"], "lang": a.lang, "n": len(rows), "rtf": meta["rtf"],
           "audio_s": round(sum(r["audio_s"] for r in rows), 1), "rows": rows}
    (a.dir / "scored.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    k = sum(1 for r in rows if r["fail"])
    short = [r for r in rows if len(r["text"]) < 40]
    print(f"{meta['engine']} {a.lang}: {len(rows)} takes, {k} failed ({100 * rt.upper_bound(k, len(rows)):.1f}% upper bound), "
          f"speed {meta['rtf']}, mean word error {100 * st.mean(r['wer'] for r in rows):.1f}%, "
          f"median {100 * st.median(r['wer'] for r in rows):.1f}%, "
          f"heard almost exactly {100 * sum(r['wer'] <= 0.10 for r in rows) / len(rows):.0f}%")
    if short:
        print(f"  short sentences (under 40 characters): {len(short)}, mean word error {100 * st.mean(r['wer'] for r in short):.0f}%, "
              f"badly garbled {100 * sum(r['wer'] > 0.3 for r in short) / len(short):.0f}%")
    for r in rows:
        if r["fail"]:
            print("  FAIL", r["i"], r["fail"], "|", r["text"][:70], "=>", r["heard"][:90])


if __name__ == "__main__":
    main()
