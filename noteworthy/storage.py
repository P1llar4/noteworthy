from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping, Protocol
from .domain import Node, Version, Block, Tag

def freeze(d):
    return MappingProxyType(dict(d))

@dataclass(frozen=True)
class State:
    generation: int
    nodes: Mapping[str, Node]
    versions: Mapping[str, Version]
    blocks: Mapping[str, Block]
    tags: Mapping[str, Tag]
    children: Mapping[str, tuple[str, ...]]
    history: Mapping[str, tuple[str, ...]]

class Store(Protocol):
    def load(self) -> State | None: ...
    def commit(self, state: State) -> None: ...

class MemoryStore:
    def __init__(self): self._state = None
    def load(self): return self._state
    def commit(self, state): self._state = state
