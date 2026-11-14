#!/usr/bin/env python3
"""Turn results/mac.json and results/phone-raw.txt into results/summary.md.

A take is flagged when its length is implausible for read speech. "Too long":
more audio than the text would take at 7 characters per second, plus one second
of allowance so that very short lines with padding are not flagged; the engine
kept producing audio past the text. "Too short": more than 28 characters of text
per second of audio; text was dropped.
"""
from __future__ import annotations

import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOW, HIGH, ALLOWANCE_S = 7.0, 28.0, 1.0


def flag(chars: float, audio_s: float) -> str | None:
    if not audio_s:
        return "empty"
    if audio_s > chars / LOW + ALLOWANCE_S:
        return "too long"
    if chars / audio_s > HIGH:
        return "too short"
    return None


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def mac_rows():
    p = HERE / "results" / "mac.json"
    if not p.exists():
        return []
    out = []
    for r in json.loads(p.read_text()):
        if "error" in r:
            out.append({"engine": r["engine"], "lang": r["lang"], "threads": r["threads"], "error": True})
            continue
        rows = r["rows"]
        flags = [f for f in (flag(x["chars"], x["audio_s"]) for x in rows) if f]
        first = [x["first_audio_s"] for x in rows if x["first_audio_s"] is not None]
        lat = [x["wall_s"] for x in rows]
        out.append(
            {
                "engine": r["engine"], "lang": r["lang"], "threads": r["threads"],
                "rtf": r["rtf"], "lat_p50": st.median(lat), "lat_p90": pct(lat, 0.9),
                "first_p50": st.median(first) if first else None,
                "load_s": r["load_s"], "mem_mb": r["peak_rss_mb"], "audio_s": r["total_audio_s"],
                "flagged": len(flags), "n": len(rows),
                "too_long": flags.count("too long"), "too_short": flags.count("too short"),
                "oov": r.get("oov_words_skipped"),
            }
        )
    return out


def phone_rows(name="phone-raw.txt"):
    p = HERE / "results" / name
    if not p.exists():
        return [], []
    groups = defaultdict(list)
    meta = {}
    for line in p.read_text().splitlines():
        kv = dict(re.findall(r"(\w+)=(\S*)", line))
        if line.startswith("ROW"):
            key = (kv["engine"], kv["lang"], int(kv["threads"]))
            try:
                groups[key].append(
                    {"rep": int(kv["rep"]), "i": int(kv["i"]), "chars": int(kv["chars"]), "rc": int(kv["rc"]),
                     "gen": float(kv["gen_s"]) if kv.get("gen_s") else None,
                     "audio": float(kv["audio_s"]) if kv.get("audio_s") else None,
                     "proc": int(kv["proc_cs"]) / 100, "mem": int(kv["hwm_kb"]) / 1024}
                )
            except (KeyError, ValueError):
                groups[key].append({"rep": 0, "i": 0, "chars": 0, "rc": 1, "gen": None, "audio": None, "proc": 0, "mem": 0})
        elif line.startswith(("BEGIN", "END")):
            key = (kv["engine"], kv["lang"], int(kv["threads"]))
            meta.setdefault(key, {})[line.split()[0]] = kv
    out, sustained = [], []
    for (engine, lang, threads), rows in groups.items():
        ok = [x for x in rows if x["rc"] == 0 and x["gen"] and x["audio"]]
        reps = max(x["rep"] for x in rows) + 1
        m = meta.get((engine, lang, threads), {})
        temp0 = int(m.get("BEGIN", {}).get("battery_temp", 0) or 0) / 10
        temp1 = int(m.get("END", {}).get("battery_temp", 0) or 0) / 10
        if reps > 1:
            for rep in range(reps):
                rr = [x for x in ok if x["rep"] == rep]
                if rr:
                    sustained.append({"engine": engine, "lang": lang, "threads": threads, "pass": rep + 1,
                                      "rtf": sum(x["gen"] for x in rr) / sum(x["audio"] for x in rr)})
            sustained.append({"engine": engine, "temp0": temp0, "temp1": temp1,
                              "status0": m.get("BEGIN", {}).get("thermal_status"),
                              "status1": m.get("END", {}).get("thermal_status")})
            continue
        if not ok:
            out.append({"engine": engine, "lang": lang, "threads": threads, "error": True})
            continue
        flags = [f for f in (flag(x["chars"], x["audio"]) for x in ok) if f]
        gen = [x["gen"] for x in ok]
        out.append(
            {
                "engine": engine, "lang": lang, "threads": threads,
                "rtf": sum(gen) / sum(x["audio"] for x in ok),
                "lat_p50": st.median(gen), "lat_p90": pct(gen, 0.9),
                "proc_p50": st.median(x["proc"] for x in ok),
                "mem_mb": max(x["mem"] for x in ok), "audio_s": sum(x["audio"] for x in ok),
                "flagged": len(flags), "n": len(rows), "failed": len(rows) - len(ok),
                "too_long": flags.count("too long"), "too_short": flags.count("too short"),
                "temp0": temp0, "temp1": temp1,
            }
        )
    return out, sustained


def f(x, d=2):
    return "–" if x is None else f"{x:.{d}f}"


def main():
    lines = ["# Voice-engine benchmark: measurements", "",
             "Generated by `summarize.py`. Speed is generation time divided by audio time: below 1.0 is faster than real time.",
             f"A take is flagged as too long when its audio exceeds the text length at {LOW:g} characters per second plus {ALLOWANCE_S:g} s, "
             f"and as too short when it has more than {HIGH:g} characters of text per second of audio.", ""]
    mac = mac_rows()
    if mac:
        lines += ["## Mac (Apple M5)", "",
                  "| Engine | Lang | Threads | Speed | Latency p50 (s) | Latency p90 (s) | First audio p50 (s) | Load (s) | Peak memory (MB) | Audio (s) | Flagged takes | Words skipped |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for r in mac:
            if r.get("error"):
                lines.append(f"| {r['engine']} | {r['lang']} | {r['threads']} | failed | | | | | | | | |")
                continue
            fl = f"{r['flagged']}/{r['n']}" + (f" ({r['too_long']} long, {r['too_short']} short)" if r["flagged"] else "")
            lines.append(f"| {r['engine']} | {r['lang']} | {r['threads']} | {f(r['rtf'])} | {f(r['lat_p50'])} | {f(r['lat_p90'])} | "
                         f"{f(r['first_p50'])} | {f(r['load_s'])} | {r['mem_mb']:.0f} | {r['audio_s']:.0f} | {fl} | "
                         f"{'' if r['oov'] is None else r['oov']} |")
        lines.append("")
    runs = (("phone-raw.txt", "Phone (Nothing A024, Snapdragon 8s Gen 4), first run"),
            ("phone-verify-raw.txt", "Phone, verification run with the NDK r30 runtime library"))
    for name, title in runs:
        phone, sustained = phone_rows(name)
        if phone:
            lines += [f"## {title}", "",
                      "| Engine | Lang | Threads | Speed | Generation p50 (s) | Generation p90 (s) | Whole process p50 (s) | Peak memory (MB) | Audio (s) | Flagged takes | Failed | Battery °C start → end |",
                      "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
            for r in sorted(phone, key=lambda r: (r["engine"], r["lang"], r["threads"])):
                if r.get("error"):
                    lines.append(f"| {r['engine']} | {r['lang']} | {r['threads']} | failed | | | | | | | | |")
                    continue
                fl = f"{r['flagged']}/{r['n']}" + (f" ({r['too_long']} long, {r['too_short']} short)" if r["flagged"] else "")
                lines.append(f"| {r['engine']} | {r['lang']} | {r['threads']} | {f(r['rtf'])} | {f(r['lat_p50'])} | {f(r['lat_p90'])} | "
                             f"{f(r['proc_p50'])} | {r['mem_mb']:.0f} | {r['audio_s']:.0f} | {fl} | {r['failed']} | {r['temp0']:.1f} → {r['temp1']:.1f} |")
            lines.append("")
        if sustained:
            lines += [f"## {title}: sustained pass", "", "| Engine | Pass | Speed |", "| --- | --- | --- |"]
            for s in sustained:
                if "pass" in s:
                    lines.append(f"| {s['engine']} ({s['lang']}, {s['threads']} threads) | {s['pass']} | {f(s['rtf'])} |")
                else:
                    lines.append("")
                    lines.append(f"Battery temperature {s['temp0']:.1f} °C → {s['temp1']:.1f} °C; thermal status {s['status0']} → {s['status1']}.")
            lines.append("")
    out = HERE / "results" / "summary.md"
    out.write_text("\n".join(lines) + "\n")
    print(out.read_text())


if __name__ == "__main__":
    main()
