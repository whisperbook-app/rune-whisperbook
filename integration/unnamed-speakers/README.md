# Unnamed speakers: measurements of 2026-11-29

Counts behind `docs/plan/2026-11-29-unnamed-speakers-plan.md` ("Findings"). Each script reads
whisperbook-speaker-model's `work/examples/pdnc-*.jsonl` (v3's training windows) and
`data/pdnc/data/<Book>/character_info.csv`; nothing here is committed data.

    python3 -I measure_descriptions.py [--samples N]   # off-roster speakers with a description in the window
    python3 -I measure_tags.py                         # name-blind "said the X" tags, judged by PDNC aliases
    python3 -I measure_one_gender.py [--samples N]     # the rejected "only one of that gender" rule

`--samples` prints book excerpts to the terminal for spot-checking; do not commit that output.
