"""Turn the phone rows and pulled waveforms into speed figures and WAVs for scoring (same trimming as kittenml).

    .venv-kitten/bin/python phone/kitten_mini_analyse.py .cache/phone-kitten
    .venv-kitten/bin/python phone/kitten_mini_analyse.py .cache/phone-kitten-int4 phone-raw.txt

Blocks come from the BEGIN lines. A line prefixed with the weight name ("int4 BEGIN threads=2", written by
kitten_mini_drive.sh) is block "int4-t2", read from out/int4-t2; an unprefixed one is "t2", from out/t2.
Each block gets wav-<block>/ with meta.json, ready for score_wavs.py. Durations are checked against
mac-reference-int8.json or mac-reference-int4.json when the block's label starts with that weight name
and the file exists, otherwise against mac-reference.json.
"""
import json, re, sys
from pathlib import Path
import numpy as np, soundfile as sf
P = Path(sys.argv[1]); raw = sys.argv[2] if len(sys.argv) > 2 else "phone-raw.txt"
def reference(block):
    m = re.match(r"(int\d)", block); f = P / f"mac-reference-{m[1]}.json" if m else None
    return json.loads((f if f and f.exists() else P / "mac-reference.json").read_text())
blocks, rows, block = {}, [], None
for line in (P / raw).read_text().splitlines():
    m = re.match(r"(?:(\w+) )?BEGIN threads=(\d+)", line)
    if m:
        block = f"{m[1]}-t{m[2]}" if m[1] else f"t{m[2]}"; blocks[block] = re.findall(r"(\w+)=([\d.]+)", line)
    elif re.match(r"(?:\w+ )?ROW ", line):
        r = {k: float(v) for k, v in re.findall(r"(\w+)=([\d.]+)", line)}; r["block"] = block; rows.append(r)
    elif re.match(r"(?:\w+ )?END ", line):
        blocks[block] += re.findall(r"(\w+)=([\d.]+)", line)
def trim(w, dur):  # kittenml KittenTTS2Tiny._chunk, first chunk of a sentence
    w = np.clip(w, -1, 1); spf = max(1, round(len(w) / max(int(dur.sum()), 1))); trail = max(0, int(dur[-1]) - 1) * spf
    if trail + spf < len(w): w = w[:len(w) - trail]
    w = np.ascontiguousarray(w); f = min(120, len(w) // 8)
    if f: w[:f] *= np.linspace(0, 1, f, dtype=np.float32); w[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
    return w
for b, info in blocks.items():
    d = P / "out" / b; wavdir = P / f"wav-{b}"; wavdir.mkdir(exist_ok=True); ref = reference(b)
    audio = {}; same = 0
    for c, r in enumerate(ref["chunks"]):
        w = np.fromfile(d / f"{r['i']:02d}-{c:02d}.f32", np.float32); dur = np.fromfile(d / f"{r['i']:02d}-{c:02d}.dur", np.int64)
        same += list(dur) == r["dur"]
        w = trim(w, dur); audio[r["i"]] = len(w) / 24000
        sf.write(wavdir / f"{r['i']:03d}.wav", w, 24000, subtype="PCM_16")
    total = sum(audio.values()); mine = [x for x in rows if x["block"] == b]
    gen = [sum(x["gen_s"] for x in mine if x["rep"] == rep) for rep in range(int(max(x["rep"] for x in mine)) + 1)]
    meta_rows = [{"i": i, "text": t, "wall_s": None, "audio_s": round(audio[i], 3)} for i, t in enumerate(ref["texts"], 1)]
    (wavdir / "meta.json").write_text(json.dumps({"engine": f"kitten2-mini-phone-{b}", "sample_rate": 24000,
                                                   "rtf": round(gen[-1] / total, 4), "rows": meta_rows}, ensure_ascii=False))
    print(f"{b} ({dict(info)}): durations identical to the Mac for {same}/{len(ref['chunks'])} chunks; audio {total:.1f} s")
    for rep, g in enumerate(gen):
        print(f"  rep {rep}: generation {g:.2f} s -> speed {g / total:.3f} ({total / g:.2f}x real time)")
