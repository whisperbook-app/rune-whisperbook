"""Cast 1.9.0's description tag against 1.8.0: PDNC decisions scored by PDNC's labels, and the owner's
Amber chapters replayed from the phone's Cast inputs. Standard library only.

    # 1. Replay a recorded PDNC chain with one Cast binary (eval/phase3_parity.py's run_book, CPU path).
    python3 -I unnamed_check.py run --book pdnc-TheGambler --cast <frozen binary> --variant base
    python3 -I unnamed_check.py run --book pdnc-TheGambler --cast <frozen binary> --variant new
    # 2. Score both variants of every book that has them; counts only.
    python3 -I unnamed_check.py score --classes <step-3 reading> --amber <amber-score output> --out cast-1.9.0-unnamed.json
    # 3. Print every description answer PDNC's aliases call wrong, with a short excerpt (terminal only).
    python3 -I unnamed_check.py wrong [--book pdnc-X]
    # 4. Amber: build a scratch store from the pulled phone objects and replay chapters with one binary.
    python3 -I unnamed_check.py amber-run --phone <pulled dir> --work <scratch dir> --cast <bin> --variant base
    python3 -I unnamed_check.py amber-score --phone <pulled dir> --work <scratch dir> [--out amber.json] [--show]

`run` writes only under whisperbook-speaker-model's git-ignored work/phase3/unnamed/<book>-<variant>/:
a scratch store of hard links (as phase3_parity.link_store does), the debug dump, and run.json, which
holds the chain's decisions (the attribution artifacts' own decisions: the dump records the model's
rows, not the final decision) and the refs of the mention sets and candidates it wrote.

Judging, per PDNC-labelled line of work/examples/<book>.jsonl (the lines 1.8.0's table counted):
- no decision or `unknown`: open;
- `narrator`: right when the PDNC speaker is the storyteller (the character PDNC aliases "Narr");
- a name candidate: right when one of its labels names the speaker (eval/phase1_check.py's judge,
  decision 5, with the bare-surname rule);
- a description candidate: right when its key, whitespace collapsed, equals the article-stripped,
  lowercased form of one of the speaker's PDNC aliases. Split-voice: the speaker is a named person
  (PDNC lists a non-description alias) who is on the window's roster (`gold` not empty).
"""
from __future__ import annotations

import argparse
import ast
import csv
import glob
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
# WB_WORKSPACE: the folder holding the sibling checkouts (default: this repository's parent, as in workspace.json).
WORKSPACE = Path(os.environ.get("WB_WORKSPACE", Path(__file__).resolve().parents[3]))
ROOT = WORKSPACE / "whisperbook-speaker-model"
HERE = Path(__file__).resolve().parent
WORK = ROOT / "work/phase3/unnamed"
BOOKS = ["pdnc-PrideAndPrejudice", "pdnc-HardTimes", "pdnc-OliverTwist", "pdnc-TheAgeOfInnocence",
         "pdnc-TheSignOfTheFour", "pdnc-TheGambler", "pdnc-TheInvisibleMan", "pdnc-TheManWhoWasThursday"]
ART = re.compile(r"(?i)^(the|a|an)\s+")
# The variant folder of the new run: "new" (Task 4, r18) or a later one such as "new19"; `--new` sets it.
NEW = "new"
# The previous new run (Cast 1.9.0, r19) that the title-rule lines are counted against; `--prev` sets it.
PREV = "new19"


def pc():
    sys.path.insert(0, str(ROOT / "eval"))
    import phase3_parity  # noqa: E402
    return phase3_parity


def p1():
    sys.path.insert(0, str(ROOT / "eval"))
    import phase1_check  # noqa: E402
    return phase1_check


def norm(s: str) -> str:
    return " ".join(s.split()).lower()


# ---------------------------------------------------------------- run (PDNC)

def link(src_objects: Path, store: Path, assets) -> Path:
    objects = store / "objects"
    objects.mkdir(parents=True, exist_ok=True)
    for f in src_objects.iterdir():
        dst = objects / f.name
        if not dst.exists():
            os.link(f, dst)
    for f, ref in assets:
        dst = objects / ref["sha256"]
        if not dst.exists():
            os.link(f, dst)
    return store


def recording(m, log: list):
    """Wraps phase3_parity.call so every result's output refs are kept, in run order."""
    inner = m.call

    def call(cast, store, env, req, n):
        result = inner(cast, store, env, req, n)
        log.append({"n": n, "operation_id": req["operation_id"], "output_refs": result["output_refs"]})
        return result
    m.call = call


def cmd_run(a):
    m = pc()
    out = WORK / f"{a.book}-{a.variant}"
    store = link(ROOT / f"work/cast/stores/{a.book}/stores/cast/objects", out / "store", m.ASSETS)
    log: list = []
    recording(m, log)
    ort = next(iter(glob.glob(str(ROOT / ".venv/lib/python3*/site-packages/onnxruntime/capi/libonnxruntime*.dylib"))))
    t0 = time.time()
    decisions, observations, seconds, labels = m.run_book(a.book, Path(a.cast).resolve(), store, out / "dump", ort)
    (out / "run.json").write_text(json.dumps({
        "book": a.book, "variant": a.variant, "cast": str(a.cast), "seconds_attribute": round(seconds, 1),
        "seconds_total": round(time.time() - t0, 1), "calls": log, "observations": observations,
        "decisions": decisions}) + "\n")
    print(f"{a.book} {a.variant}: {len(decisions)} decisions, {round(time.time() - t0)} s")


# ---------------------------------------------------------------- shared reading of a run

def obj(store: Path, ref) -> dict:
    return json.loads((store / "objects" / ref["sha256"]).read_bytes())


def load_run(out: Path):
    """Decisions, candidates by id, candidate ids per chapter, description candidate ids, mention sets."""
    run = json.loads((out / "run.json").read_text())
    store = out / "store"
    sets = {}  # sha -> mention set
    cands = None
    for c in run["calls"]:
        for r in c["output_refs"]:
            if r["schema_id"] == "whisperbook.mentions":
                sets[r["sha256"]] = obj(store, r)
            elif r["schema_id"] == "whisperbook.cast_candidates" and c["operation_id"] == "cast.reconcile":
                cands = obj(store, r)
    kinds = {(sha, m["mention_id"]): m["kind"] for sha, s in sets.items() for m in s["mentions"]}
    chapter_of = {sha: s["chapter_id"] for sha, s in sets.items()}
    by_id, per_chapter, described = {}, defaultdict(set), set()
    for c in cands["candidates"]:
        by_id[c["candidate_id"]] = c
        for e in c["evidence"]:
            sha = e["mentions"]["sha256"]
            if sha in chapter_of:
                per_chapter[chapter_of[sha]].add(c["candidate_id"])
            if kinds.get((sha, e["mention_id"])) == "description":
                described.add(c["candidate_id"])
    return run, by_id, per_chapter, described, sets


# ---------------------------------------------------------------- PDNC scoring

def pdnc_people(book: str):
    """PDNC character -> (description keys, named?, storyteller?), from character_info.csv."""
    out = {}
    with (ROOT / "data/pdnc/data" / book[len("pdnc-"):] / "character_info.csv").open(encoding="utf-8") as f:
        for c in csv.DictReader(f):
            al = {c["Main Name"], *ast.literal_eval(c["Aliases"])}
            narr = any(a.strip("_ ").lower() == "narr" for a in al)
            al = {a for a in al if a.strip("_ ").lower() != "narr"}
            keys = {norm(ART.sub("", a)) for a in al}
            named = any(not ART.match(a) for a in al)
            out[c["Main Name"]] = {"keys": keys, "named": named, "narrator": narr}
    return out


def labelled(book: str):
    """span_id -> (speaker, on the roster?) for every line PDNC labels, as 1.8.0's table counted."""
    lines = {}
    for line in (ROOT / f"work/examples/{book}.jsonl").open(encoding="utf-8"):
        ex = json.loads(line)
        for s in ex["spans"]:
            if s.get("gold") is None or s.get("speaker") is None:
                continue
            prev = lines.get(s["span_id"])
            lines[s["span_id"]] = (s["speaker"], bool(s["gold"]) or bool(prev and prev[1]))
    return lines


def verdicts(book: str, out: Path, strict: bool = False):
    """span_id -> (verdict, kind, detail) for every labelled line, and the run's candidate facts."""
    m1 = p1()
    m1.BARE_SURNAMES = not strict  # strict: PDNC's listed names only, the 1.8.0 table's judge
    aliases = m1.aliases_for(book)
    m1.BARE_SURNAMES = True
    be = m1.be
    people = pdnc_people(book)
    run, by_id, per_chapter, described, sets = load_run(out)
    res = {}
    for sid, (who, on) in labelled(book).items():
        d = run["decisions"].get(sid)
        kind = d["speaker_kind"] if d else "missing"
        info = people.get(who, {"keys": set(), "named": True, "narrator": False})
        if kind == "narrator":
            res[sid] = ("right" if info["narrator"] else "wrong", "narrator", None)
        elif kind == "candidate":
            cid = d["candidate_id"]
            labels = by_id[cid]["labels"]
            if cid in described:
                key = norm(labels[0])
                v = "right" if key in info["keys"] else "wrong"
                split = info["named"] and on
                res[sid] = (v, "description", {"key": key, "speaker": who, "split": split, "on": on,
                                               "named": info["named"], "decision": d})
            else:
                person = aliases.get(who)
                ok = person is not None and any(be.is_speaker(l, person) for l in labels)
                res[sid] = ("right" if ok else "wrong", "name", None)
        else:
            res[sid] = ("open", kind, None)
    return res, run, by_id, per_chapter, described


def score_book(book: str, classes: dict | None = None, keys: bool = False):
    base, new = WORK / f"{book}-base", WORK / f"{book}-{NEW}"
    vb, rb, cb, pb, db = verdicts(book, base)
    vn, rn, cn, pn, dn = verdicts(book, new)
    lines = labelled(book)
    count = lambda v, on=None: {k: sum(1 for sid, x in v.items() if x[0] == k and (on is None or lines[sid][1] == on))  # noqa: E731
                                for k in ("right", "wrong", "open")}
    changed = Counter()
    for sid in set(rb["decisions"]) | set(rn["decisions"]):
        a, b = rb["decisions"].get(sid), rn["decisions"].get(sid)
        if a != b:
            ka = a["speaker_kind"] if a else "missing"
            kb = (("description" if b["candidate_id"] in dn else "name") if b and b["speaker_kind"] == "candidate"
                  else (b["speaker_kind"] if b else "missing"))
            changed[f"{ka} -> {kb}"] += 1
    sb, sn = verdicts(book, base, strict=True)[0], verdicts(book, new, strict=True)[0]
    lost = sum(1 for sid, x in vb.items() if x[0] == "right" and vn[sid][0] != "right")
    desc = [x[2] for x in vn.values() if x[1] == "description"]
    dc = Counter()
    for x in desc:
        right = x["key"] in pdnc_people(book).get(x["speaker"], {"keys": set()})["keys"]
        dc["right" if right else "wrong by PDNC aliases"] += 1
        dc[("split-voice" if x["split"] else "not split-voice") + (", right" if right else ", wrong by aliases")] += 1
    # One voice for several people: a description candidate whose answers PDNC gives to more than one speaker.
    # A description candidate is scoped to one chapter, so "per candidate" is "per chapter".
    who = defaultdict(Counter)
    for sid, x in vn.items():
        if x[1] == "description":
            who[rn["decisions"][sid]["candidate_id"]][x[2]["speaker"]] += 1
    merged = {c: w for c, w in who.items() if len(w) > 1}
    main_voice = {c: w.most_common(1)[0][0] for c, w in merged.items()}
    other_voice = {sid for sid, x in vn.items() if x[1] == "description"
                   and rn["decisions"][sid]["candidate_id"] in merged
                   and x[2]["speaker"] != main_voice[rn["decisions"][sid]["candidate_id"]]}
    dc["candidates answering for 2+ PDNC speakers"] = len(merged)
    dc["lines of those candidates"] = sum(1 for sid, x in vn.items()
                                          if x[1] == "description" and rn["decisions"][sid]["candidate_id"] in merged)
    dc["lines of those candidates not of their most frequent speaker (wrong voice)"] = len(other_voice)
    # Title rule (Cast 1.10.0): lines the previous run (PREV, 1.9.0) gave to a description candidate that this run
    # gives to a name candidate. Counted when PREV's run exists; right/wrong by the name judge.
    if (WORK / f"{book}-{PREV}/run.json").exists():
        rp, _, _, dp, _ = load_run(WORK / f"{book}-{PREV}")
        _, title = identity(rp, rn, dp, dn)
        dc["title-rule lines"] = len(title)
        dc["title-rule lines, labelled, right"] = sum(1 for sid in title if sid in vn and vn[sid][0] == "right")
        dc["title-rule lines, labelled, wrong"] = sum(1 for sid in title if sid in vn and vn[sid][0] == "wrong")
    errors = set()
    if classes is not None:
        # Step 3, read by hand, by (key, PDNC speaker) group: each description answer PDNC's aliases call
        # wrong is an alias gap (the description does describe the speaker) or a real error.
        mine = classes.get(book, {})
        for sid, x in vn.items():
            if x[1] == "description" and x[0] == "wrong":
                got = mine.get(sid) or mine.get(f"{x[2]['key']}|{x[2]['speaker']}", "not read")
                dc["wrong by aliases, read: " + got] += 1
                if got == "real error":
                    errors.add(sid)
        dc["real errors or wrong voice (either)"] = len(errors | other_voice)
    chapters = sorted(set(pb) | set(pn), key=lambda c: (len(c), c))
    per_ch = {c: [len(pb.get(c, ())), len(pn.get(c, ())), len(pn.get(c, set()) & dn)] for c in chapters}
    nb, nn = [v[0] for v in per_ch.values()], [v[1] for v in per_ch.values()]
    return {
        "lines (PDNC labelled)": len(vn), "of which the speaker is on the roster": sum(1 for x in lines.values() if x[1]),
        "1.8.0": count(vb), "1.9.0": count(vn), "right lines lost": lost,
        "on-roster lines (1.8.0 table's set): 1.8.0": count(vb, True), "on-roster lines: 1.9.0": count(vn, True),
        "on-roster lines, strict names (the 1.8.0 table's judge): 1.8.0": count(sb, True),
        "on-roster lines, strict names: 1.9.0": count(sn, True),
        "right lines lost, strict names": sum(1 for sid, x in sb.items() if x[0] == "right" and sn[sid][0] != "right"),
        "off-roster lines: 1.8.0": count(vb, False), "off-roster lines: 1.9.0": count(vn, False),
        "decisions changed (all spans)": dict(changed),
        "description answers (labelled lines)": len(desc),
        "description answers": dict(sorted(dc.items())),
        "description answers by key, right / wrong": None if not keys else {k: [sum(1 for x in desc if x["key"] == k and x["key"] in pdnc_people(book).get(x["speaker"], {"keys": set()})["keys"]),
                                                          sum(1 for x in desc if x["key"] == k and x["key"] not in pdnc_people(book).get(x["speaker"], {"keys": set()})["keys"])]
                                                      for k in sorted({x["key"] for x in desc})},
        "description answers on unlabelled spans": sum(1 for sid, d in rn["decisions"].items()
                                                       if d["speaker_kind"] == "candidate" and d["candidate_id"] in dn and sid not in vn),
        "candidates": {"1.8.0 all": len(cb), "1.9.0 all": len(cn), "1.9.0 description": len(dn),
                       "per chapter 1.8.0 (mean, max)": [round(sum(nb) / len(nb), 1), max(nb)],
                       "per chapter 1.9.0 (mean, max)": [round(sum(nn) / len(nn), 1), max(nn)]},
        "candidates per chapter [1.8.0, 1.9.0, of which description]": per_ch,
        "observations 1.9.0": dict(Counter(o["code"] for o in rn["observations"])),
        "seconds (attribute) 1.8.0 / 1.9.0": [rb["seconds_attribute"], rn["seconds_attribute"]],
    }


def scenes_same(book: str):
    """Whether the two dumps hold the same scenes, model rows and answers (v3's scenes unchanged)."""
    diff = 0
    for f in sorted((WORK / f"{book}-base/dump").glob("*.json")):
        g = WORK / f"{book}-{NEW}/dump" / f.name
        if not g.exists() or json.loads(f.read_text()) != json.loads(g.read_text()):
            diff += 1
    return {"chapters": len(list((WORK / f"{book}-base/dump").glob("*.json"))), "chapters differing": diff}


def cmd_score(a):
    report = {"judge": "PDNC labels of work/examples/<book>.jsonl; names by eval/phase1_check.py (bare surnames); "
                       "descriptions by article-stripped PDNC aliases", "books": {}}
    books = a.book or [b for b in BOOKS if (WORK / f"{b}-base/run.json").exists() and (WORK / f"{b}-{NEW}/run.json").exists()]
    classes = json.loads(a.classes.read_text()) if a.classes else None
    total = Counter()
    for b in books:
        r = score_book(b, classes, a.keys)
        r["dumps (scenes, rows, answers) 1.8.0 vs 1.9.0"] = scenes_same(b)
        report["books"][b] = r
        print(b, r["1.8.0"], r["1.9.0"], "desc", r["description answers"], file=sys.stderr)
        total["description answers"] += r["description answers (labelled lines)"]
        total["right lines lost"] += r["right lines lost"] + r["right lines lost, strict names"]
        for k, v in r["description answers"].items():
            total[k] += v
    unread = total["wrong by aliases, read: not read"]
    if classes is not None and unread:
        unread_books = [b for b, r in report["books"].items() if r["description answers"].get("wrong by aliases, read: not read")]
        raise SystemExit(f"score: {unread} description answers PDNC's aliases call wrong are not read in --classes "
                         f"({', '.join(unread_books)}); nothing written")
    n = total["description answers"]
    if classes is not None and n:
        real = total["wrong by aliases, read: real error"]
        report["totals"] = {
            **dict(sorted(total.items())),
            "Step 3 reading": "by (key, PDNC speaker) group, not line by line",
            "real-error precision (tag level)": round((n - real) / n, 3),
            "voice-level precision (real errors and wrong-voice lines counted wrong)":
                round((n - total["real errors or wrong voice (either)"]) / n, 3),
        }
    if a.amber and a.amber.exists():
        report["amber"] = json.loads(a.amber.read_text())
    text = json.dumps(report, indent=1)
    if a.out:
        a.out.write_text(text + "\n")
    print(text)


def cmd_wrong(a):
    """Every description answer PDNC's aliases call wrong, with a short excerpt, for reading by hand."""
    for b in a.book or BOOKS:
        out = WORK / f"{b}-{NEW}"
        if not (out / "run.json").exists():
            continue
        v, run, by_id, _, _ = verdicts(b, out)
        # The reading book: every mention set names it.
        _, _, _, _, sets = load_run(out)
        rb = obj(out / "store", next(iter(sets.values()))["reading_book"])
        blocks = {bl["block_id"]: bl["text"] for bl in rb["blocks"]}
        people = pdnc_people(b)
        for sid, (verdict, kind, x) in sorted(v.items()):
            if kind != "description" or (verdict == "right" and not a.all):
                continue
            ev = x["decision"]["evidence"][0]
            t = blocks.get(ev["block_id"], "")
            s, e = ev["range"]["start"], ev["range"]["end"]
            enc = t.encode("utf-8")
            excerpt = enc[max(0, s - 60):e + 20].decode("utf-8", "replace").replace("\n", " / ")
            print(f"[{b}] {sid} {verdict} key={x['key']!r} speaker={x['speaker']!r} named={x['named']} on={x['on']} "
                  f"pdnc={sorted(people.get(x['speaker'], {'keys': set()})['keys'])[:6]} | {excerpt}")


# ---------------------------------------------------------------- Amber

def amber_invoke(cast: Path, store: Path, env: dict, req: dict, n: str) -> dict:
    inv = {"execution_id": f"amber-{n}", "attempt_id": "1", "request": req}
    (store.parent / "invocations").mkdir(exist_ok=True)
    (store.parent / "invocations" / f"{n}.json").write_text(json.dumps(inv))
    out = subprocess.run([str(cast), "execute", "--store", str(store)], input=json.dumps(inv), text=True,
                         capture_output=True, env=env, check=False)
    events = [json.loads(line) for line in out.stdout.splitlines() if line.strip()]
    last = events[-1] if events else {}
    if "result" not in last:
        raise SystemExit(f"{req['operation_id']} {n}: exit {out.returncode}; {last.get('error') or ''} "
                         f"stderr {out.stderr[-1500:]!r}")
    return last["result"]


def amber_inputs(phone: Path):
    """The book's closure (reading book, raw book, source text and snapshot, the PDF), every
    segmentation by chapter, and the phone's own mention sets and candidates, from the pulled objects."""
    book = json.loads((phone / "book.json").read_text())
    keep = ("whisperbook.reading_book", "whisperbook.raw_book", "whisperbook.source_bytes", "whisperbook.source_snapshot")
    ref = lambda r: {k: r[k] for k in ("schema_id", "schema_version", "sha256", "media_type", "byte_length")}  # noqa: E731
    closure = [ref(g) for g in book["grants"] if g["schema_id"] in keep]
    segs, phone_sets = {}, {}
    for g in book["grants"]:
        if g["schema_id"] == "whisperbook.segmentation":
            segs[json.loads((phone / "objects" / g["sha256"]).read_bytes())["chapter_id"]] = ref(g)
        elif g["schema_id"] == "whisperbook.mentions":
            phone_sets[json.loads((phone / "objects" / g["sha256"]).read_bytes())["chapter_id"]] = ref(g)
    order = [c["chapter_id"] for c in book["reading"]["chapters"]]
    return book, closure, segs, phone_sets, order


def cmd_amber_run(a):
    """The ranker chain on the phone's own inputs, on the Mac CPU: cast.mentions per chapter under
    en-speaker-ranker-v1 (every chapter, so reconcile sees the whole book as the phone did),
    cast.reconcile with cast.candidate_gender.v1 (the phone's candidates carry genders), then
    cast.attribute for the chapters asked. Request shapes are phase3_parity's recorded ones."""
    m = pc()
    book, closure, segs, phone_sets, order = amber_inputs(a.phone)
    reading = next(r for r in closure if r["schema_id"] == "whisperbook.reading_book")
    work = a.work / a.variant
    store = link(a.phone / "objects", work / "store", m.ASSETS)
    ort = next(iter(glob.glob(str(ROOT / ".venv/lib/python3*/site-packages/onnxruntime/capi/libonnxruntime*.dylib"))))
    env = dict(os.environ, ORT_DYLIB_PATH=ort, WB_RANKER_DEBUG_DUMP=str(work / "dump"))
    (work / "dump").mkdir(parents=True, exist_ok=True)
    ref = lambda r: {k: r[k] for k in ("schema_id", "schema_version", "sha256", "media_type", "byte_length")}  # noqa: E731
    calls, sets = [], {}
    chapters = [c for c in order if c in segs]
    for ch in chapters:
        req = {"operation_id": "cast.mentions", "operation_version": 1,
               "payload": {"reading_book": reading, "segmentation": segs[ch]},
               "input_artifacts": [segs[ch]] + closure + m.REFS, "required_features": [],
               "execution_profile": m.PROFILE}
        res = amber_invoke(a.cast, store, env, req, f"m-{ch}")
        sets[ch] = ref(m.output(res, "whisperbook.mentions"))
        calls.append({"n": f"m-{ch}", "operation_id": "cast.mentions", "output_refs": res["output_refs"]})
    all_sets = [sets[c] for c in chapters]
    all_segs = [segs[c] for c in chapters]
    req = {"operation_id": "cast.reconcile", "operation_version": 1, "payload": {"mention_sets": all_sets},
           "input_artifacts": all_sets + all_segs + closure + m.REFS,
           "required_features": ["cast.candidate_gender.v1"], "execution_profile": m.PROFILE}
    res = amber_invoke(a.cast, store, env, req, "r")
    cands = ref(m.output(res, "whisperbook.cast_candidates"))
    calls.append({"n": "r", "operation_id": "cast.reconcile", "output_refs": res["output_refs"]})
    decisions, observations, seconds = {}, [], {}
    for ch in a.chapter:
        req = {"operation_id": "cast.attribute", "operation_version": 1,
               "payload": {"reading_book": reading, "segmentation": segs[ch], "cast_candidates": cands},
               "input_artifacts": [cands] + all_sets + all_segs + closure + m.REFS, "required_features": [],
               "execution_profile": m.PROFILE}
        t0 = time.time()
        res = amber_invoke(a.cast, store, env, req, f"a-{ch}")
        seconds[ch] = round(time.time() - t0, 1)
        calls.append({"n": f"a-{ch}", "operation_id": "cast.attribute", "output_refs": res["output_refs"]})
        observations += res.get("quality_observations", [])
        att = obj(store, m.output(res, "whisperbook.attribution"))
        for d in att["decisions"]:
            decisions[d["span_id"]] = dict(d, chapter=ch)
    same_sets = sum(1 for c in chapters if phone_sets.get(c, {}).get("sha256") == sets[c]["sha256"])
    (work / "run.json").write_text(json.dumps({
        "variant": a.variant, "cast": str(a.cast), "chapters attributed": a.chapter, "seconds": seconds,
        "mention sets equal to the phone's": f"{same_sets} of {len(chapters)}",
        "candidates equal to the phone's": cands["sha256"] == book["candidates"]["sha256"],
        "calls": calls, "observations": observations, "decisions": decisions}) + "\n")
    print(f"amber {a.variant}: {len(decisions)} decisions; mention sets equal to the phone's {same_sets}/{len(chapters)}; "
          f"candidates equal {cands['sha256'] == book['candidates']['sha256']}")


def cmd_amber_score(a):
    runs = {"base": load_run(a.work / "base"), "new": load_run(a.work / NEW)}
    _, closure, _, _, _ = amber_inputs(a.phone)
    rb = obj(a.work / "base/store", next(r for r in closure if r["schema_id"] == "whisperbook.reading_book"))
    blocks = {bl["block_id"]: bl["text"] for bl in rb["blocks"]}
    (rnb, cb, pb, db, _), (rnn, cn, pn, dn, _) = runs["base"], runs["new"]
    out = {"chapters": {}}
    for ch in rnn["chapters attributed"]:
        ids = [s for s, d in rnn["decisions"].items() if d["chapter"] == ch]
        kb = Counter(rnb["decisions"][s]["speaker_kind"] for s in ids)
        kn = Counter(("description" if d["candidate_id"] in dn else "candidate") if d["speaker_kind"] == "candidate"
                     else d["speaker_kind"] for d in (rnn["decisions"][s] for s in ids))
        changed = Counter()
        for s in ids:
            x, y = rnb["decisions"][s], rnn["decisions"][s]
            if {k: v for k, v in x.items() if k != "chapter"} != {k: v for k, v in y.items() if k != "chapter"}:
                to = cn[y["candidate_id"]]["labels"][0] if y["speaker_kind"] == "candidate" else y["speaker_kind"]
                changed[f"{x['speaker_kind']} -> {'description ' if y.get('candidate_id') in dn else ''}{to}"] += 1
                if a.show:
                    ev = y.get("evidence") or [{}]
                    t = blocks.get(ev[0].get("block_id"), "").encode()
                    r = ev[0].get("range", {"start": 0, "end": 0})
                    print(ch, s, to, "|", t[max(0, r["start"] - 50):r["end"] + 15].decode("utf-8", "replace").replace("\n", " / "))
        out["chapters"][ch] = {"spans": len(ids), "1.8.0": dict(kb), "1.9.0": dict(kn),
                               "changed": dict(changed),
                               "candidates [1.8.0, 1.9.0, of which description]": [len(pb.get(ch, ())), len(pn.get(ch, ())),
                                                                                    len(pn.get(ch, set()) & dn)],
                               "description candidates 1.9.0": sorted(cn[c]["labels"][0] for c in pn.get(ch, set()) & dn)
                               if a.show else None}
    out["candidates all [1.8.0, 1.9.0, of which description]"] = [len(cb), len(cn), len(dn)]
    out["observations 1.9.0"] = dict(Counter(o["code"] for o in rnn["observations"]))
    text = json.dumps(out, indent=1)
    if a.out:
        a.out.write_text(text + "\n")
    print(text)


# ---------------------------------------------------------------- suggest (Cast 1.10.0 description -> name)

VOTE_P, VOTE_MIN, VOTE_SHARE = 0.5, 3, 0.75


def suggest_for(decisions: list):
    """The vote rule (merge plan, Global Constraints). `decisions` are the attribution decisions of one
    description candidate D in one chapter. Returns the candidate id N, or None.
    N gets the suggestion when alternatives with confidence >= 0.5 name it at least 3 times and those votes
    are at least 0.75 of all of D's decisions (those with no alternative, or a weak one, stay in the count)."""
    votes = Counter(alt["candidate_id"] for d in decisions for alt in d.get("alternatives") or []
                    if alt.get("confidence") is not None and alt["confidence"] >= VOTE_P)
    if not votes:
        return None
    n, count = votes.most_common(1)[0]
    if count < VOTE_MIN or count / len(decisions) < VOTE_SHARE:
        return None
    return n


def selftest():
    alt = lambda n, p: {"alternatives": [{"candidate_id": n, "confidence": p}]}  # noqa: E731
    line = lambda *a: {"speaker_kind": "candidate", "candidate_id": "D", **(alt(*a) if a else {"alternatives": []})}  # noqa: E731
    cases = [
        ("4 lines, alternatives (p 0.6) name N -> N", [line("N", 0.6)] * 4, "N"),
        ("2 votes, 2 lines -> none (fewer than 3)", [line("N", 0.6)] * 2, None),
        ("3 votes of 5 lines -> none (0.6 < 0.75)", [line("N", 0.6)] * 3 + [line()] * 2, None),
        ("votes at p 0.49 -> none", [line("N", 0.49)] * 4, None),
        ("3 votes of 4 lines -> N (0.75 holds)", [line("N", 0.6)] * 3 + [line()], "N"),
        ("p exactly 0.5 counts", [line("N", 0.5)] * 3, "N"),
        ("votes split over two names -> none", [line("N", 0.9)] * 2 + [line("M", 0.9)] * 2, None),
        ("low-p votes do not count but stay in the share", [line("N", 0.9)] * 3 + [line("N", 0.2)] * 2, None),
    ]
    bad = 0
    for name, decs, want in cases:
        got = suggest_for(decs)
        print(("ok   " if got == want else "FAIL ") + name + ("" if got == want else f": got {got!r}, want {want!r}"))
        bad += got != want
    if bad:
        raise SystemExit(f"suggest --selftest: {bad} of {len(cases)} cases fail")
    print(f"suggest --selftest: {len(cases)} cases pass")


def strip_alt(d):
    return {k: v for k, v in d.items() if k != "alternatives"}


def identity(prev_run, new_run, described_prev, described_new):
    """Per span, how the new run's decision differs from the previous run's: identical, only `alternatives`
    on a description candidate's decision (a), a description candidate's line moved to a name candidate
    (the title rule, b), or anything else (listed). Plus whether every mention set and the candidates match."""
    c = Counter()
    other = Counter()
    title = []
    pd, nd = prev_run["decisions"], new_run["decisions"]
    for sid in sorted(set(pd) | set(nd)):
        x, y = pd.get(sid), nd.get(sid)
        if x == y:
            c["identical"] += 1
        elif x is None or y is None:
            c["other"] += 1
            other["span only in one run"] += 1
        elif (x["speaker_kind"] == "candidate" and y["speaker_kind"] == "candidate"
              and x["candidate_id"] == y["candidate_id"] and x["candidate_id"] in described_prev
              and strip_alt(x) == strip_alt(y)):
            c["(a) alternatives only, on a description candidate"] += 1
        elif (x["speaker_kind"] == "candidate" and x["candidate_id"] in described_prev
              and y["speaker_kind"] == "candidate" and y["candidate_id"] not in described_new):
            c["(b) description candidate -> name candidate (title rule)"] += 1
            title.append(sid)
        else:
            c["other"] += 1
            other[f"{x['speaker_kind']} -> {y['speaker_kind']}: fields "
                  + ",".join(sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k)))] += 1
    refs = lambda r: [(cl["operation_id"], o["schema_id"], o["sha256"]) for cl in r["calls"]  # noqa: E731
                      if cl["operation_id"] != "cast.attribute" for o in cl["output_refs"]]
    c["_other detail"] = dict(other)
    c["_mention sets and candidates byte-identical"] = refs(prev_run) == refs(new_run)
    return dict(c), title


def suggest_book(b, prev, m1):
    be = m1.be
    out_n, out_p = WORK / f"{b}-{NEW}", WORK / f"{b}-{prev}"
    vn, rn, by_id, per_chapter, dn = verdicts(b, out_n)
    vp, rp, _, _, dp = verdicts(b, out_p)
    vb = verdicts(b, WORK / f"{b}-base")[0]
    ident, title = identity(rp, rn, dp, dn)
    aliases = m1.aliases_for(b)
    t = Counter({"lines": len(title)})
    for sid in title:
        if sid in vn:
            t["labelled"] += 1
            t["right" if vn[sid][0] == "right" else "wrong"] += 1
            t["1.9.0 description answer was right by PDNC aliases" if vp[sid][0] == "right" else "1.9.0 description answer was wrong by PDNC aliases"] += 1
    lost = Counter({"vs 1.9.0, all kinds": 0, "vs 1.9.0, prev decision a name (name candidates: must be 0)": 0})
    for sid, x in vp.items():
        if x[0] == "right" and vn[sid][0] != "right":
            lost["vs 1.9.0, all kinds"] += 1
            lost[f"vs 1.9.0, prev decision a {x[1]} (name candidates: must be 0)"] += 1
    lost["vs 1.8.0, all kinds"] = sum(1 for sid, x in vb.items() if x[0] == "right" and vn[sid][0] != "right")
    names = lambda v: sum(1 for x in v.values() if x[1] == "name" and x[0] == "right")  # noqa: E731
    by_d = defaultdict(list)
    for sid, d in rn["decisions"].items():
        if d["speaker_kind"] == "candidate" and d["candidate_id"] in dn:
            by_d[d["candidate_id"]].append(sid)
    chapter_of = {c: ch for ch, ids in per_chapter.items() for c in ids if c in dn}
    s = Counter({k: 0 for k in ("description candidates with a suggestion", "description candidates without a suggestion",
                                "lines: right", "lines: wrong", "lines: split-voice lines a confirm fixes",
                                "lines: unnamed-speaker lines a wrong confirm breaks",
                                "lines: wrong, speaker is another named person here")})
    s["description candidates with decisions"] = len(by_d)
    s["labelled description-answer lines"] = sum(1 for x in vn.values() if x[1] == "description")
    s["of which the speaker has a name candidate in the chapter (split voice)"] = 0
    for sid, x in vn.items():
        if x[1] == "description":
            ch = chapter_of[rn["decisions"][sid]["candidate_id"]]
            who = aliases.get(x[2]["speaker"])
            if who and any(be.is_speaker(l, who) for c in per_chapter[ch] - dn for l in by_id[c]["labels"]):
                s["of which the speaker has a name candidate in the chapter (split voice)"] += 1
    detail = {}
    for cid, sids in by_d.items():
        n = suggest_for([rn["decisions"][x] for x in sids])
        if n is None:
            s["description candidates without a suggestion"] += 1
            continue
        assert n not in dn, "an alternative names a description candidate"
        ch = chapter_of[cid]
        here = per_chapter[ch] - dn
        s["description candidates with a suggestion"] += 1
        s["decisions of suggested candidates"] += len(sids)
        c = Counter()
        for sid in sids:
            if sid not in vn:
                continue
            who = vn[sid][2]["speaker"]
            person = aliases.get(who)
            ok = bool(person) and any(be.is_speaker(l, person) for l in by_id[n]["labels"])
            named_here = bool(person) and any(be.is_speaker(l, person) for x in here for l in by_id[x]["labels"])
            c["right" if ok else "wrong"] += 1
            if ok:
                c["split-voice lines a confirm fixes"] += 1
            elif not named_here:
                c["unnamed-speaker lines a wrong confirm breaks"] += 1
            else:
                c["wrong, speaker is another named person here"] += 1
        for k, v in c.items():
            s[f"lines: {k}"] += v
        s["suggested candidates with no labelled line"] += not (c["right"] or c["wrong"])
        s["suggested candidates, all labelled lines right"] += bool(c["right"] and not c["wrong"])
        s["suggested candidates, some labelled line wrong"] += bool(c["wrong"])
        detail[cid] = c
    r = s["lines: right"]
    w = s["lines: wrong"]
    s["suggestion precision (lines)"] = round(r / (r + w), 3) if r + w else None
    return {"title rule (lines moved description -> name candidate)": dict(t),
            "suggestions": dict(sorted(s.items())),
            "right lines lost": dict(lost),
            "right lines on name candidates 1.9.0 -> 1.10.0": [names(vp), names(vn)],
            "decisions vs 1.9.0": ident,
            "observations 1.10.0": dict(Counter(o["code"] for o in rn["observations"]))}


def amber_suggest(work, prev, show):
    rn, by_id, per_chapter, dn, _ = load_run(work / NEW)
    rp, _, _, dp, _ = load_run(work / prev)
    ident, title = identity(rp, rn, dp, dn)
    by_d = defaultdict(list)
    for sid, d in rn["decisions"].items():
        if d["speaker_kind"] == "candidate" and d["candidate_id"] in dn:
            by_d[d["candidate_id"]].append(sid)
    out = Counter({"description candidates with decisions": len(by_d), "title rule lines": len(title),
                   "description candidates in the attributed chapters, with no line (so no suggestion)":
                   len({c for ch in rn["chapters attributed"] for c in per_chapter.get(ch, set()) & dn} - set(by_d))})
    keys = []
    for cid, sids in by_d.items():
        n = suggest_for([rn["decisions"][x] for x in sids])
        ch = rn["decisions"][sids[0]]["chapter"]
        out["with a suggestion" if n else "without a suggestion"] += 1
        alts = [(by_id[al["candidate_id"]]["labels"][0], round(al["confidence"], 2)) for x in sids
                for al in rn["decisions"][x].get("alternatives") or []]
        keys.append((ch, by_id[cid]["labels"][0], len(sids), by_id[n]["labels"][:3] if n else ("none; alternatives " + str(alts)),
                     sum(1 for x in sids for al in rn["decisions"][x].get("alternatives") or [] if al["confidence"] >= VOTE_P)))
    if show:
        for ch, k, n, to, v in sorted(keys):
            print(f"amber {ch} {k!r} lines {n} votes(p>=0.5) {v} -> {to}")
    return {**dict(out), "decisions vs 1.9.0": ident,
            "observations 1.10.0": dict(Counter(o["code"] for o in rn["observations"]))}


def cmd_suggest(a):
    m1 = p1()
    report = {"rule": {"confidence at least": VOTE_P, "alternatives naming N at least": VOTE_MIN,
                       "share of D's decisions at least": VOTE_SHARE},
              "judge": "right = a label of N names the line's PDNC speaker (eval/phase1_check.py, bare surnames); "
                       "title rule right = the name candidate's labels name the speaker (same judge)",
              "books": {}}
    books = a.book or [b for b in BOOKS if (WORK / f"{b}-{NEW}/run.json").exists()]
    tot = Counter()
    for b in books:
        r = suggest_book(b, a.prev, m1)
        report["books"][b] = r
        for sec in ("title rule (lines moved description -> name candidate)", "suggestions", "right lines lost"):
            for k, v in r[sec].items():
                if isinstance(v, int) and not isinstance(v, bool):
                    tot[(sec, k)] += v
        for k, v in r["decisions vs 1.9.0"].items():
            if isinstance(v, int) and not isinstance(v, bool):
                tot[("decisions vs 1.9.0", k)] += v
        for k, v in r["decisions vs 1.9.0"].items():
            if k.startswith("_other detail"):
                for kk, vv in v.items():
                    tot[("decisions vs 1.9.0, other differences", kk)] += vv
    totals = {}
    for (sec, k), v in sorted(tot.items()):
        totals.setdefault(sec, {})[k] = v
    sg = totals.get("suggestions", {})
    r, w = sg.get("lines: right", 0), sg.get("lines: wrong", 0)
    sg["suggestion precision (lines)"] = round(r / (r + w), 3) if r + w else None
    t = totals.get("title rule (lines moved description -> name candidate)", {})
    t["title rule precision (labelled lines)"] = round(t.get("right", 0) / t["labelled"], 3) if t.get("labelled") else None
    totals["decisions vs 1.9.0"]["books whose mention sets and candidates are byte-identical"] = sum(
        1 for r in report["books"].values() if r["decisions vs 1.9.0"]["_mention sets and candidates byte-identical"])
    report["totals"] = totals
    if a.amber_work:
        report["amber"] = amber_suggest(a.amber_work, a.prev, a.amber_show)
    text = json.dumps(report, indent=1)
    if a.out:
        a.out.write_text(text + "\n")
    print(text)


def variant(v: str) -> str:
    """base, new, or a later new run's folder name (new19)."""
    if not re.fullmatch(r"base|new\w*", v):
        raise argparse.ArgumentTypeError(f"variant {v!r}: base or new[suffix]")
    return v


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--book", required=True)
    r.add_argument("--cast", type=Path, required=True)
    r.add_argument("--variant", type=variant, required=True)
    s = sub.add_parser("score")
    s.add_argument("--book", action="append")
    s.add_argument("--out", type=Path)
    s.add_argument("--amber", type=Path, help="amber-score's output, included as is")
    s.add_argument("--classes", type=Path, help="step 3's reading: {book: {span_id or 'key|PDNC speaker': "
                   "'alias gap' | 'real error'}}")
    s.add_argument("--keys", action="store_true", help="also count description answers by key (not for committed output)")
    w = sub.add_parser("wrong")
    w.add_argument("--book", action="append")
    w.add_argument("--all", action="store_true", help="right answers too")
    sg = sub.add_parser("suggest")
    sg.add_argument("--selftest", action="store_true")
    sg.add_argument("--book", action="append")
    sg.add_argument("--prev", type=variant, default="new19", help="the previous new run's variant folder (default new19)")
    sg.add_argument("--amber-work", type=Path, help="amber-run's --work folder; its <new> run is read for the Amber counts")
    sg.add_argument("--amber-show", action="store_true", help="print Amber's description candidates by key (terminal only)")
    sg.add_argument("--out", type=Path)
    ar = sub.add_parser("amber-run")
    ar.add_argument("--phone", type=Path, required=True)
    ar.add_argument("--work", type=Path, required=True)
    ar.add_argument("--cast", type=Path, required=True)
    ar.add_argument("--variant", type=variant, required=True)
    ar.add_argument("--chapter", action="append", help="chapters to attribute (default chapter-2 … chapter-6)")
    asc = sub.add_parser("amber-score")
    asc.add_argument("--phone", type=Path, required=True)
    asc.add_argument("--work", type=Path, required=True)
    asc.add_argument("--out", type=Path)
    asc.add_argument("--show", action="store_true", help="print changed lines with an excerpt (terminal only)")
    s.add_argument("--prev", type=variant, default="new19", help="the previous new run, for the title-rule line count")
    for p in (s, w, asc, sg):
        p.add_argument("--new", type=variant, default="new", help="the new run's variant folder (default new)")
    a = ap.parse_args()
    global NEW, PREV
    NEW = getattr(a, "new", "new")
    PREV = getattr(a, "prev", "new19")
    if a.cmd == "suggest" and a.selftest:
        return selftest()
    if a.cmd == "amber-run" and not a.chapter:
        a.chapter = [f"chapter-{i}" for i in range(2, 7)]
    {"run": cmd_run, "score": cmd_score, "wrong": cmd_wrong, "amber-run": cmd_amber_run,
     "amber-score": cmd_amber_score, "suggest": cmd_suggest}[a.cmd](a)


if __name__ == "__main__":
    main()
