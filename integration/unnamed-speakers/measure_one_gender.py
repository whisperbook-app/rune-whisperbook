"""The "only one person of that gender in the scene" rule, measured on PDNC.

A line counts when the narration next to it in its own paragraph tags it with "she said" / "he said"
(the pronoun first or second, any speech verb, within 12 characters of the quote, as Cast 1.8.0's tags).
The rule answers the one person of that gender present in the scene before the line ends, and
abstains when there are none or several.

Two ways of saying who is present:
- oracle: every PDNC character one of whose names or descriptions occurs in the window before the line
  (gender from PDNC). Upper bound for detection; judged exactly.
- cast: what Cast could see: the roster names mentioned in the window before the line (gender of the
  PDNC person the name names: a stand-in for cast.candidate_gender), plus descriptions found without
  PDNC's lists in the narration ("a nurse", "the old lady"), gendered by their noun, or for a role noun
  ("nurse", "doctor", "stranger") by the first she/her or he/him/his within 80 characters after it.
  A description answer is judged right when it is one of the speaker's PDNC descriptions; those lists
  have gaps, so the wrong ones are printed for reading.
"""
import argparse, ast, csv, json, os, random, re
from collections import Counter, defaultdict
from pathlib import Path

# WB_WORKSPACE: the folder holding the sibling checkouts (default: this repository's parent, as in workspace.json).
WORKSPACE = Path(os.environ.get("WB_WORKSPACE", Path(__file__).resolve().parents[3]))
ROOT = WORKSPACE / "whisperbook-speaker-model"
ART = re.compile(r"(?i)^(the|a|an)\s+(.+)$")
VERBS = (r"said|asked|replied|answered|cried|returned|added|continued|exclaimed|repeated|whispered|"
         r"shouted|called|observed|remarked|inquired|enquired|rejoined|retorted|muttered|murmured|began|"
         r"went on|pursued|interposed|demanded|resumed|sobbed|screamed|growled|laughed|says|asks|"
         r"answered|explained|insisted|suggested|protested|groaned|sighed|snapped|told|admitted")
PRON_AFTER = re.compile(rf"^[^\w\n]{{0,12}}?\b(?:(she|he)\s+(?:\w+ly\s+)?(?:{VERBS})|(?:{VERBS})\s+(she|he))\b", re.I)
PRON_BEFORE = re.compile(rf"\b(she|he)\s+(?:\w+ly\s+)?(?:{VERBS})\b[^\w\n]{{0,12}}$", re.I)

FEMALE = {"woman", "lady", "girl", "maid", "housemaid", "parlour-maid", "parlor-maid", "mother", "wife",
          "widow", "matron", "landlady", "aunt", "sister", "daughter", "queen", "duchess", "countess",
          "governess", "mistress", "princess", "nun", "hostess", "waitress", "actress", "grandmother",
          "marchioness", "lass", "dame", "female", "niece", "bride"}
MALE = {"man", "gentleman", "boy", "lad", "fellow", "guy", "father", "husband", "king", "duke", "lord",
        "uncle", "brother", "son", "landlord", "prince", "monk", "priest", "waiter", "butler", "footman",
        "coachman", "policeman", "constable", "beadle", "marquis", "count", "baron", "grandfather",
        "gentlemen", "clergyman", "nephew", "chap", "youth", "male", "sir", "colonel", "general"}
ROLE = {"nurse", "doctor", "stranger", "servant", "clerk", "cook", "child", "officer", "visitor",
        "attendant", "orderly", "guard", "jailer", "porter", "driver", "keeper", "teacher", "physician",
        "surgeon", "professor", "secretary", "inspector", "detective", "stranger", "traveller", "traveler",
        "figure", "person", "creature", "voice", "croupier", "undertaker", "mariner", "robber", "thief",
        "other", "elder", "younger"}
ADJ = r"(?:(?:[a-z][\w-]*,?\s+){0,2})"
DESC = re.compile(rf"\b(?:the|a|an|this|that)\s+{ADJ}([a-z][\w-]*)\b", re.I)


def people(book):
    out = {}
    with (ROOT / "data/pdnc/data" / book / "character_info.csv").open(encoding="utf-8") as f:
        for c in csv.DictReader(f):
            al = {c["Main Name"], *ast.literal_eval(c["Aliases"])}
            names = sorted(a for a in al if not ART.match(a) and len(a) > 1)
            heads = sorted({ART.match(a).group(2).lower() for a in al if ART.match(a)})
            g = {"F": "f", "M": "m"}.get(c["Gender"].strip())
            pats = [re.escape(n).replace(r"\.", r"\.?").replace(r"\ ", r"\s+") for n in names]
            dp = [r"(?:the|a|an)\s+" + re.escape(h).replace(r"\ ", r"\s+") for h in heads]
            rx = re.compile("|".join([rf"(?<![A-Za-z])(?:{p})(?![a-z])" for p in pats] +
                                     [rf"(?i:\b{p}\b)" for p in dp])) if pats or dp else None
            out[c["Main Name"]] = {"g": g, "rx": rx, "heads": heads, "named": bool(names),
                                   "norm": {re.sub(r"\s+", " ", n.replace(".", " ")).lower().strip() for n in al}}
    return out


def norm(n):
    return re.sub(r"\s+", " ", n.replace(".", " ")).lower().strip()


def tag(text, r):
    ls = text.rfind("\n", 0, r["start"]) + 1
    le = text.find("\n", r["end"]); le = len(text) if le < 0 else le
    m = PRON_AFTER.search(text[r["end"]:le])
    if m:
        return (m.group(1) or m.group(2)).lower()
    m = PRON_BEFORE.search(text[ls:r["start"]])
    return m.group(1).lower() if m else None


def descriptions(text, until, dia):
    """Name-blind descriptions in the narration before `until`: (head phrase, gender)."""
    out = []
    for m in DESC.finditer(text, 0, until):
        if any(s <= m.start() < e for s, e in dia):
            continue
        noun = m.group(1).lower()
        if noun in FEMALE:
            g = "f"
        elif noun in MALE:
            g = "m"
        elif noun in ROLE:
            after = text[m.end():m.end() + 80]
            p = re.search(r"\b(she|her|hers|herself|he|him|his|himself)\b", after, re.I)
            if not p:
                continue
            g = "f" if p.group(1).lower().startswith(("she", "her")) else "m"
        else:
            continue
        phrase = re.sub(r"^(?:the|a|an|this|that)\s+", "", m.group(0), flags=re.I).lower()
        out.append((re.sub(r"[\s,]+", " ", phrase), noun, g))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=0)
    a = ap.parse_args()
    c = Counter(); per_book = defaultdict(Counter); wrong = defaultdict(list)
    for f in sorted((ROOT / "work/examples").glob("pdnc-*.jsonl")):
        book = f.stem[len("pdnc-"):]
        P = people(book)
        for line in f.open(encoding="utf-8"):
            ex = json.loads(line)
            text, roster = ex["text"], ex["roster"]
            dia = [(r["start"], r["end"]) for r in ex["spans"]]
            owner = {}
            for i, n in enumerate(roster):
                hits = [k for k, p in P.items() if norm(n) in p["norm"]]
                if len(hits) == 1:
                    owner[i] = hits[0]
            for r in ex["spans"]:
                who = r.get("speaker")
                if r.get("gold") is None or who is None or who not in P:
                    continue
                t = tag(text, r)
                if not t:
                    continue
                g = "f" if t == "she" else "m"
                off = not r["gold"]
                grp = "off" if off else "on"
                c[f"tagged_{grp}"] += 1
                per_book[book][f"tagged_{grp}"] += 1
                if P[who]["g"] != g:
                    c[f"tag_gender_not_speaker_{grp}"] += 1
                # oracle
                present = {k for k, p in P.items() if p["g"] == g and p["rx"] and p["rx"].search(text, 0, r["end"])}
                if len(present) == 1:
                    ans = next(iter(present))
                    k = "right" if ans == who else "wrong"
                    c[f"oracle_{k}_{grp}"] += 1
                    per_book[book][f"oracle_{k}_{grp}"] += 1
                else:
                    c[f"oracle_abstain_{grp}"] += 1
                # cast-like
                names = {owner.get(i) or f"?{roster[i]}" for i, s, e in ex["mentions"] if s < r["end"]}
                named_g = {n for n in names if not n.startswith("?") and P[n]["g"] == g}
                unknown_g = {n for n in names if n.startswith("?")}
                descs = {(ph, noun) for ph, noun, dg in descriptions(text, r["end"], dia) if dg == g}
                # one person per distinct noun ("the old lady" and "the lady" are counted as one)
                nouns = {noun for _, noun in descs}
                if unknown_g or len(named_g) + len(nouns) != 1:
                    c[f"cast_abstain_{grp}"] += 1
                    continue
                if named_g:
                    ans = next(iter(named_g))
                    ok = ans == who
                    label = ans
                else:
                    noun = next(iter(nouns))
                    phrases = sorted(ph for ph, n in descs if n == noun)
                    ok = any(h == noun or h.endswith(" " + noun) or h in phrases for h in P[who]["heads"])
                    label = "desc:" + phrases[-1]
                    c[f"cast_desc_answer_{grp}"] += 1
                k = "right" if ok else "wrong"
                c[f"cast_{k}_{grp}"] += 1
                per_book[book][f"cast_{k}_{grp}"] += 1
                if not ok:
                    s0 = max(0, r["start"] - 160)
                    wrong["desc" if label.startswith("desc:") else "name"].append(
                        (book, who, label, text[s0:r["end"] + 40].replace("\n", " / ")))
    print(json.dumps(dict(sorted(c.items())), indent=1))
    print("\nper book: tagged off-roster lines; cast rule right/wrong on them (oracle right/wrong)")
    for b, k in sorted(per_book.items()):
        if k["tagged_off"]:
            print(f"  {b:30s} {k['tagged_off']:4d}  cast {k['cast_right_off']:3d}/{k['cast_wrong_off']:3d}"
                  f"  oracle {k['oracle_right_off']:3d}/{k['oracle_wrong_off']:3d}"
                  f"   | on-roster cast {k['cast_right_on']:4d}/{k['cast_wrong_on']:3d} of {k['tagged_on']}")
    rnd = random.Random(11)
    for kind, v in wrong.items():
        print(f"\n== cast wrong, answer by {kind}: {len(v)}")
        for b, who, lab, t in rnd.sample(v, min(a.samples, len(v))):
            print(f"- [{b}] speaker {who} | answered {lab} | ...{t[-230:]}")


if __name__ == "__main__":
    main()
