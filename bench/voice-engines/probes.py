#!/usr/bin/env python3
"""Two small follow-up probes for Supertonic 3, using the same recogniser.

1. Short French lines: does reading them more slowly, or together with the
   sentence before, stop them being garbled?
2. Numbers: are digits read correctly, compared with the same number written
   out in words?

    .venv/bin/python probes.py
"""
from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bench  # noqa: E402
import roundtrip as rt  # noqa: E402

NUMBERS = {
    "en": [
        ("In 1969 the first men walked on the Moon.", "In nineteen sixty-nine the first men walked on the Moon."),
        ("The ship sailed on the 24th of February, 1815.", "The ship sailed on the twenty-fourth of February, eighteen fifteen."),
        ("About 35% of adults sleep less than 7 hours.", "About thirty-five percent of adults sleep less than seven hours."),
        ("The company employs 12,400 people in 27 countries.", "The company employs twelve thousand four hundred people in twenty-seven countries."),
        ("Prices rose by 4.5% in 2011.", "Prices rose by four point five percent in twenty eleven."),
        ("Water boils at 100 degrees at sea level.", "Water boils at one hundred degrees at sea level."),
    ],
    "fr": [
        ("Le 24 février 1815, le navire entra dans le port.", "Le vingt-quatre février mille huit cent quinze, le navire entra dans le port."),
        ("En 1969, les premiers hommes ont marché sur la Lune.", "En mille neuf cent soixante-neuf, les premiers hommes ont marché sur la Lune."),
        ("Près de 35 % des adultes dorment moins de 7 heures.", "Près de trente-cinq pour cent des adultes dorment moins de sept heures."),
        ("L'entreprise emploie 12 400 personnes dans 27 pays.", "L'entreprise emploie douze mille quatre cents personnes dans vingt-sept pays."),
        ("Les prix ont augmenté de 4,5 % en 2011.", "Les prix ont augmenté de quatre virgule cinq pour cent en deux mille onze."),
        ("L'eau bout à 100 degrés au niveau de la mer.", "L'eau bout à cent degrés au niveau de la mer."),
    ],
}


def main():
    import numpy as np
    import sherpa_onnx as so

    models = HERE / ".cache" / "models"
    _, tts = bench.build("supertonic3-steps5", models, 4)
    w = models / "sherpa-onnx-whisper-turbo"
    recs = {lang: so.OfflineRecognizer.from_whisper(
        encoder=str(w / "turbo-encoder.int8.onnx"), decoder=str(w / "turbo-decoder.int8.onnx"),
        tokens=str(w / "turbo-tokens.txt"), language=lang, task="transcribe", num_threads=6) for lang in ("en", "fr")}

    def say(text, lang, speed=1.0, sid=0):
        g = so.GenerationConfig()
        g.sid = sid
        g.num_steps = 5
        g.speed = speed
        g.extra["lang"] = lang
        a = tts.generate(text, g)
        s = recs[lang].create_stream()
        s.accept_waveform(a.sample_rate, np.asarray(a.samples, dtype=np.float32))
        recs[lang].decode_stream(s)
        return s.result.text.strip()

    def wer(ref, hyp):
        return rt.align(rt.norm(ref), rt.norm(hyp))["wer"]

    lines = ["# Supertonic 3: follow-up probes", ""]

    # 1. short French lines
    rows = json.loads((HERE / "results" / "roundtrip-supertonic3-steps5-fr.json").read_text())["rows"]
    short = [r for r in rows if len(r["text"]) < 40 and r["i"] > 1][:40]
    res = {"alone": [], "slower (0.8)": [], "with previous sentence": [], "previous + short, read separately": []}
    for r in short:
        prev = rows[r["i"] - 2]["text"]
        res["alone"].append(wer(r["text"], say(r["text"], "fr")))
        res["slower (0.8)"].append(wer(r["text"], say(r["text"], "fr", speed=0.8)))
        merged = prev + " " + r["text"]
        res["with previous sentence"].append(wer(merged, say(merged, "fr")))
        res["previous + short, read separately"].append(wer(merged, say(prev, "fr") + " " + say(r["text"], "fr")))
    lines += ["## Short French lines", "",
              f"{len(short)} French sentences under 40 characters from the round-trip run, voice 0.", "",
              "| How it was read | Mean word error | Share badly garbled (over 30%) |", "| --- | --- | --- |"]
    for k, v in res.items():
        lines.append(f"| {k} | {100 * st.mean(v):.0f}% | {100 * sum(x > 0.3 for x in v) / len(v):.0f}% |")
    lines += ["", "The last two rows cover the same text (the previous sentence plus the short one), so they compare directly.", ""]

    # 2. numbers
    lines += ["## Numbers", "", "Each sentence was read twice: with digits, and with the numbers written out. "
              "The transcript of the digit version should contain the same numbers.", "",
              "| Lang | Text with digits | Heard (digits version) | Heard (written-out version) |", "| --- | --- | --- | --- |"]
    for lang, pairs in NUMBERS.items():
        for digits, words in pairs:
            lines.append(f"| {lang} | {digits} | {say(digits, lang)} | {say(words, lang)} |")
    out = HERE / "results" / "probes.md"
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
