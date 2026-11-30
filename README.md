# Noteworthy

An offline, single-user Python note-taking engine built from a low-level system design exercise. It demonstrates domain modeling, immutable history, inverted indexes, repository abstraction, and concurrent snapshot publication.

## Run

Python 3.10+; no runtime dependencies.

```sh
python -m noteworthy
python -m unittest discover -s tests -v
```

## Example

```python
from noteworthy import Engine, ParagraphBlock, SQLiteStore

store = SQLiteStore("notes.db")
app = Engine(store=store)
folder = app.create_notebook("Learning")
note = app.create_note("Linux", [ParagraphBlock("intro", "Shell permissions")], folder.id)
app.attach_tag(note.id, "security")
app.save(note.id, [ParagraphBlock("intro", "Shell permissions and chmod")])
print(app.search("chmod"))
app.restore_version(note.id, app.versions(note.id)[0].id)
store.close()
```

Use Engine() for an ephemeral in-memory instance. SQLiteStore persists committed domain data and rebuilds derived indexes on startup.

## Implemented features

- Nested notes and notebooks; stable IDs and cycle rejection.
- Typed paragraph, checklist and code blocks; custom blocks via a protocol and codec registry.
- Immutable linear version history with shared block references and restoration.
- Normalized free-form tags and ranked full-text search.
- Recoverable subtree deletion and permanent purge.
- In-memory and SQLite storage adapters.
- Serialized writes, optimistic revision checks, consistent read snapshots and journaled background index replacement.
- Deterministic unit tests and GitHub Actions workflow.

## Architecture

See [design and API reference](docs/architecture.md) and [requirement traceability](docs/requirements.md).

## Status and limitations

Educational reference implementation, not a production-ready end-user app. No UI, network server, sync, encryption or attachment storage. One Engine instance per database. Custom block types must be deeply immutable and registered with an explicit codec for SQLite. Snapshots shallow-copy mapping containers; very large collections require persistent maps or more granular indexing to reduce write overhead. Purge removes note/version records but intentionally defers orphan block reclamation. No latency benchmarks or power-loss fault tests have been completed. No open-source license has been selected.
