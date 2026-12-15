"""Cut each passage into takes, the way a pipeline would before synthesis.

Two plans:

today     What the app does now (Cast 1.9, Conductor passages.v1, Voice 1.4 on the
          English path). Quoted speech and narration are separate takes, sentences of
          one kind merge within a paragraph up to 400 bytes, every take is followed by
          250 ms of silence, and the take keeps whatever silence the engine put around it.
smoothed  The same split between speech and narration (in the app they have different
          voices, so they stay separate takes), with pipeline-only fixes: a paragraph's
          run of one kind is one take, French titles are spelled out, quotation marks and
          dashes are removed from the engine text, take edges are trimmed and pauses
          follow the text's structure. See mix.py for the audio side.

Only standard library: the plan is the same whichever engine renders it.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent

TODAY_MAX_BYTES = 400  # whisperbook-conductor src/passages.rs MAX_PASSAGE_BYTES
TODAY_PAUSE_MS = 250  # whisperbook-conductor src/planner.rs, every utterance
SMOOTHED_MAX_BYTES = 1200

QUOTES = {'"': '"', "“": "”"}
ABBREVIATIONS = ("MM.", "M.", "Mme.", "Mlle.", "Mr.", "Mrs.", "Dr.", "St.")


def spans(paragraph: str) -> list[tuple[str, str]]:
    """(kind, text) runs: "dialogue" for an outermost balanced quotation, else "narration".

    Mirrors whisperbook-cast rules.rs segment_indexed for straight and curly double
    quotes. One difference, chosen to flatter today's pipeline rather than penalise it:
    a short quotation with no sentence punctuation inside ("dancing", "run through") is
    treated as narration, as if attribution gave it to the narrator and the Conductor
    merged it back.
    """
    marks = []
    stack: list[tuple[str, int]] = []
    for i, c in enumerate(paragraph):
        if stack and stack[-1][0] == c:
            _, start = stack.pop()
            if not stack:
                marks.append((start, i + 1))
        elif c in QUOTES:
            stack.append((QUOTES[c], i))
    dialogue = [False] * len(paragraph)
    for start, end in marks:
        inner = paragraph[start + 1 : end - 1]
        if not re.search(r"[.!?,;]", inner) and len(inner.split()) <= 3:
            continue
        dialogue[start:end] = [True] * (end - start)
    out: list[tuple[str, str]] = []
    start = 0
    for i in range(1, len(paragraph) + 1):
        if i == len(paragraph) or dialogue[i] != dialogue[start]:
            text = paragraph[start:i]
            if text.strip():
                out.append(("dialogue" if dialogue[start] else "narration", text))
            elif out:
                out[-1] = (out[-1][0], out[-1][1] + text)
            start = i
    return out


def sentences(text: str) -> list[str]:
    """Split after . ! ? (and a closing quote) followed by a space, except after a title."""
    parts, start = [], 0
    for m in re.finditer(r"[.!?][\"”']?\s+", text):
        head = text[start : m.end()].rstrip()
        if any(head.endswith(a) for a in ABBREVIATIONS):
            continue
        parts.append(text[start : m.end()])
        start = m.end()
    if start < len(text):
        parts.append(text[start:])
    return [p for p in parts if p.strip()]


def merge(rows: list[str], limit: int) -> list[str]:
    out: list[str] = []
    for row in rows:
        if out and len((out[-1] + row).encode()) <= limit:
            out[-1] += row
        else:
            out.append(row)
    return out


def engine_text_today(text: str) -> str:
    # Voice's English reading normaliser leaves "MM." and quotation marks as they are.
    return text.strip()


def engine_text_smoothed(text: str) -> str:
    t = text
    for a, b in (("MM. ", "Messieurs "), ("Mme. ", "Madame "), ("Mlle. ", "Mademoiselle "), ("M. ", "Monsieur ")):
        t = t.replace(a, b)
    t = t.replace("——", "…").replace("—", ", ")
    for q in '"“”':
        t = t.replace(q, "")
    t = re.sub(r"\s+,", ",", t)
    t = re.sub(r",\s*,", ",", t)
    # Keep a trailing comma ("No," she said): it carries the rising, unfinished tone.
    return " ".join(t.split()).lstrip(" ,").rstrip()


def pause_smoothed(paragraph: str, same_paragraph: bool, last: bool) -> int:
    if last:
        return 0
    if same_paragraph:
        return 180  # speech and its "said Jammes" belong together
    if paragraph.rstrip().endswith(":"):
        return 400  # "she whispered:" leads into the line
    return 650  # a new paragraph


# Reporting-clause words -> a delivery style, most specific first. The styles are the
# ones the narrator's voice (Expresso ex01) is recorded in; "fearful" and "sad" are not.
DELIVERY = [
    (r"\bwhisper", "whisper"),
    (r"\b(very loudly|loudly|shout|call(ed)? out)", "projected"),
    (r"\b(quaver|trembl|falter|stammer)", "confused"),
    (r"\b(sigh|murmur|softly)", "calm"),
    (r"\b(cried|cry|exclaim|gasp|blurt)", "fast"),
]


def reporting_clauses(paragraphs: list[str], p_index: int, runs: list[tuple[str, str]], r_index: int) -> list[str]:
    """Narration that may report a quoted line, nearest first: the sentence after it in its
    paragraph, a previous paragraph ending in a colon ("she whispered:"), and the sentence
    before it in its paragraph ("cried Meg, ... skirt. \"Whatever you do...\"")."""
    out = []
    after = next((t for k, t in runs[r_index + 1 :] if k == "narration"), None)
    if after and sentences(after):
        out.append(sentences(after)[0])
    if p_index > 0 and paragraphs[p_index - 1].rstrip().endswith(":"):
        out.append(sentences(paragraphs[p_index - 1])[-1])
    before = next((t for k, t in reversed(runs[:r_index]) if k == "narration"), None)
    if before and sentences(before):
        out.append(sentences(before)[-1])
    return out


def delivery(clauses: list[str]) -> str | None:
    """The style named by the first clause that names one."""
    for clause in clauses:
        for pattern, style in DELIVERY:
            if re.search(pattern, clause, re.IGNORECASE):
                return style
    return None


def build(name: str, passage: dict) -> list[dict]:
    takes = []
    paragraphs = passage["paragraphs"]
    for p_index, paragraph in enumerate(paragraphs):
        runs = spans(paragraph)
        cut = []
        for r_index, (kind, text) in enumerate(runs):
            style = None
            if name == "delivery" and kind == "dialogue":
                style = delivery(reporting_clauses(paragraphs, p_index, runs, r_index))
            if name == "today":
                cut += [(kind, t, None) for t in merge(sentences(text), TODAY_MAX_BYTES)]
            elif name in ("smoothed", "delivery"):
                cut += [(kind, t, style) for t in merge(sentences(text), SMOOTHED_MAX_BYTES)]
            else:
                raise SystemExit(f"unknown plan {name}")
        for c_index, (kind, text, style) in enumerate(cut):
            last_in_paragraph = c_index == len(cut) - 1
            last = last_in_paragraph and p_index == len(paragraphs) - 1
            if name == "today":
                engine_text = engine_text_today(text)
                pause = 0 if last else TODAY_PAUSE_MS
            else:
                engine_text = engine_text_smoothed(text)
                pause = pause_smoothed(paragraph, not last_in_paragraph, last)
            if not engine_text:
                continue
            take = {"paragraph": p_index, "kind": kind, "text": engine_text, "pause_after_ms": pause}
            if style:
                take["style"] = style
            takes.append(take)
    return takes


def plan(name: str, passages_file: Path = HERE / "passages.json") -> dict:
    book = json.loads(passages_file.read_text())
    return {
        "plan": name,
        "language": book["language"],
        "passages": {p["id"]: build(name, p) for p in book["passages"]},
    }


if __name__ == "__main__":
    import sys

    for name in sys.argv[1:] or ["today", "smoothed"]:
        p = plan(name)
        for pid, takes in p["passages"].items():
            print(f"== {name} / {pid}: {len(takes)} takes")
            for t in takes:
                print(f"  [{t['kind'][:4]} p{t['paragraph']:02d} +{t['pause_after_ms']}ms] {t['text']}")
