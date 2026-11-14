#!/usr/bin/env python3
"""Transcription round-trip check.

Takes the opening sentences of a public-domain novel, synthesizes each one with
an engine, has a speech recogniser transcribe the audio, and compares the
transcript with the text. It looks for runs of missing words (text the engine
dropped) and runs of extra words (audio past the text), and reports an upper
bound on the failure rate.

    .venv/bin/python roundtrip.py --engine supertonic3-steps5 --lang fr --n 300
    .venv/bin/python roundtrip.py --report

A recogniser makes its own mistakes, above all on names and numbers, so single
word differences are not counted as failures. Only runs are.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import statistics as st
import sys
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bench  # noqa: E402
from summarize import flag  # noqa: E402

BOOKS = {
    "en": (HERE / ".cache" / "dl" / "texts-en" / "pg1342.txt", "It is a truth universally acknowledged"),
    "fr": (HERE / ".cache" / "dl" / "texts-fr" / "pg17989.txt", "Le 24 février 1815"),
}
ABBREV = ["Mr.", "Mrs.", "Messrs.", "Dr.", "St.", "M.", "Mme.", "Mlle.", "MM."]
RUN = 4  # a run of this many missing or extra words counts as a failure
DOT = "․"  # stand-in for the dot of an abbreviation while splitting


def load_sentences(lang: str, n: int) -> list[str]:
    path, start = BOOKS[lang]
    t = path.read_text(encoding="utf-8", errors="replace")
    a = t.find("*** START OF")
    b = t.find("*** END OF")
    t = t[(t.find("\n", a) + 1 if a >= 0 else 0):(b if b > 0 else None)]
    i = t.find(start)
    if i < 0:
        raise SystemExit(f"opening sentence not found in {path.name}")
    t = re.sub(r"\[[^\]]*\]", " ", t[i:]).replace("_", "")
    out: list[str] = []
    for para in re.split(r"\n\s*\n", t):
        p = " ".join(para.split())
        if not p:
            continue
        if len(p) < 60 and (p.upper() == p or re.match(r"^(chapter|chapitre)\b", p, re.I)):
            continue  # headings
        p = p.replace("--", "—")
        for ab in ABBREV:
            p = p.replace(ab, ab[:-1] + DOT)
        for s in re.split(r"(?<=[.!?…])[\"”»]?\s+(?=[\"“«—A-ZÀ-ÖØ-Þ])", p):
            s = bench.strip_marks(s.replace(DOT, ".")).strip().lstrip(",;: ")
            if 20 <= len(s) <= 220 and len(s.split()) >= 4:
                out.append(s)
                if len(out) == n:
                    return out
    return out


def norm(s: str) -> list[str]:
    s = unicodedata.normalize("NFKC", s).lower().replace("’", "'").replace("œ", "oe").replace("æ", "ae")
    s = re.sub(r"[^\w' ]+", " ", s).replace("_", " ")
    return [w.strip("'") for w in s.split() if w.strip("'")]


def align(ref: list[str], hyp: list[str]) -> dict:
    """Word-level edit distance with the longest runs of deletions and insertions."""
    n, m = len(ref), len(hyp)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        d[i][0] = i
    for j in range(1, m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        ri = ref[i - 1]
        row, prev = d[i], d[i - 1]
        for j in range(1, m + 1):
            row[j] = min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (ri != hyp[j - 1]))
    ops = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and d[i][j] == d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            ops.append("=" if ref[i - 1] == hyp[j - 1] else "s")
            i, j = i - 1, j - 1
        elif i > 0 and d[i][j] == d[i - 1][j] + 1:
            ops.append("d")
            i -= 1
        else:
            ops.append("i")
            j -= 1
    ops.reverse()

    def longest(kind: str) -> int:
        best = cur = 0
        for o in ops:
            cur = cur + 1 if o == kind else 0
            best = max(best, cur)
        return best

    return {"wer": d[n][m] / max(1, n), "del_run": longest("d"), "ins_run": longest("i"),
            "dels": ops.count("d"), "ins": ops.count("i"), "subs": ops.count("s")}


def upper_bound(k: int, n: int, conf: float = 0.95) -> float:
    """One-sided upper confidence bound on a failure rate after k failures in n trials."""
    if n == 0:
        return 1.0
    if k >= n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(60):
        p = (lo + hi) / 2
        cdf = sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))
        if cdf > 1 - conf:
            lo = p
        else:
            hi = p
    return hi


def run(engine: str, lang: str, n: int, threads: int, models: Path):
    import numpy as np
    import sherpa_onnx as so
    import soundfile as sf

    sentences = load_sentences(lang, n)
    _, tts = bench.build(engine, models, threads)
    voice = bench.PLAN[engine][lang]
    g = bench.gen_config(so, engine, lang, voice, models)
    w = models / "sherpa-onnx-whisper-turbo"
    rec = so.OfflineRecognizer.from_whisper(
        encoder=str(w / "turbo-encoder.int8.onnx"), decoder=str(w / "turbo-decoder.int8.onnx"),
        tokens=str(w / "turbo-tokens.txt"), language=lang, task="transcribe", num_threads=threads)

    keep = HERE / "samples" / "roundtrip" / f"{engine}-{lang}"
    rows = []
    t_syn = t_asr = audio_total = 0.0
    for i, text in enumerate(sentences, 1):
        t0 = time.perf_counter()
        a = tts.generate(text, g)
        t_syn += time.perf_counter() - t0
        x = np.asarray(a.samples, dtype=np.float32)
        dur = len(x) / a.sample_rate if len(x) else 0.0
        audio_total += dur
        t0 = time.perf_counter()
        s = rec.create_stream()
        s.accept_waveform(a.sample_rate, x)
        rec.decode_stream(s)
        hyp = s.result.text
        t_asr += time.perf_counter() - t0
        al = align(norm(text), norm(hyp))
        length = flag(len(text), dur)
        fail = []
        if length:
            fail.append(f"length: {length}")
        if al["del_run"] >= RUN:
            fail.append(f"{al['del_run']} words missing in a row")
        if al["ins_run"] >= RUN:
            fail.append(f"{al['ins_run']} extra words in a row")
        rows.append({"i": i, "text": text, "heard": hyp.strip(), "audio_s": round(dur, 2), **al, "fail": fail})
        if fail:
            keep.mkdir(parents=True, exist_ok=True)
            sf.write(str(keep / f"{i:03d}.wav"), x, a.sample_rate, subtype="PCM_16")
        if i % 50 == 0:
            print(f"{engine} {lang}: {i}/{len(sentences)}  failures so far {sum(1 for r in rows if r['fail'])}", file=sys.stderr)
    out = {"engine": engine, "lang": lang, "n": len(rows), "audio_s": round(audio_total, 1),
           "synth_s": round(t_syn, 1), "asr_s": round(t_asr, 1), "rows": rows}
    (HERE / "results" / f"roundtrip-{engine}-{lang}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    k = sum(1 for r in rows if r["fail"])
    print(f"DONE {engine} {lang}: {k} failures in {len(rows)}; median word error {st.median(r['wer'] for r in rows):.3f}", file=sys.stderr)


def report():
    lines = ["# Transcription round-trip check", "",
             "Each sentence was synthesized, transcribed by a speech recogniser (Whisper large-v3-turbo, int8, through sherpa-onnx) "
             "and compared with the text. Text was cleaned of quotation marks and turn dashes first.",
             f"A take fails when its length is implausible, or when {RUN} or more words in a row are missing from, or added to, the transcript.",
             "Word error includes the recogniser's own mistakes, so it is a ceiling on the engine's error, not a measure of it.", "",
             "| Engine | Language | Sentences | Audio (min) | Failed | Failure rate | 95% upper bound | Median word error | Takes with word error ≤ 10% |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    details = []
    for p in sorted((HERE / "results").glob("roundtrip-*.json")):
        r = json.loads(p.read_text())
        rows = r["rows"]
        n = len(rows)
        fails = [x for x in rows if x["fail"]]
        k = len(fails)
        good = sum(1 for x in rows if x["wer"] <= 0.10)
        lines.append(f"| {r['engine']} | {r['lang']} | {n} | {r['audio_s'] / 60:.1f} | {k} | {100 * k / n:.1f}% | "
                     f"{100 * upper_bound(k, n):.1f}% | {100 * st.median(x['wer'] for x in rows):.1f}% | {100 * good / n:.0f}% |")
        details += ["", f"## {r['engine']}, {r['lang']}", ""]
        if fails:
            details += ["Failed takes:", "", "| # | Why | Text | Heard |", "| --- | --- | --- | --- |"]
            for x in fails[:25]:
                details.append(f"| {x['i']} | {'; '.join(x['fail'])} | {x['text'][:110]} | {x['heard'][:110]} |")
            if len(fails) > 25:
                details.append(f"| | … {len(fails) - 25} more | | |")
        else:
            details.append("No failed take.")
        worst = sorted((x for x in rows if not x["fail"]), key=lambda x: -x["wer"])[:6]
        details += ["", "Largest differences among the takes that passed (often the recogniser's own errors):", "",
                    "| # | Word error | Text | Heard |", "| --- | --- | --- | --- |"]
        for x in worst:
            details.append(f"| {x['i']} | {100 * x['wer']:.0f}% | {x['text'][:110]} | {x['heard'][:110]} |")
    out = HERE / "results" / "roundtrip.md"
    out.write_text("\n".join(lines + details) + "\n")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine")
    ap.add_argument("--lang")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--threads", type=int, default=3)
    ap.add_argument("--models", type=Path, default=HERE / ".cache" / "models")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--list", action="store_true", help="print the sentences that would be used")
    a = ap.parse_args()
    if a.report:
        report()
    elif a.list:
        for s in load_sentences(a.lang, a.n):
            print(s)
    else:
        run(a.engine, a.lang, a.n, a.threads, a.models)


if __name__ == "__main__":
    main()
