"""Transactional single-process SQLite adapter with explicit block codecs."""
import json
import sqlite3
from dataclasses import asdict
from .domain import Note, Notebook, Version, Tag, ParagraphBlock, ChecklistBlock, CodeBlock
from .storage import State, freeze

class BlockCodec:
    def __init__(self):
        self._types={}
        for cls in (ParagraphBlock,ChecklistBlock,CodeBlock):
            self.register(cls)
    def register(self,cls,name=None,encode=asdict,decode=None):
        key=name or cls.__name__
        self._types[key]=(cls,encode,decode or (lambda payload: cls(**payload)))
    def encode(self,block):
        for key,(cls,encode,_) in self._types.items():
            if type(block) is cls: return {"type":key,"data":encode(block)}
        raise ValueError("unregistered block type")
    def decode(self,value):
        return self._types[value["type"]][2](value["data"])

class SQLiteStore:
    """One engine/writer per database; commit is atomic and synchronous."""
    tables=("nodes","versions","blocks","tags","children","history")
    def __init__(self,path,codec=None):
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.codec=codec or BlockCodec()
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY, generation INTEGER NOT NULL)")
            self.db.execute("CREATE TABLE IF NOT EXISTS records (kind TEXT, key TEXT, payload TEXT NOT NULL, PRIMARY KEY(kind,key))")
        self._state=None

    def _encode(self,kind,value):
        if kind=="nodes":
            data=asdict(value)
            if isinstance(value,Note): data["tags"]=sorted(value.tags)
            value={"type":type(value).__name__,"data":data}
        elif kind=="blocks": value=self.codec.encode(value)
        elif kind in ("versions","tags"): value=asdict(value)
        return json.dumps(value,ensure_ascii=False,separators=(",",":"))

    def _decode(self,kind,payload):
        value=json.loads(payload)
        if kind=="nodes":
            data=value["data"]
            if value["type"]=="Note":
                data["tags"]=frozenset(data["tags"]); return Note(**data)
            return Notebook(**data)
        if kind=="blocks": return self.codec.decode(value)
        if kind=="versions":
            value["blocks"]=tuple(value["blocks"]); return Version(**value)
        if kind=="tags": return Tag(**value)
        return tuple(value)

    def load(self):
        generation=self.db.execute("SELECT generation FROM metadata WHERE id=1").fetchone()
        if generation is None: return None
        groups={k:{} for k in self.tables}
        for kind,key,payload in self.db.execute("SELECT kind,key,payload FROM records"):
            groups[kind][key]=self._decode(kind,payload)
        self._state=State(generation[0],**{k:freeze(v) for k,v in groups.items()})
        return self._state

    def commit(self,state):
        with self.db:
            for kind in self.tables:
                old=getattr(self._state,kind) if self._state is not None else {}
                new=getattr(state,kind)
                for key in old.keys()-new.keys():
                    self.db.execute("DELETE FROM records WHERE kind=? AND key=?",(kind,key))
                for key,value in new.items():
                    if key not in old or old[key]!=value:
                        self.db.execute("INSERT OR REPLACE INTO records VALUES (?,?,?)",
                                        (kind,key,self._encode(kind,value)))
            self.db.execute("INSERT OR REPLACE INTO metadata VALUES (1,?)",(state.generation,))
        self._state=state

    def close(self): self.db.close()
