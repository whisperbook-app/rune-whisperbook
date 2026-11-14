---
status: accepted
date: 2026-11-14
---

# The conductor is a pure planner and a runner

The stages are simple; the difficult behaviour is deciding what to render, in what order, where, under which battery and heat limits, what to ask the listener and what to delete. All of that is put in one pure function, the planner, which takes the current situation and returns ordered work, questions to raise and results that may be released. A runner carries the plan out and asks for a new one whenever something changes. This makes every policy a table of test cases that needs no device.

## Considered options

- **Six separate parts** (correction log, effective view, planner, scheduler, dispatcher, collector). Small pieces, but six interfaces to keep in step, most of them thin, with policy spread across them.
- **One module, split later.** Least design up front, but the place most likely to hold defects would have no testable interface.

## Consequences

- The runner must never make a choice; any decision it needs is a missing case in the planner.
- Planning has to work over a window and on what changed, because re-planning a whole long book on every change is too slow.
- The situation handed to the planner, including an index of what the store holds, must be cheap to assemble.
