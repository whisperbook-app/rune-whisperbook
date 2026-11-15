"""Prepare the first N chapters of two Project Gutenberg novels for document.capture (plain text).

The document processor (document.rs, `document.prepare`) opens a new chapter at every block whose role is
`heading`; for plain text a block (a blank-line separated paragraph) is a heading when it starts with "# ",
"Chapter " or "Chapitre " (case-sensitive; the "# " is stripped from the chapter title).  Gutenberg's
"CHAPTER II." / "II\\n\\nTitle" markers match none of these, so every novel chapter marker is rewritten as
one paragraph "# <marker>".  Nothing else in the prose is changed.
"""
import re
from pathlib import Path

DL = Path("/Users/chakib/Documents/code/ai/rune-whisperbook/bench/voice-engines/.cache/dl")
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII"]


def _lines(p):
    return p.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")


def _drop_illustrations(text):
    """Remove Gutenberg's "[Illustration ...]" blocks (possibly multi-line) and the one "[_Copyright 1894 ..._]" credit line."""
    out, i, lines, dropped = [], 0, text.split("\n"), 0
    while i < len(lines):
        s = lines[i].lstrip()
        if s.startswith("[Illustration") or s.startswith("[_Copyright"):
            depth = 0
            while i < len(lines):
                depth += lines[i].count("[") - lines[i].count("]")
                i += 1
                if depth <= 0:
                    break
            dropped += 1
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out), dropped


def english(n=12):
    L = _lines(DL / "texts-en/pg1342.txt")
    # chapter 1 has no CHAPTER I. line in this edition (its marker is inside an illustration caption): the text starts at its first sentence
    start = next(i for i, l in enumerate(L) if l.startswith("It is a truth universally acknowledged"))
    end = next(i for i, l in enumerate(L) if re.match(rf"^CHAPTER {ROMAN[n]}\.?\s*$", l))
    body = "\n".join(L[start:end])
    parts = re.split(r"(?m)^CHAPTER ([IVXL]+)\.?\s*$", body)
    # parts: [ch1 text, 'II', ch2 text, 'III', ...]
    chunks = [("I", parts[0])] + [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]
    out, dropped = [], 0
    for num, txt in chunks:
        txt, d = _drop_illustrations(txt)
        dropped += d
        out.append(f"# CHAPTER {num}.\n\n" + re.sub(r"\n{3,}", "\n\n", txt).strip() + "\n")
    assert len(chunks) == n, len(chunks)
    return "\n".join(out), {"chapters": n, "illustration_blocks_removed": dropped, "first_line": L[start][:50]}


def french(n=12):
    L = _lines(DL / "texts-fr/pg17989.txt")
    marks = []
    for i, l in enumerate(L):
        if l in ROMAN and i > 60 and L[i + 1] == "" and L[i + 2] and not L[i + 2].startswith(" "):
            marks.append((i, l))
    # keep only the first occurrence of each numeral in order
    seq, want = [], 0
    for i, l in marks:
        if want < len(ROMAN) and l == ROMAN[want]:
            seq.append((i, l))
            want += 1
    assert len(seq) >= n + 1 and [s[1] for s in seq[:n]] == ROMAN[:n], seq
    out = []
    for k in range(n):
        i, num = seq[k]
        j = seq[k + 1][0]
        title = L[i + 2].strip()
        body = "\n".join(L[i + 4:j]).strip()
        out.append(f"# {num}  {title}\n\n" + re.sub(r"\n{3,}", "\n\n", body) + "\n")
    return "\n".join(out), {"chapters": n, "first_marker": f"{seq[0][1]} / {L[seq[0][0] + 2]}"}


def french_dashes(n=12):
    """Variant of french(): paragraph-initial Gutenberg "--" (an em dash in plain ASCII) becomes "— ".  Nothing else changes."""
    text, meta = french(n)
    new, k = re.subn(r"(?m)^--[ ]?", "— ", text)
    return new, meta | {"paragraph_initial_dashes_rewritten": k}


def build(outdir):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    meta = {}
    for name, fn in (("en", english), ("fr", french)):
        text, m = fn()
        (outdir / f"book_{name}_12.txt").write_text(text, encoding="utf-8")
        meta[name] = m | {"bytes": len(text.encode()), "words": len(text.split())}
    return meta


if __name__ == "__main__":
    import json, sys
    print(json.dumps(build(sys.argv[1]), indent=1))
