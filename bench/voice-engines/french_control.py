#!/usr/bin/env python3
"""Is the high French word error the engine's fault or the recogniser's?

Takes the French sentences from the round-trip run (the 30 the recogniser got
most wrong plus 30 others), and has the same recogniser transcribe:
  - the macOS system voice "Thomas" reading them (control),
  - Supertonic 3 with each built-in voice,
  - Supertonic 3 with more synthesis steps.
If the control is transcribed well and the engine is not, the engine is mispronouncing.

    .venv/bin/python french_control.py
"""
from __future__ import annotations

import json
import random
import statistics as st
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bench  # noqa: E402
import roundtrip as rt  # noqa: E402


def main():
    import numpy as np
    import sherpa_onnx as so
    import soundfile as sf

    models = HERE / ".cache" / "models"
    rows = json.loads((HERE / "results" / "roundtrip-supertonic3-steps5-fr.json").read_text())["rows"]
    worst = sorted(rows, key=lambda r: -r["wer"])[:30]
    rest = [r for r in rows if r not in worst]
    random.seed(7)
    sample = worst + random.sample(rest, 30)

    w = models / "sherpa-onnx-whisper-turbo"
    rec = so.OfflineRecognizer.from_whisper(
        encoder=str(w / "turbo-encoder.int8.onnx"), decoder=str(w / "turbo-decoder.int8.onnx"),
        tokens=str(w / "turbo-tokens.txt"), language="fr", task="transcribe", num_threads=6)

    def hear(x, sr):
        s = rec.create_stream()
        s.accept_waveform(sr, x)
        rec.decode_stream(s)
        return s.result.text.strip()

    _, tts = bench.build("supertonic3-steps5", models, 4)
    keep = HERE / "samples" / "roundtrip" / "french-control"
    keep.mkdir(parents=True, exist_ok=True)
    out = []
    tmp = Path(tempfile.mkdtemp())
    for k, r in enumerate(sample):
        text = r["text"]
        rec_row = {"i": r["i"], "text": text, "group": "worst" if k < 30 else "other", "chars": len(text)}
        # control: macOS voice
        f = tmp / "c.wav"
        subprocess.run(["say", "-v", "Thomas", "-o", str(f), "--data-format=LEI16@22050", text], check=True)
        x, sr = sf.read(str(f), dtype="float32")
        heard = hear(x, sr)
        rec_row["control"] = rt.align(rt.norm(text), rt.norm(heard))["wer"]
        rec_row["control_heard"] = heard
        if k < 6:
            sf.write(str(keep / f"{r['i']:03d}-control-thomas.wav"), x, sr, subtype="PCM_16")
        # engine, each voice, 5 steps; and voice 0 with 10 and 16 steps
        for label, sid, steps in [(f"voice{v}", v, 5) for v in range(tts.num_speakers)] + [("voice0-steps10", 0, 10), ("voice0-steps16", 0, 16)]:
            g = so.GenerationConfig()
            g.sid = sid
            g.num_steps = steps
            g.extra["lang"] = "fr"
            a = tts.generate(text, g)
            x = np.asarray(a.samples, dtype=np.float32)
            heard = hear(x, a.sample_rate)
            rec_row[label] = rt.align(rt.norm(text), rt.norm(heard))["wer"]
            if label == "voice0":
                rec_row["voice0_heard"] = heard
                if k < 6:
                    sf.write(str(keep / f"{r['i']:03d}-supertonic-voice0.wav"), x, a.sample_rate, subtype="PCM_16")
        out.append(rec_row)
        if (k + 1) % 10 == 0:
            print(f"{k + 1}/60", file=sys.stderr)
    (HERE / "results" / "french-control.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))

    cols = ["control"] + [f"voice{v}" for v in range(tts.num_speakers)] + ["voice0-steps10", "voice0-steps16"]
    lines = ["# French control: engine or recogniser?", "",
             "Sixty French sentences from the round-trip run: the 30 the recogniser got most wrong with Supertonic 3, and 30 others. "
             "The same recogniser transcribed the macOS voice Thomas (control) and Supertonic 3 with each built-in voice and with more synthesis steps.", "",
             "Mean word error against the text:", "",
             "| Reader | The 30 worst | 30 others | Short sentences (under 40 characters) |", "| --- | --- | --- | --- |"]
    for c in cols:
        a = [r[c] for r in out if r["group"] == "worst"]
        b = [r[c] for r in out if r["group"] == "other"]
        s = [r[c] for r in out if r["chars"] < 40]
        name = "macOS Thomas (control)" if c == "control" else "Supertonic 3, " + c.replace("voice", "voice ").replace("-steps", ", steps ")
        lines.append(f"| {name} | {100 * st.mean(a):.0f}% | {100 * st.mean(b):.0f}% | {100 * st.mean(s):.0f}% ({len(s)}) |")
    lines += ["", "The six worst, as heard:", "", "| Text | Control heard | Supertonic 3 voice 0 heard |", "| --- | --- | --- |"]
    for r in out[:6]:
        lines.append(f"| {r['text'][:90]} | {r['control_heard'][:90]} | {r['voice0_heard'][:90]} |")
    (HERE / "results" / "french-control.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
