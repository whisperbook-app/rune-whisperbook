"""How many PDNC spans whose speaker is off the ranker's roster have a description of that speaker
("the nurse", "a stranger") in the scene window the ranker sees.

Reads whisperbook-speaker-model's work/examples/pdnc-*.jsonl (the v3 training examples) and
data/pdnc/data/<Book>/character_info.csv. Prints counts only; with --samples N, N random
matched spans per bucket for spot-checking (text excerpts, local terminal only).
"""
import argparse, ast, csv, json, os, random, re, sys
from collections import Counter, defaultdict
from pathlib import Path

# WB_WORKSPACE: the folder holding the sibling checkouts (default: this repository's parent, as in workspace.json).
WORKSPACE = Path(os.environ.get("WB_WORKSPACE", Path(__file__).resolve().parents[3]))
ROOT = WORKSPACE / "whisperbook-speaker-model"
ART = re.compile(r"(?i)^(the|a|an)\s+(.+)$")


def characters(book):
    out = {}
    with (ROOT / "data/pdnc/data" / book / "character_info.csv").open(encoding="utf-8") as f:
        for c in csv.DictReader(f):
            al = {c["Main Name"], *ast.literal_eval(c["Aliases"])}
            heads = sorted({ART.match(a).group(2).lower() for a in al if ART.match(a)})
            named = [a for a in al if not ART.match(a)]
            out[c["Main Name"]] = {"heads": heads, "named": bool(named)}
    return out


def pattern(heads):
    if not heads:
        return None
    alts = "|".join(re.escape(h).replace(r"\ ", r"\s+") for h in sorted(heads, key=len, reverse=True))
    return re.compile(rf"(?i)\b(?:the|a|an|this|that)\s+(?:{alts})\b")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=0)
    a = ap.parse_args()
    tot = Counter()
    per_book = defaultdict(Counter)
    heads_hit = Counter()
    samples = defaultdict(list)
    for f in sorted((ROOT / "work/examples").glob("pdnc-*.jsonl")):
        book = f.stem[len("pdnc-"):]
        chars = characters(book)
        pats = {k: pattern(v["heads"]) for k, v in chars.items()}
        for line in f.open(encoding="utf-8"):
            ex = json.loads(line)
            text = ex["text"]
            dia = [(r["start"], r["end"]) for r in ex["spans"]]
            def in_dialogue(p):
                return any(s <= p < e for s, e in dia)
            for r in ex["spans"]:
                if r.get("gold") is None or r.get("speaker") is None:
                    continue
                on = bool(r["gold"])
                who = r["speaker"]
                info = chars.get(who, {"heads": [], "named": True})
                kind = "on_roster" if on else ("off_unnamed" if not info["named"] else "off_named")
                tot[kind] += 1
                per_book[book][kind] += 1
                p = pats.get(who)
                if not p:
                    continue
                hits = [m for m in p.finditer(text)]
                narr = [m for m in hits if not in_dialogue(m.start())]
                before = [m for m in narr if m.start() < r["end"]]
                if hits:
                    tot[kind + ":desc_in_window"] += 1
                if narr:
                    tot[kind + ":desc_in_narration"] += 1
                    per_book[book][kind + ":desc_in_narration"] += 1
                    for m in narr:
                        heads_hit[m.group(0).lower()] += 1
                if before:
                    tot[kind + ":desc_in_narration_before_span"] += 1
                if narr and not on and a.samples:
                    m = narr[-1] if not before else before[-1]
                    s0 = max(0, min(m.start(), r["start"]) - 80)
                    e0 = min(len(text), max(m.end(), r["end"]) + 40)
                    samples[kind].append((book, who, text[s0:e0].replace("\n", " / ")))
    print(json.dumps(dict(sorted(tot.items())), indent=1))
    print("\nper book (off-roster spans, unnamed / named; with a description in narration):")
    for b, c in sorted(per_book.items()):
        off = c["off_unnamed"] + c["off_named"]
        if off:
            print(f"  {b:32s} unnamed {c['off_unnamed']:4d} ({c['off_unnamed:desc_in_narration']:4d})"
                  f"  named {c['off_named']:4d} ({c['off_named:desc_in_narration']:4d})"
                  f"  on-roster with desc {c['on_roster:desc_in_narration']:4d}/{c['on_roster']}")
    print("\nmost frequent matched descriptions:", heads_hit.most_common(25))
    rnd = random.Random(7)
    for k, v in samples.items():
        print(f"\n== samples {k} ({len(v)} matched)")
        for book, who, t in rnd.sample(v, min(a.samples, len(v))):
            print(f"- [{book}] {who}: {t}")


if __name__ == "__main__":
    sys.exit(main())
