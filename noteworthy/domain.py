from dataclasses import dataclass
from typing import Protocol

class Block(Protocol):
    id: str
    def searchable_text(self) -> str: ...

@dataclass(frozen=True)
class ParagraphBlock:
    id: str
    text: str
    def searchable_text(self): return self.text

@dataclass(frozen=True)
class ChecklistBlock:
    id: str
    items: tuple[tuple[str, bool], ...]
    def __post_init__(self):
        object.__setattr__(self, "items", tuple((str(t), bool(b)) for t,b in self.items))
    def searchable_text(self): return " ".join(t for t,_ in self.items)

@dataclass(frozen=True)
class CodeBlock:
    id: str
    source: str
    language: str = ""
    def searchable_text(self): return self.source

@dataclass(frozen=True)
class Node:
    id: str
    name: str
    parent_id: str | None
    revision: int = 0
    trash_id: str | None = None

@dataclass(frozen=True)
class Notebook(Node):
    pass

@dataclass(frozen=True)
class Note(Node):
    version_id: str = ""
    tags: frozenset[str] = frozenset()

@dataclass(frozen=True)
class Tag:
    key: str
    display: str

@dataclass(frozen=True)
class Version:
    id: str
    note_id: str
    title: str
    blocks: tuple[str, ...]
    timestamp: str
    parent_id: str | None = None
    restored_from: str | None = None

class DomainError(ValueError): pass
class RevisionConflict(DomainError): pass
