"""Name-blind: how often a dialogue span has a description speech tag next to it in its own
paragraph ("said the nurse", "the old woman cried"), and how often that tag's description is one
of the PDNC speaker's own descriptions. No alias list is used to find the tag; aliases only judge it.
"""
import json, re, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from measure_descriptions import ROOT, characters  # noqa: E402

VERBS = (r"said|asked|replied|answered|cried|returned|added|continued|exclaimed|repeated|whispered|"
         r"shouted|called|observed|remarked|inquired|rejoined|retorted|muttered|murmured|began|went on|"
         r"pursued|interposed|demanded|resumed|sobbed|screamed|growled|laughed|says|asks")
DESC = r"(?:the|a|an)\s+((?:[a-z][\w-]*\s+){0,4}[a-z][\w-]*)"
AFTER = re.compile(rf"^\W{{0,3}}\s*(?:{VERBS})\s+{DESC}\b")          # ", said the nurse"
AFTER2 = re.compile(rf"^\W{{0,3}}\s*{DESC}\s+(?:{VERBS})\b")         # ", the nurse said"
BEFORE = re.compile(rf"\b{DESC}\s+(?:{VERBS})\W{{0,3}}\s*$")         # "The nurse said: "
STOP = {"man", "woman", "voice", "other", "one", "girl", "boy", "lady", "gentleman"}


CUT = {"in", "with", "to", "at", "who", "and", "as", "from", "of", "for", "on", "but", "when", "while",
       "after", "before", "then", "again", "once", "now", "presently", "very", "quite", "rather"}


def trim(words, verb_follows):
    w = words.split()
    if verb_follows:      # the verb ended the match: every word belongs to the description
        return " ".join(w)
    out = []
    for x in w:
        if x in CUT or x.endswith("ly") and x not in ("lily", "bully", "holly"):
            break
        out.append(x)
    return " ".join(out) or w[0]


def tag_of(text, r):
    ls = text.rfind("\n", 0, r["start"]) + 1
    le = text.find("\n", r["end"]); le = len(text) if le < 0 else le
    after = text[r["end"]:min(le, r["end"] + 60)]
    before = text[max(ls, r["start"] - 60):r["start"]]
    for pat, s in ((AFTER, after), (AFTER2, after), (BEFORE, before)):
        m = pat.search(s) if pat is BEFORE else pat.match(s)
        if m:
            return trim(m.group(1).lower(), pat is AFTER2 or pat is BEFORE)
    return None


def main():
    c = Counter(); heads = Counter(); wrong = Counter()
    for f in sorted((ROOT / "work/examples").glob("pdnc-*.jsonl")):
        chars = characters(f.stem[len("pdnc-"):])
        for line in f.open(encoding="utf-8"):
            ex = json.loads(line)
            for r in ex["spans"]:
                if r.get("gold") is None or r.get("speaker") is None:
                    continue
                info = chars.get(r["speaker"], {"heads": [], "named": True})
                kind = "on_roster" if r["gold"] else ("off_unnamed" if not info["named"] else "off_named")
                c[kind] += 1
                t = tag_of(ex["text"], r)
                if not t:
                    continue
                c[kind + ":tagged"] += 1
                ok = any(t == h or t.endswith(" " + h) or h.endswith(" " + t) or h == t for h in info["heads"])
                c[kind + (":tag_is_speaker" if ok else ":tag_not_speaker")] += 1
                (heads if ok else wrong)[t] += 1
    print(json.dumps(dict(sorted(c.items())), indent=1))
    print("right tags:", heads.most_common(20))
    print("tags not matching the PDNC speaker's aliases:", wrong.most_common(30))


if __name__ == "__main__":
    main()
