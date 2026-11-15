#!/usr/bin/env python3
"""Print the tables of a run_books.py result set (results/books-<book>-<run>.json).  Read-only.

  PYTHONDONTWRITEBYTECODE=1 /Users/chakib/Documents/code/ai/whisperbook-contracts/.venv/bin/python report_books.py [book-run ...]
"""
import json
import sys
from pathlib import Path

RES = Path(__file__).resolve().parent / "results"


def load(name):
    return json.loads((RES / f"books-{name}.json").read_text())["session"]


def table(rows, cols):
    w = [max(len(str(c)), *(len(str(r.get(c, ""))) for r in rows)) for c in cols]
    print("  " + "  ".join(str(c).ljust(x) for c, x in zip(cols, w)))
    for r in rows:
        print("  " + "  ".join(str(r.get(c, "")).ljust(x) for c, x in zip(cols, w)))


def main(names):
    for name in names:
        S = load(name)
        print(f"\n===== {name}  (wall {S.get('wall_secs')}s, crash: {S.get('crash')}) =====")
        print("document:", S["document"], "analysis mode:", S["analysis_mode"], "voice policy:", S["voice_policy_status"])
        print("cast requests:", S["cast_requests"], "cast total secs:", S["cast_total_secs"])
        rows = []
        ends = {r["chapter"]: r for r in S["snapshots"] if r["label"].startswith("end-") and "after-merge" not in r["label"]}
        for k in range(1, S["chapters"] + 1):
            a = S["analysis_per_prefix"][str(k)]
            e = ends.get(k, {})
            d = S["dialogue_lines_by_speaker_kind"].get(str(k), {})
            rows.append({"ch": k, "cands": a["candidates"], "named": a["named"], "speakers": a["speaking_candidates"], "dlg": sum(d.values()), "cand": d.get("candidate", 0), "unk": d.get("unknown", 0), "narr": d.get("narrator", 0),
                         "accepted": e.get("accepted_characters"), "derived": e.get("derived_identities_book"), "proposals": e.get("proposals_visible"), "new": e.get("proposals_new"),
                         "heard": e.get("heard_lines_so_far"), "spoil": len(e.get("spoiler_problems", [])), "chg": len(e.get("heard_lines_changed_since_heard", []))})
        table(rows, list(rows[0]))
        print("stability:", json.dumps(S["stability"], ensure_ascii=False)[:900])
        print("questions (merges issued):", S["questions_total"], "hear refusals:", S["hear_refusals"], "retries:", len(S.get("hear_retries", [])))
        print("recurrence (top 15):")
        table([{k: v for k, v in r.items() if k != "per_chapter"} for r in S["recurrence"]], ["name", "lines", "chapters_with_lines", "identities_heard", "voices_heard", "identity_stable_from_chapter", "voice_stable_from_chapter", "identities_final_state", "voices_final_state"])
        print("cost:")
        c = S["cost"]
        for t in ("cast.segment", "cast.mentions", "cast.reconcile", "cast.attribute"):
            xs = [(int(k.split("chapter-")[1]), v) for k, v in c["cast_secs"].items() if k.startswith(t + ":")]
            xs.sort()
            print(f"  {t:15s}", " ".join(f"{v:.2f}" for _, v in xs))
        print("  accept_script  ", " ".join(f"{v:.2f}" for k, v in sorted(c["accept_script_secs"].items(), key=lambda x: int(x[0].split('-')[1]))))
        for t in ("accept_artifacts", "adopt_take", "record_playback", "merge_characters"):
            xs = [(int(ch), d[t]) for ch, d in c["listen_commands_by_chapter"].items() if t in d]
            print(f"  {t:17s} mean", " ".join(f"{d['mean']:.2f}" for _, d in xs), "| max", " ".join(f"{d['max']:.2f}" for _, d in xs))
        print("  over 1 s:", c["commands_over_one_second"], c["slowest"][:4])
        print("errors:", len(S["errors"]), json.dumps(S["errors"][:2], ensure_ascii=False)[:600])
        print("findings:", [(f["id"], f["title"][:100]) for f in S["findings"]])


if __name__ == "__main__":
    main(sys.argv[1:] or ["en-main", "en-accept-all", "fr-main", "fr-accept-all"])
