---
status: accepted
date: 2026-11-14
---

# Permissive licences preferred; restricted models allowed while non-commercial

Strict MIT for both code and weights would leave only an unmaintained voice engine. The project is not commercial for now, so models under permissive licences (MIT, Apache-2.0, CC-BY) are preferred, and a restricted model (non-commercial, revenue-capped, use-restricted) may be used when it is clearly better. If the project gains traction, the choice then is to switch models or pay for a licence.

## Consequences

- Every pack manifest records the licence, whether it blocks commercial use, and the permissive model that would replace it.
- Because audio is keyed by engine, switching models later re-renders through the normal path and needs no migration.
