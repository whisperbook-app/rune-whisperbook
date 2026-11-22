"""Candidate labels in scope per chapter (whole-book mode: a candidate belongs to the chapter of its evidence)."""
import json, sys
from pathlib import Path
store = Path(sys.argv[1]) / "stores/host/objects"
def load(r): return json.loads((store / r["sha256"]).read_text())
out = {}
for p in store.iterdir():
    try: d = json.loads(p.read_text())
    except Exception: continue
    if d.get("schema_id") != "whisperbook.cast_candidates": continue
    for c in d["candidates"]:
        for e in c["evidence"]:
            ch = load(e["mentions"])["chapter_id"]
            out.setdefault(ch, set()).add(tuple(c["labels"]))
print(json.dumps({k: sorted(" / ".join(l) for l in v) for k, v in sorted(out.items())}, ensure_ascii=False, indent=0))
