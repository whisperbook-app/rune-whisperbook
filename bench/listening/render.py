#!/usr/bin/env python3
"""Render one arm of the listening test: plan the takes, synthesise them, mix each passage.

    PY=../voice-engines/.venv/bin/python
    $PY render.py --arm today              # what the app plays now
    $PY render.py --arm smoothed           # same engine, pipeline fixes only
    $PY render.py --arm NAME --plan smoothed --engine "OTHER_PY synth_NAME.py [args]"

An arm is a plan (plan.py) + an engine adapter (synth_*.py contract) + a mix:

today     Voice 1.4.0's fit_silence (whisperbook-voice src/supertonic.rs): each take cut
          to 40 ms before its first sound and, after its last, 400 ms when its text ends
          a sentence, else 40 ms ("sound" = above 1 % of the take's peak); then the
          Conductor's 250 ms. Silences inside a take are left as the engine made them.
smoothed  each take trimmed to 40 ms both sides, silences inside it longer than 600 ms
          shortened to 420 ms, its speech level matched to the others, then the pause the
          smoothed plan gives by text structure. Server engines use this mix too, so that
          "smoothed" against a server arm isolates the engine.

Writes out/arms/<arm>/<passage>.wav (44.1 kHz mono float) and out/arms/<arm>/arm.json.
Takes are cached in out/takes/<arm>/ and only re-synthesised when the plan's text changes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

import plan as planner

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
RATE = 44100
BUILTIN = {
    "today": ("today", f"{shlex.quote(sys.executable)} synth_supertonic.py"),
    "smoothed": ("smoothed", f"{shlex.quote(sys.executable)} synth_supertonic.py"),
}


def load(path: Path) -> np.ndarray:
    x, sr = sf.read(str(path), dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    if sr != RATE:
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
            check=True,
            capture_output=True,
        ).stdout
        x = np.frombuffer(raw, dtype=np.float32).copy()
    return x


def frames_db(x: np.ndarray, win: int) -> np.ndarray:
    n = len(x) // win
    if n == 0:
        return np.array([-120.0])
    f = x[: n * win].reshape(n, win)
    return 20 * np.log10(np.sqrt(np.mean(f**2, axis=1)) + 1e-9)


TERMINATORS = (".", "!", "?", "…")
CLOSERS = "\"'»”’)]}"


def ends_sentence(text: str) -> bool:
    return text.rstrip().rstrip(CLOSERS + " ").endswith(TERMINATORS)


def sound_bounds(x: np.ndarray, threshold: float = 0.01) -> tuple[int, int] | None:
    """First and last samples louder than 1 % of the take's peak (Voice's rule)."""
    peak = np.max(np.abs(x)) if len(x) else 0.0
    loud = np.where(np.abs(x) > threshold * peak)[0]
    if peak == 0 or len(loud) == 0:
        return None
    return int(loud[0]), int(loud[-1])


def fit_silence(x: np.ndarray, tail_ms: int, lead_ms: int = 40) -> np.ndarray:
    """Voice 1.4.0 fit_silence: lead_ms before the first sound, tail_ms after the last."""
    b = sound_bounds(x)
    if b is None:
        return x
    first, last = b
    start = max(0, first - RATE * lead_ms // 1000)
    end = last + 1 + RATE * tail_ms // 1000
    y = x[start : min(end, len(x))]
    return np.concatenate([y, np.zeros(end - start - len(y), dtype=np.float32)])


def shorten_inner_silences(x: np.ndarray, longer_than_ms: int = 600, to_ms: int = 420) -> np.ndarray:
    """Cut the middle out of any silence inside the take longer than longer_than_ms.

    Silence = 10 ms frames whose peak is under 1 % of the take's peak, Voice's threshold.
    Supertonic joins the sentences of a long take with about a second of silence.
    """
    win = RATE // 100
    peak = np.max(np.abs(x)) if len(x) else 0.0
    n = len(x) // win
    if n == 0 or peak == 0:
        return x
    quiet = np.max(np.abs(x[: n * win].reshape(n, win)), axis=1) < 0.01 * peak
    keep = np.ones(len(x), dtype=bool)
    i = 0
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            if 0 < i and j < n and (j - i) * 10 > longer_than_ms:
                cut = (j - i) * win - RATE * to_ms // 1000
                mid = i * win + ((j - i) * win - cut) // 2
                keep[mid : mid + cut] = False
            i = j
        else:
            i += 1
    return x[keep]


def level(x: np.ndarray, target_db: float = -20.0) -> np.ndarray:
    """Match the RMS of the take's speech frames (those within 30 dB of its loudest)."""
    win = RATE // 50  # 20 ms
    db = frames_db(x, win)
    speech = db[db > db.max() - 30]
    rms_db = 10 * np.log10(np.mean(10 ** (speech / 10)))
    y = x * 10 ** ((target_db - rms_db) / 20)
    peak = np.max(np.abs(y)) if len(y) else 0.0
    if peak > 0.89:  # about -1 dBFS
        y *= 0.89 / peak
    return y


def take_id(passage: str, i: int) -> str:
    return f"{passage}-{i:03d}"


# A styled take keeps its loudness relative to the others after level matching:
# matching alone would play a whisper as loud as a shout.
STYLE_GAIN_DB = {"whisper": -9.0, "calm": -3.0, "confused": -2.0, "fast": 1.0, "projected": 3.0}


def process_take(x: np.ndarray, text: str, smooth: bool, style: str | None = None) -> np.ndarray:
    """One synthesised take as the arm's mix plays it, before its pause."""
    if smooth:
        y = level(shorten_inner_silences(fit_silence(x, tail_ms=40)))
        if style in STYLE_GAIN_DB:
            y = y * 10 ** (STYLE_GAIN_DB[style] / 20)
            peak = np.max(np.abs(y)) if len(y) else 0.0
            if peak > 0.89:
                y *= 0.89 / peak
        return y
    return fit_silence(x, tail_ms=400 if ends_sentence(text) else 40)


def arm_takes(arm: str, passage: str) -> list[tuple[dict, np.ndarray]]:
    """(planned take, processed audio) for a rendered arm's passage."""
    info = json.loads((OUT / "arms" / arm / "arm.json").read_text())
    ts = planner.plan(info["plan"])["passages"][passage]
    take_dir = OUT / "takes" / arm
    smooth = info["mix"] == "smoothed"
    return [(t, process_take(load(take_dir / f"{take_id(passage, i)}.wav"), t["text"], smooth, t.get("style"))) for i, t in enumerate(ts)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True)
    ap.add_argument("--plan", choices=["today", "smoothed", "delivery"])
    ap.add_argument("--passages", help="comma-separated passage ids to render (default: all)")
    ap.add_argument("--reuse", help="copy identical unstyled takes from this earlier arm instead of re-synthesising")
    ap.add_argument("--engine", help="adapter command; the builtin arms default to Supertonic")
    ap.add_argument("--force", action="store_true", help="re-synthesise every take")
    args = ap.parse_args()

    plan_name, engine = BUILTIN.get(args.arm, (None, None))
    plan_name = args.plan or plan_name
    engine = args.engine or engine
    if not plan_name or not engine:
        raise SystemExit("a new arm needs --plan and --engine")

    p = planner.plan(plan_name)
    if args.passages:
        p["passages"] = {k: v for k, v in p["passages"].items() if k in args.passages.split(",")}
    takes = [
        {"id": take_id(pid, i), "text": t["text"], **({"style": t["style"]} if t.get("style") else {})}
        for pid, ts in p["passages"].items()
        for i, t in enumerate(ts)
    ]
    spec = {"language": p["language"], "takes": takes}
    digest = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:16]

    take_dir = OUT / "takes" / args.arm
    stamp = take_dir / "plan.sha"
    if args.force or not stamp.exists() or stamp.read_text() != digest:
        take_dir.mkdir(parents=True, exist_ok=True)
        for old in take_dir.glob("*.wav"):
            old.unlink()
        todo = takes
        if args.reuse:
            # Copy takes an earlier arm already made from the same text with no style.
            src = OUT / "takes" / args.reuse
            made = {t["id"]: t for t in json.loads((src / "takes.json").read_text())["takes"]}
            todo = []
            for t in takes:
                old = made.get(t["id"])
                if not t.get("style") and old and old["text"] == t["text"] and not old.get("style"):
                    shutil.copyfile(src / f"{t['id']}.wav", take_dir / f"{t['id']}.wav")
                else:
                    todo.append(t)
            print(f"reused {len(takes) - len(todo)} takes from {args.reuse}; synthesising {len(todo)}", flush=True)
        (take_dir / "takes.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False))
        spec_file = take_dir / "todo.json"
        spec_file.write_text(json.dumps({"language": p["language"], "takes": todo}, indent=1, ensure_ascii=False))
        cmd = shlex.split(engine) + ["--takes", str(spec_file), "--out", str(take_dir)]
        print("synthesising:", " ".join(cmd), flush=True)
        subprocess.run(cmd, check=True, cwd=HERE)
        stamp.write_text(digest)

    smooth = plan_name in ("smoothed", "delivery")
    arm_dir = OUT / "arms" / args.arm
    arm_dir.mkdir(parents=True, exist_ok=True)
    report = {"arm": args.arm, "plan": plan_name, "mix": "smoothed" if smooth else "today", "passages": {}}
    for pid, ts in p["passages"].items():
        parts = []
        for i, t in enumerate(ts):
            parts.append(process_take(load(take_dir / f"{take_id(pid, i)}.wav"), t["text"], smooth, t.get("style")))
            parts.append(np.zeros(RATE * t["pause_after_ms"] // 1000, dtype=np.float32))
        y = np.concatenate(parts)
        sf.write(str(arm_dir / f"{pid}.wav"), y, RATE, subtype="FLOAT")
        report["passages"][pid] = {"takes": len(ts), "seconds": round(len(y) / RATE, 2)}
    engine_info = take_dir / "engine.json"
    if engine_info.exists():
        report["engine"] = json.loads(engine_info.read_text())
    (arm_dir / "arm.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
