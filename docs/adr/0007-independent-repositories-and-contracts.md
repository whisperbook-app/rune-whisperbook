---
status: accepted
date: 2026-11-14
supersedes: shared-core assumptions in 0001 and 0003, output-generation key policy in 0003
---

# Independent implementations share contracts only

Document, Cast, Voice, Conductor, Android and Companion are separate repositories with separate dependencies, tests and releases. Contracts is a seventh repository containing language-neutral schemas, semantics and fixtures. The current workspace holds architecture and integration evidence. Rust remains the default processor language; Android uses Kotlin and native platform services.

Processing modules cannot import sibling implementations. Android and Companion compose independently published interfaces. Generated DTOs are allowed; project-authored runtime/store/scheduler/transport logic is not shared. This duplication is intentional: an interface should be testable without installing another implementation.

JSON Schema 2020-12 and RFC 8785 provide typed, inspectable metadata and stable canonical bytes. Binary artifacts travel separately. Transport adapters can change without changing artifact identity. CLI and C ABI cover the initial local hosts; HTTPS durable jobs cover the companion. A generic workflow engine is deferred because the conductor's explicit dependency graph is sufficient.

Workers have explicit semantic inputs but need not be pure or deterministic. Capture performs external I/O. Models can be warm, cached or stochastic. A derivation identifies requested work; actual artifacts identify bytes. The conductor chooses among valid takes and owns accepted identities/corrections. Exact output-affecting adapter/model dependencies are pinned; display-only/global provenance is excluded from per-utterance synthesis identity.

Alternative considered: one shared Rust core with common database and inference wrappers. It reduces early duplicated code but makes replacement and offload depend on the whole core. Alternative considered: a network service for every stage. It adds deployment and latency costs on a phone without improving ownership boundaries. Independent repositories and in-process native interfaces preserve isolation without requiring network hops.

Conformance data is common. Each repository owns executable tests. The integration workspace proves compatibility using actual released interfaces and records exact development source/binary digests until published releases exist.
