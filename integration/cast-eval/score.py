"""Score each set-up against the labelled spans (gold.json).

A decision is right when its label names the labelled person, wrong when it names someone
else, vague when the label names no one person ("Bennet", "Mr", "Mrs", "M", "Hurst"),
and silent when it is unknown, narrator, or the chapter was refused.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PEOPLE = {
    "en": {"Elizabeth": "Elizabeth", "Lizzy": "Elizabeth", "Eliza": "Elizabeth", "Miss Eliza": "Elizabeth",
           "Miss Elizabeth Bennet": "Elizabeth", "Charlotte": "Charlotte", "Miss Lucas": "Charlotte",
           "Charlotte Lucas": "Charlotte", "Darcy": "Darcy", "Bingley": "Bingley", "Miss Bingley": "MissBingley",
           "Jane": "Jane", "Miss Bennet": "Jane", "Lydia": "Lydia", "Kitty": "Kitty", "Catherine": "Kitty",
           "Sir William": "SirWilliam", "Sir William Lucas": "SirWilliam", "Lady Lucas": "LadyLucas",
           "Mary": "Mary", "Long": "MrsLong", "Morris": "Morris", "Jones": "Jones", "Colonel Forster": "Forster",
           "Captain Carter": "Carter"},
    "frd": {"Dantès": "Dantes", "Edmond": "Dantes", "Edmond Dantès": "Dantes", "Morrel": "Morrel",
            "Policar Morrel": "PolicarMorrel", "Danglars": "Danglars", "Fernand": "Fernand",
            "Caderousse": "Caderousse", "Mercédès": "Mercedes", "Mlle Mercédès": "Mercedes", "Leclère": "Leclere",
            "Bertrand": "Bertrand", "Empereur": "Napoleon", "Murat": "Murat", "Père Pamphile": "Pamphile",
            "Pillon": "Pillon", "Villefort": "Villefort", "Renée": "Renee", "Blacas": "Blacas"},
}
VAGUE = {"Bennet", "Mr", "Mrs", "M", "Hurst"}
# Titled names, for the run that keeps titles with names.
TITLED = {"Mr. Bennet": "MrBennet", "Mrs. Bennet": "MrsBennet", "Mr. Darcy": "Darcy", "Mr. Bingley": "Bingley",
          "Miss Bingley": "MissBingley", "Mrs. Long": "MrsLong", "Mr. Morris": "Morris", "Miss Lucas": "Charlotte",
          "Miss Bennet": "Jane", "Mrs. Hurst": "MrsHurst", "Mr. Hurst": "MrHurst", "Mr. Jones": "Jones",
          "Sir William": "SirWilliam", "Lady Lucas": "LadyLucas", "Colonel Forster": "Forster",
          "Captain Carter": "Carter", "Miss Eliza": "Elizabeth", "Miss Elizabeth": "Elizabeth"}


def verdict(book, gold_person, label):
    if label is None or label == "unknown":
        return "silent"
    if label in VAGUE:
        return "vague"
    person = PEOPLE[book].get(label) or TITLED.get(label)
    if person is None:
        return "wrong"  # a non-person candidate ("Indeed", "Netherfield") named as speaker
    return "right" if person == gold_person else "wrong"


def from_measure(path, book):
    """span_id -> label (or None), and seconds per dialogue line over the chapters that ran."""
    p = HERE / path
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    labels, seconds, lines, refused = {}, 0.0, 0, 0
    for c in d["chapters"]:
        if not c["ok"]:
            refused += len(c["dialogue"])
        else:
            seconds += c["seconds"]
            lines += c["dialogue_spans"]
        for r in c["dialogue"]:
            labels[r["span_id"]] = " / ".join(r["labels"]) if r["speaker_kind"] == "candidate" and r["labels"] else None
    return labels, (seconds / lines if lines else None), refused


def from_scene(path):
    p = HERE / path
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    labels, seconds, lines = {}, 0.0, 0
    for c in d["chapters"]:
        labels.update(c["answers"])
        seconds += c["seconds"]
        lines += c["lines"]
    return labels, (seconds / lines if lines else None), 0


def main():
    gold = json.loads((HERE / "gold.json").read_text())["speakers"]
    report = {}
    for book in ("en", "frd"):
        spans = {sid: who for ch in gold[book].values() for sid, who in ch.items()}
        rules = from_measure(f"out/{book}-rules.json", book)
        setups = {
            "rules": rules,
            "v3 as shipped": from_measure(f"out/{book}-neural.json", book),
            "v3, cleaned candidates": from_measure(f"out/{book}-neural-kept.json", book),
            "scene pass, cleaned candidates": from_scene(f"out/{book}-scene.json"),
            "scene pass, titled names": from_scene(f"out/{book}-scene-titled.json"),
        }
        rules_named = {s for s in spans if rules[0].get(s)}
        for name in ("v3, cleaned candidates", "scene pass, cleaned candidates", "scene pass, titled names"):
            if setups[name]:
                base, secs, refused = setups[name]
                merged = {s: (rules[0].get(s) or base.get(s)) for s in spans}
                frac = (len(spans) - len(rules_named)) / len(spans)
                setups[f"rules first, then {name}"] = (merged, secs * frac if secs else None, refused)
        report[book] = {}
        for name, got in setups.items():
            if got is None:
                continue
            labels, secs, refused = got
            counts = {"right": 0, "wrong": 0, "vague": 0, "silent": 0}
            open_counts = {"right": 0, "wrong": 0, "vague": 0, "silent": 0}
            for s, who in spans.items():
                v = verdict(book, who, labels.get(s))
                counts[v] += 1
                if s not in rules_named:
                    open_counts[v] += 1
            report[book][name] = {"spans": len(spans), **counts, "rules_left_open": len(spans) - len(rules_named),
                                  "open_right": open_counts["right"], "open_wrong": open_counts["wrong"],
                                  "seconds_per_line": round(secs, 2) if secs else None,
                                  "refused_lines": refused}
    print(json.dumps(report, indent=1, ensure_ascii=False))
    (HERE / "out/score.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
