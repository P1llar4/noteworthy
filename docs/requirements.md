# Requirement traceability

| Requirement | Implementation |
|---|---|
| Create, rename, move, delete mixed nested nodes | Engine node operations and children mapping |
| Immutable save history and restore | Version, block revision IDs, save, restore_version |
| Free-form tags | Tag, attach_tag, remove_tag, search_by_tag |
| Ranked title/body search | Index, tokens, SearchResult |
| Moves preserve tags, history, search | Stable note IDs and unchanged postings |
| Near-constant-time lookup | Dictionary inverted indexes; output-dependent retrieval |
| Swappable index and version storage | Store protocol with memory and SQLite adapters; index_type injection; separate version-store interface is a future refinement |
| Avoid body cloning | Shared immutable block revision references |
| Unit-testability | Injected clock, IDs, store and index |
| New block types without Note changes | Block protocol and codec registry |
| No partial index during rebuild | Immutable published state/index pair and mutation replay |

## Deliberate deviations from initial design sketch

This implementation consolidates service and repository boundaries into a facade and transactional state store. It does not yet expose independent NoteService, VersionService or VersionStore classes. Ranking is currently fixed in Index.search rather than a separate strategy object. The brief is treated as authoritative where mentor guidance conflicts: unchanged saves append lightweight versions.

No claim is made of production throughput, power-loss testing, or full independent adapter contracts. CI configuration is supplied; a hosted CI result is separate from local test results.
