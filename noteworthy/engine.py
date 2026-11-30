from dataclasses import replace
from datetime import datetime, timezone
from threading import RLock, Lock
from uuid import uuid4
from .domain import Note, Notebook, Version, Tag, DomainError, RevisionConflict
from .storage import State, MemoryStore, freeze
from .search import Index

ROOT = "root"

class Engine:
    """Synchronous application facade. Readers capture a consistent snapshot."""
    def __init__(self, store=None, clock=None, id_generator=None, index_type=Index):
        self.store = store if store is not None else MemoryStore()
        self.clock = clock or (lambda: datetime.now(timezone.utc).isoformat())
        self.new_id = id_generator or (lambda: str(uuid4()))
        self._lock = RLock()
        self._rebuild_lock = Lock()
        self._journal = None
        self.index_type = index_type
        state = self.store.load()
        if state is None:
            state = State(0,freeze({ROOT:Notebook(ROOT,"Root",None)}),
                          *(freeze({}) for _ in range(5)))
            self.store.commit(state)
        self._published = (state,index_type.build(state))

    def snapshot(self):
        with self._lock: return self._published

    def _state(self): return self._published[0]

    def _commit(self, *, nodes=None, versions=None, blocks=None, tags=None,
                children=None, history=None, changed=()):
        old, index = self._published
        values = {k: freeze(v) for k,v in locals().copy().items()
                  if k in ("nodes","versions","blocks","tags","children","history") and v is not None}
        state = replace(old,generation=old.generation+1,**values)
        ids = frozenset(changed)
        replacement = index.update(state,ids) if ids else index
        self.store.commit(state)
        self._published = (state,replacement)
        if self._journal is not None: self._journal.append((state,ids))
        return state

    def _active(self,nid,kind=None):
        n = self._state().nodes.get(nid)
        if n is None or n.trash_id is not None or (kind and not isinstance(n,kind)):
            raise DomainError("missing, deleted or wrong node type")
        return n

    def _expected(self,n,expected):
        if expected is not None and n.revision != expected: raise RevisionConflict(n.id)

    def _root_guard(self,nid):
        if nid == ROOT: raise DomainError("root is immutable")

    @staticmethod
    def _relocate(children,nid,old,new):
        if old is not None:
            children[old] = tuple(x for x in children.get(old,()) if x != nid)
        if new is not None:
            children[new] = (*children.get(new,()),nid)

    def _version(self,nid,title,body,previous=None,restored_from=None):
        s=self._state()
        blocks=dict(s.blocks); refs=[]
        previous_blocks={s.blocks[r].id:r for r in previous.blocks} if previous else {}
        seen=set()
        for block in body:
            if block.id in seen: raise DomainError("duplicate block ID")
            seen.add(block.id)
            ref=previous_blocks.get(block.id)
            if ref is None or blocks[ref] != block:
                ref=self.new_id(); blocks[ref]=block
            refs.append(ref)
        v=Version(self.new_id(),nid,title,tuple(refs),self.clock(),
                  previous.id if previous else None,restored_from)
        return v,blocks

    def create_notebook(self,name,parent_id=ROOT):
        with self._lock:
            self._active(parent_id,Notebook)
            s=self._state(); n=Notebook(self.new_id(),name,parent_id)
            nodes=dict(s.nodes); nodes[n.id]=n
            children=dict(s.children); self._relocate(children,n.id,None,parent_id)
            self._commit(nodes=nodes,children=children)
            return n

    def create_note(self,title,body=(),parent_id=ROOT):
        with self._lock:
            self._active(parent_id,Notebook)
            s=self._state(); nid=self.new_id()
            v,blocks=self._version(nid,title,body)
            n=Note(nid,title,parent_id,version_id=v.id)
            nodes=dict(s.nodes); nodes[nid]=n
            versions=dict(s.versions); versions[v.id]=v
            history=dict(s.history); history[nid]=(v.id,)
            children=dict(s.children); self._relocate(children,nid,None,parent_id)
            self._commit(nodes=nodes,versions=versions,blocks=blocks,history=history,
                         children=children,changed=(nid,))
            return n

    def get(self,nid):
        s,_=self.snapshot(); return s.nodes[nid]

    def walk(self,nid=ROOT):
        s,_=self.snapshot()
        if s.nodes[nid].trash_id is not None: raise DomainError("deleted")
        stack=[nid]
        while stack:
            key=stack.pop(); n=s.nodes[key]
            if n.trash_id is None:
                yield n
                stack.extend(reversed(s.children.get(key,())))

    def content(self,nid):
        s,_=self.snapshot(); n=s.nodes[nid]
        return tuple(s.blocks[r] for r in s.versions[n.version_id].blocks)

    def versions(self,nid):
        s,_=self.snapshot()
        return tuple(s.versions[r] for r in s.history[nid])

    def _append(self,n,v,blocks):
        s=self._state()
        nodes=dict(s.nodes); nodes[n.id]=replace(n,name=v.title,version_id=v.id,revision=n.revision+1)
        versions=dict(s.versions); versions[v.id]=v
        history=dict(s.history); history[n.id]=(*history[n.id],v.id)
        self._commit(nodes=nodes,versions=versions,blocks=blocks,history=history,changed=(n.id,))
        return v

    def save(self,nid,body,expected_revision=None,title=None):
        with self._lock:
            n=self._active(nid,Note); self._expected(n,expected_revision)
            v,blocks=self._version(nid,n.name if title is None else title,body,
                                   self._state().versions[n.version_id])
            return self._append(n,v,blocks)

    def rename(self,nid,name,expected_revision=None):
        with self._lock:
            self._root_guard(nid); n=self._active(nid); self._expected(n,expected_revision)
            if isinstance(n,Note):
                self.save(nid,self.content(nid),expected_revision,name)
                return self.get(nid)
            nodes=dict(self._state().nodes); nodes[nid]=replace(n,name=name,revision=n.revision+1)
            self._commit(nodes=nodes); return nodes[nid]

    def restore_version(self,nid,vid,expected_revision=None):
        with self._lock:
            n=self._active(nid,Note); self._expected(n,expected_revision)
            s=self._state(); old=s.versions.get(vid)
            if old is None or old.note_id != nid: raise DomainError("invalid version")
            v=Version(self.new_id(),nid,old.title,old.blocks,self.clock(),n.version_id,vid)
            return self._append(n,v,s.blocks)

    def move(self,nid,destination,expected_revision=None):
        with self._lock:
            self._root_guard(nid); n=self._active(nid); self._expected(n,expected_revision)
            p=self._active(destination,Notebook)
            while p is not None:
                if p.id == nid: raise DomainError("cycle")
                p=self._state().nodes.get(p.parent_id)
            if n.parent_id == destination: return n
            s=self._state(); nodes=dict(s.nodes); children=dict(s.children)
            nodes[nid]=replace(n,parent_id=destination,revision=n.revision+1)
            self._relocate(children,nid,n.parent_id,destination)
            self._commit(nodes=nodes,children=children)
            return nodes[nid]

    def attach_tag(self,nid,name,expected_revision=None):
        with self._lock:
            n=self._active(nid,Note); self._expected(n,expected_revision)
            key=name.strip().casefold()
            if not key: raise DomainError("empty tag")
            s=self._state(); tags=dict(s.tags)
            if key in n.tags: return tags[key]
            tags.setdefault(key,Tag(key,name.strip()))
            nodes=dict(s.nodes); nodes[nid]=replace(n,tags=n.tags|{key},revision=n.revision+1)
            self._commit(nodes=nodes,tags=tags,changed=(nid,))
            return tags[key]

    def remove_tag(self,nid,name,expected_revision=None):
        with self._lock:
            n=self._active(nid,Note); self._expected(n,expected_revision)
            key=name.strip().casefold()
            if key not in n.tags: return
            s=self._state(); nodes=dict(s.nodes); tags=dict(s.tags)
            nodes[nid]=replace(n,tags=n.tags-{key},revision=n.revision+1)
            if not any(isinstance(x,Note) and key in x.tags for x in nodes.values()):
                tags.pop(key,None)
            self._commit(nodes=nodes,tags=tags,changed=(nid,))

    def delete(self,nid,expected_revision=None):
        with self._lock:
            self._root_guard(nid); n=self._active(nid); self._expected(n,expected_revision)
            s=self._state(); nodes=dict(s.nodes); ids=[]
            for item in self.walk(nid):
                nodes[item.id]=replace(item,trash_id=nid,revision=item.revision+1)
                ids.append(item.id)
            self._commit(nodes=nodes,changed=ids)

    def restore_deleted(self,nid):
        with self._lock:
            s=self._state(); n=s.nodes.get(nid)
            if n is None or n.trash_id != nid: raise DomainError("not a trash root")
            nodes=dict(s.nodes); children=dict(s.children); ids=[]
            parent=nodes.get(n.parent_id)
            if not isinstance(parent,Notebook) or parent.trash_id is not None:
                self._relocate(children,nid,n.parent_id,ROOT)
                nodes[nid]=replace(n,parent_id=ROOT)
            for key,item in tuple(nodes.items()):
                if item.trash_id == nid:
                    nodes[key]=replace(item,trash_id=None,revision=item.revision+1)
                    ids.append(key)
            self._commit(nodes=nodes,children=children,changed=ids)
            return nodes[nid]

    def list_deleted(self):
        s,_=self.snapshot()
        return tuple(n for n in s.nodes.values() if n.trash_id == n.id)

    def purge(self,nid):
        with self._lock:
            s=self._state(); n=s.nodes.get(nid)
            if n is None or n.trash_id != nid: raise DomainError("not a trash root")
            ids={k for k,x in s.nodes.items() if x.trash_id==nid}
            nodes=dict(s.nodes); children=dict(s.children); versions=dict(s.versions)
            history=dict(s.history); tags=dict(s.tags)
            for key in ids:
                item=nodes.pop(key)
                self._relocate(children,key,item.parent_id,None)
                for child in children.pop(key,()):
                    if child not in ids and child in nodes:
                        nodes[child]=replace(nodes[child],parent_id=ROOT)
                        self._relocate(children,child,None,ROOT)
                for vid in history.pop(key,()): versions.pop(vid)
            used={t for item in nodes.values() if isinstance(item,Note) for t in item.tags}
            tags={k:v for k,v in tags.items() if k in used}
            self._commit(nodes=nodes,children=children,versions=versions,history=history,tags=tags)

    def search(self,query,limit=50):
        s,index=self.snapshot(); return index.search(s,query,limit)

    def search_by_tag(self,name):
        s,index=self.snapshot(); return index.by_tag(s,name.strip().casefold())

    def rebuild_index(self):
        with self._rebuild_lock:
            with self._lock:
                base=self._state(); self._journal=[]
            try:
                replacement=self.index_type.build(base)
                with self._lock:
                    for state,ids in self._journal:
                        if ids: replacement=replacement.update(state,ids)
                    self._published=(self._state(),replacement)
            finally:
                with self._lock: self._journal=None
