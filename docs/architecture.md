# Architecture and API

## Scope and assumptions

Offline, one user, thousands of notes. No UI, networking, attachments, cross-device synchronization or collaborative editing. Permanent root, duplicate names, flat normalized tags, no explicit depth or capacity limit. Every successful save creates a version including unchanged saves, as required by the original brief. Title and body are versioned; tags and parent location are current metadata. Trash is retained until explicit purge.

## Domain and relationships

```mermaid
classDiagram
Node <|-- Note
Node <|-- Notebook
Notebook "1" o-- "*" Node : children
Note --> Version : current
Note --> Tag : tags
Version --> Block : immutable revision references
Block <|.. ParagraphBlock
Block <|.. ChecklistBlock
Block <|.. CodeBlock
Engine --> Store
Store <|.. MemoryStore
Store <|.. SQLiteStore
Engine --> Index
SQLiteStore --> BlockCodec
```

The parent-to-children mapping is derived from parent IDs and updated with the node state. Iterative depth-first traversal yields both notebooks and notes. Moves validate the destination ancestor chain; the root cannot be mutated. Notes, versions and index postings refer to stable IDs rather than paths.

The facade Engine consolidates the proposed NoteService, NotebookService, VersionService, TagService, TrashService and SearchService for this compact implementation. State.history represents VersionHistory; the immutable tuple of version IDs is ordered per note. The storage contract accepts one complete logical State transaction; SQLite splits it into typed records and writes changed rows only.

## Public API

| Operation | Signature |
|---|---|
| Create notebook | create_notebook(name, parent_id=ROOT) |
| Create note | create_note(title, body=(), parent_id=ROOT) |
| Read | get(nid), content(nid), walk(nid=ROOT), snapshot() |
| Rename | rename(nid, name, expected_revision=None) |
| Save | save(nid, body, expected_revision=None, title=None) |
| Move | move(nid, destination, expected_revision=None) |
| History | versions(nid), restore_version(nid, vid, expected_revision=None) |
| Tags | attach_tag(nid, name, expected_revision=None), remove_tag(nid, name, expected_revision=None) |
| Search | search(query, limit=50), search_by_tag(name) |
| Trash | delete(nid, expected_revision=None), list_deleted(), restore_deleted(nid), purge(nid) |
| Re-index | rebuild_index() |

Domain errors reject invalid parents, cycles, root mutations, duplicate block IDs and conflicting revisions. Callers must supply expected_revision to enforce optimistic conflict detection. Node and version results are immutable.

## Save sequence

```mermaid
sequenceDiagram
participant C as Caller
participant E as Engine
participant S as Store
participant I as Index
C->>E: save(note, blocks, expected_revision)
E->>E: acquire writer lock and validate revision
E->>E: reuse unchanged block refs; append version
E->>I: prepare updated index
E->>S: commit new state
S-->>E: success
E->>E: publish state/index pair
E-->>C: new version
```

If preparation or commit fails, the old published snapshot remains available. SQLite transactions persist changed records atomically. On restart, the index is rebuilt from durable domain data.

## History

V1 = [A1, B1, C1], V2 = [A1, B2, C1], V3 = [A1, B2, C2]. Only changed block revisions are written. Restoration creates V4 referring to a chosen historical body, with parent V3 and restored_from identifying the source version. The old history remains immutable.

## Search

Title and body inverted indexes map exact casefolded tokens to note IDs and term frequencies. A tag index maps normalized names to note IDs. A reverse index identifies previous postings. Query tokens are OR-matched; score = 3 * title frequency + body frequency. Stable note ID breaks ties. Search does not scan notes. Tags do not influence text ranking.

## Re-index

Capture a state generation and activate a mutation journal under the writer lock. Build replacement index without the writer lock. Normal writes continue to update the published index and journal changed IDs. Reacquire the lock, replay journal entries, publish the new index paired with current state, and clear the journal. Existing readers retain their old immutable snapshots. One rebuild at a time.

## Lifecycle

```mermaid
stateDiagram-v2
[*] --> Active: create
Active --> Active: save / rename / move / restore version
Active --> Trashed: delete
Trashed --> Active: restore
Trashed --> [*]: purge
```

Subtree deletion records a common trash root ID. Independently trashed descendants stay deleted on restoration. Restoring a trash root with no active original parent falls back to root. Purged IDs are not reused. Active search entries never point to trashed notes.

## Complexity and trade-offs

Expected O(1) token/tag dictionary lookup, O(P) posting traversal, O(C log C) candidate sorting, O(k) tag result materialization before sorting (stable result ordering adds O(k log k)), O(H) ancestor cycle check, O(N) traversal over N nodes. Initial index build processes indexed text and postings; repeated posting bucket copying can increase build cost for frequent terms. Copy-on-write mapping copies also add O(collection size) write overhead. Block bodies are structurally shared; version-reference tuples add O(block count) metadata per save. SQLite compares existing records and writes changed rows only, with comparison overhead proportional to state size. Rebuild needs temporary memory and retains journal snapshots until publication. These are intentional prototype trade-offs, not benchmarked performance guarantees.

## Testing and extension

Inject store, index implementation, clock and ID generator. Custom immutable blocks implement searchable_text and register codecs for durable storage. The tests cover moves, version sharing, rollback, concurrent re-indexing, SQLite restart and codec extension. Future work: persistent map structures, bounded journal, pluggable ranking, finer storage interfaces, orphan block reclamation and benchmarks.
