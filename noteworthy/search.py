from collections import Counter
from dataclasses import dataclass
import re
from .domain import Note
from .storage import freeze

def tokens(text):
    return re.findall(r"[^\W_]+", text.casefold())

def document(state, note_id):
    n = state.nodes.get(note_id)
    if not isinstance(n, Note) or n.trash_id is not None:
        return None
    v = state.versions[n.version_id]
    return (Counter(tokens(n.name)),
            Counter(tokens(" ".join(state.blocks[b].searchable_text() for b in v.blocks))),
            n.tags)

@dataclass(frozen=True)
class SearchResult:
    note_id: str
    title: str
    score: int
    revision: int

@dataclass(frozen=True)
class Index:
    title: object
    body: object
    tags: object
    reverse: object

    @classmethod
    def empty(cls): return cls(*(freeze({}) for _ in range(4)))

    def update(self, state, ids):
        title, body, tags, reverse = map(dict, (self.title,self.body,self.tags,self.reverse))
        for nid in ids:
            old = reverse.pop(nid, None)
            new = document(state, nid)
            if new is not None:
                reverse[nid] = (freeze(new[0]),freeze(new[1]),new[2])
            for i, mapping in enumerate((title, body, tags)):
                before = old[i] if old else {}
                after = new[i] if new else {}
                for term in before.keys() | after.keys() if i < 2 else set(before) | set(after):
                    bucket = dict(mapping.get(term, {}))
                    bucket.pop(nid, None)
                    if term in after:
                        bucket[nid] = after[term] if i < 2 else 1
                    if bucket: mapping[term] = freeze(bucket)
                    else: mapping.pop(term, None)
        return Index(*(freeze(x) for x in (title,body,tags,reverse)))

    @classmethod
    def build(cls,state):
        return cls.empty().update(state,state.nodes)

    def search(self,state,query,limit=50):
        if limit < 0: raise ValueError("negative limit")
        scores = Counter()
        for t in set(tokens(query)):
            for nid,tf in self.title.get(t,{}).items(): scores[nid] += 3*tf
            for nid,tf in self.body.get(t,{}).items(): scores[nid] += tf
        return tuple(SearchResult(n,state.nodes[n].name,s,state.nodes[n].revision)
                     for n,s in sorted(scores.items(),key=lambda p:(-p[1],p[0]))[:limit])

    def by_tag(self,state,key):
        return tuple(SearchResult(n,state.nodes[n].name,1,state.nodes[n].revision)
                     for n in sorted(self.tags.get(key,{})))
