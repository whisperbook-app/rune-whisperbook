#!/usr/bin/env python3
"""Lay a scene ambience and spot effects under a rendered arm, from a cue file.

    ../voice-engines/.venv/bin/python ambience.py --arm kyutai --cues ambience/door.cues.json \
        --bed out/ambience/beds/door-seed3.wav

Writes two arms, so the comparison isolates the sound layer:
  out/arms/<arm>+gaps/<passage>.wav   the voice alone, with the cues' extra gaps
  out/arms/<arm>+amb/<passage>.wav    the same voice track with bed and effects
Both are stereo 44.1 kHz. Rules:
- the bed sits level_db under the speech's loudness, ducks by duck_db while a take
  plays (150 ms before, 500 ms after), follows bed_automation per paragraph, and
  fades in and out; it loops with a 2 s crossfade if the track is longer;
- an effect is placed only in a pause between takes, widened to gap_ms when needed,
  never over a word; its speech-relative level is level_db.
Sound files are read from .cache/sfx/ (CC0 / public domain, see README).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

import render

HERE = Path(__file__).resolve().parent
RATE = render.RATE
SFX = HERE / ".cache" / "sfx"


def decode(path: Path, filters: str | None = None) -> np.ndarray:
    """Any audio file as float32 stereo at 44.1 kHz, through ffmpeg."""
    cmd = ["ffmpeg", "-v", "error", "-i", str(path)]
    if filters:
        cmd += ["-af", filters]
    cmd += ["-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def active_rms_db(x: np.ndarray) -> float:
    mono = x.mean(axis=1) if x.ndim == 2 else x
    win = RATE // 50
    n = len(mono) // win
    if n == 0:
        return -120.0
    db = 20 * np.log10(np.sqrt(np.mean(mono[: n * win].reshape(n, win) ** 2, axis=1)) + 1e-9)
    loud = db[db > db.max() - 30]
    return float(10 * np.log10(np.mean(10 ** (loud / 10))))


def lufs(x: np.ndarray) -> float:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(RATE), "-ac", str(x.shape[1] if x.ndim == 2 else 1),
         "-i", "-", "-af", "ebur128", "-f", "null", "-"],
        input=x.astype(np.float32).tobytes(), capture_output=True, check=True,
    )
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", proc.stderr.decode())[-1])


def ramp_envelope(n: int, spans: list[tuple[int, int, float]], fade: int) -> np.ndarray:
    """Gain in dB per sample: 0 outside spans, the span's dB inside, linear fades of `fade` samples."""
    env = np.zeros(n, dtype=np.float32)
    for start, end, db in spans:
        start, end = max(0, start), min(n, end)
        if end <= start:
            continue
        shape = np.full(end - start, db, dtype=np.float32)
        f = min(fade, (end - start) // 2)
        if f > 0:
            shape[:f] *= np.linspace(0, 1, f, dtype=np.float32)
            shape[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
        env[start:end] = np.minimum(env[start:end], shape)
    return env


def loop_to(bed: np.ndarray, n: int, xfade: int = 2 * RATE) -> np.ndarray:
    out = bed.copy()
    while len(out) < n:
        ramp = np.linspace(0, 1, xfade, dtype=np.float32)[:, None]
        joined = out[-xfade:] * (1 - ramp) + bed[:xfade] * ramp
        out = np.concatenate([out[:-xfade], joined, bed[xfade:]])
    return out[:n]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True)
    ap.add_argument("--cues", type=Path, required=True)
    ap.add_argument("--bed", type=Path, required=True)
    ap.add_argument("--layer", action="append", default=[], metavar="ID=FILE",
                    help="audio for a cue-file layer, e.g. breathing=out/ambience/beds/door-breathing-seed2.wav")
    ap.add_argument("--tag", default="", help="suffix for the output arms, e.g. 2 gives <arm>+amb2")
    args = ap.parse_args()
    layer_files = dict(item.split("=", 1) for item in args.layer)

    cues = json.loads(args.cues.read_text())
    pid = cues["passage"]
    takes = render.arm_takes(args.arm, pid)
    last_of = {}
    first_of = {}
    for i, (t, _) in enumerate(takes):
        first_of.setdefault(t["paragraph"], i)
        last_of[t["paragraph"]] = i

    # Which gap (after take i) each event uses.
    by_gap: dict[int, dict] = {}
    for ev in cues["events"]:
        if "before_paragraph" in ev:
            i = first_of[ev["before_paragraph"]] - 1
        else:
            i = last_of[ev["after_paragraph"]]
        by_gap[i] = ev

    voice_parts, speech, paragraphs, placed = [], [], {}, []
    pos = 0
    for i, (t, x) in enumerate(takes):
        speech.append((pos, pos + len(x)))
        p = t["paragraph"]
        start, _ = paragraphs.get(p, (pos, pos))
        paragraphs[p] = (start, pos + len(x))
        voice_parts.append(x)
        pos += len(x)
        gap = RATE * t["pause_after_ms"] // 1000
        ev = by_gap.get(i)
        if ev:
            gap = max(gap, RATE * ev["gap_ms"] // 1000)
            placed.append((pos, ev))
        voice_parts.append(np.zeros(gap, dtype=np.float32))
        pos += gap
    voice = np.concatenate(voice_parts)
    n = len(voice)
    voice2 = np.stack([voice, voice], axis=1)
    speech_lufs = lufs(voice2)
    speech_rms = active_rms_db(voice2)

    # Bed: level, ducking, automation, fades.
    bed_cfg = cues["bed"]
    bed = loop_to(decode(args.bed), n)
    bed *= 10 ** ((speech_lufs + bed_cfg["level_db"] - lufs(bed)) / 20)
    duck = [(s - RATE * 150 // 1000, e + RATE * 500 // 1000, float(bed_cfg["duck_db"])) for s, e in speech]
    auto = []
    for a in cues.get("bed_automation", []):
        s = paragraphs[a["from_paragraph"]][0]
        e = paragraphs[a["to_paragraph"]][1]
        auto.append((s, e, float(a["gain_db"])))
    env_db = ramp_envelope(n, duck, RATE * 150 // 1000) + ramp_envelope(n, auto, RATE)
    gain = 10 ** (env_db / 20)
    fade_in, fade_out = int(1.5 * RATE), 2 * RATE
    gain[:fade_in] *= np.linspace(0, 1, fade_in)
    gain[-fade_out:] *= np.linspace(1, 0, fade_out)
    mix = voice2 + bed * gain[:, None]

    # Layers: a sound held under a span of paragraphs, ducked under speech, faded at both ends.
    report = []
    for layer in cues.get("layers", []):
        if "from_paragraph" not in layer:
            continue  # a generated sound used by an event, not held under paragraphs
        src = layer_files.get(layer["id"])
        if not src:
            raise SystemExit(f"layer {layer['id']} needs --layer {layer['id']}=FILE")
        s = paragraphs[layer["from_paragraph"]][0]
        e = paragraphs[layer["to_paragraph"]][1]
        audio = loop_to(decode(Path(src)), e - s)
        audio *= 10 ** ((speech_lufs + layer["level_db"] - lufs(audio)) / 20)
        span_duck = [(a - s, b - s, float(layer["duck_db"])) for a, b, _ in duck if b > s and a < e]
        g = 10 ** (ramp_envelope(e - s, span_duck, RATE * 150 // 1000) / 20)
        f = min(RATE * layer["fade_ms"] // 1000, (e - s) // 2)
        g[:f] *= np.linspace(0, 1, f)
        g[-f:] *= np.linspace(1, 0, f)
        mix[s:e] += audio * g[:, None]
        report.append({"layer": layer["id"], "file": src, "from_s": round(s / RATE, 2), "to_s": round(e / RATE, 2), "why": layer["why"]})

    # Spot effects, each in its gap.
    for gap_start, ev in placed:
        for s in ev["sounds"]:
            flt = []
            if ev.get("lowpass_hz"):
                flt.append(f"lowpass=f={ev['lowpass_hz']}")
            if "layer" in s:
                if s["layer"] not in layer_files:
                    raise SystemExit(f"event sound {s['layer']} needs --layer {s['layer']}=FILE")
                src_path = Path(layer_files[s["layer"]])
            else:
                src_path = SFX / s["file"]
            fx = decode(src_path, ",".join(flt) or None)
            if s.get("max_ms"):
                fx = fx[: RATE * s["max_ms"] // 1000]
            if s.get("fade_ms"):
                f = min(len(fx), RATE * s["fade_ms"] // 1000)
                fx[-f:] *= np.linspace(1, 0, f, dtype=np.float32)[:, None]
            fx *= 10 ** ((speech_rms + ev["level_db"] - active_rms_db(fx)) / 20)
            at = gap_start + RATE * s["at_ms"] // 1000
            end = min(n, at + len(fx))
            mix[at:end] += fx[: end - at]
            report.append({"file": str(src_path), "at_s": round(at / RATE, 2), "seconds": round(len(fx) / RATE, 2), "why": ev["why"]})

    peak = float(np.max(np.abs(mix)))
    if peak > 0.89:
        mix *= 0.89 / peak
        voice2 *= 0.89 / peak
    for suffix, audio in (("+gaps", voice2), ("+amb", mix)):
        arm = f"{args.arm}{suffix}{args.tag}"
        d = render.OUT / "arms" / arm
        d.mkdir(parents=True, exist_ok=True)
        sf.write(str(d / f"{pid}.wav"), audio, RATE, subtype="FLOAT")
        base = json.loads((render.OUT / "arms" / args.arm / "arm.json").read_text())
        base.update({"arm": arm, "passages": {pid: {"seconds": round(n / RATE, 2)}},
                     "ambience": None if suffix == "+gaps" else {"cues": str(args.cues), "bed": str(args.bed), "layers": layer_files, "events": report}})
        (d / "arm.json").write_text(json.dumps(base, indent=2))
    print(json.dumps({"arm": args.arm, "seconds": round(n / RATE, 2), "speech_lufs": speech_lufs,
                      "bed_lufs_after_gain": round(lufs(bed * gain[:, None]), 1), "events": report}, indent=2))


if __name__ == "__main__":
    main()
