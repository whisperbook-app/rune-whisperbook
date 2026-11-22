"""Print a chapter as paragraphs with its dialogue spans numbered, for labelling."""
import json, sys
d = json.load(open(sys.argv[1])); cid = sys.argv[2]; limit = int(sys.argv[3]) if len(sys.argv) > 3 else 10**9
ch = next(c for c in d["chapters"] if c["chapter_id"] == cid)
by_block = {}
for i, r in enumerate(ch["dialogue"][:limit]):
    by_block.setdefault(r["block_id"], []).append((i, r))
last = max(by_block) if by_block else None
blocks = {b["block_id"]: b for b in d["blocks"]}
shown = 0
for bid in d["chapter_blocks"][cid]:
    b = blocks[bid]
    text = b["text"]
    marks = by_block.get(bid, [])
    out = text.encode()
    pieces, pos = [], 0
    for i, r in sorted(marks, key=lambda x: x[1]["range"]["start"]):
        s, e = r["range"]["start"], r["range"]["end"]
        pieces.append(out[pos:s].decode()); pieces.append(f"[{i}:" + out[s:e].decode() + "]"); pos = e
    pieces.append(out[pos:].decode())
    print("".join(pieces).replace("\n", " "))
    if marks and max(i for i, _ in marks) >= min(limit, len(ch["dialogue"])) - 1:
        break
