import unittest
from threading import Event, Thread
from noteworthy import Engine, ParagraphBlock, DomainError, RevisionConflict, MemoryStore, ROOT
from noteworthy.search import Index

class Tests(unittest.TestCase):
    def setUp(self):
        counter=iter(map(str,range(10000)))
        self.app=Engine(id_generator=lambda:next(counter),clock=lambda:"fixed")
        self.folder=self.app.create_notebook("A")
        self.note=self.app.create_note("Linux",[ParagraphBlock("a","shell"),ParagraphBlock("b","commands")],self.folder.id)

    def test_history_shares_blocks(self):
        a=self.app
        old=a.versions(self.note.id)[0]
        new=a.save(self.note.id,[ParagraphBlock("a","shell"),ParagraphBlock("b","python")])
        self.assertEqual(old.blocks[0],new.blocks[0])
        self.assertNotEqual(old.blocks[1],new.blocks[1])
        self.assertEqual(len(a.versions(self.note.id)),2)
        a.save(self.note.id,a.content(self.note.id))
        self.assertEqual(len(a.versions(self.note.id)),3)
        a.restore_version(self.note.id,old.id)
        self.assertEqual(a.content(self.note.id)[1].text,"commands")

    def test_index_and_move(self):
        a=self.app; nid=self.note.id
        a.attach_tag(nid," Linux ")
        a.attach_tag(nid,"linux")
        a.move(nid,ROOT)
        self.assertEqual(a.search_by_tag("LINUX")[0].note_id,nid)
        self.assertEqual(a.search("linux")[0].note_id,nid)
        a.save(nid,[ParagraphBlock("a","new text")])
        self.assertFalse(a.search("shell"))
        self.assertEqual(a.search("new")[0].note_id,nid)
        a.rename(nid,"Python")
        self.assertFalse(a.search("linux"))
        self.assertEqual(a.search("python")[0].note_id,nid)

    def test_cycle(self):
        child=self.app.create_notebook("B",self.folder.id)
        with self.assertRaises(DomainError): self.app.move(self.folder.id,child.id)

    def test_trash(self):
        a=self.app; nid=self.note.id
        a.attach_tag(nid,"x")
        a.delete(self.folder.id)
        self.assertFalse(a.search("linux"))
        self.assertFalse(a.search_by_tag("x"))
        a.restore_deleted(self.folder.id)
        self.assertTrue(a.search("linux"))
        self.assertTrue(a.search_by_tag("x"))
        a.delete(nid); a.purge(nid)
        self.assertNotIn(nid,a.snapshot()[0].nodes)

    def test_independent_trash(self):
        a=self.app; nid=self.note.id
        a.delete(nid); a.delete(self.folder.id)
        a.restore_deleted(self.folder.id)
        self.assertFalse(a.search("linux"))
        a.restore_deleted(nid)
        self.assertTrue(a.search("linux"))

    def test_conflict(self):
        a=self.app; nid=self.note.id
        a.attach_tag(nid,"new")
        with self.assertRaises(RevisionConflict): a.save(nid,[],expected_revision=0)

    def test_rebuild_replays_writes(self):
        started=Event(); proceed=Event()
        class SlowIndex(Index):
            @classmethod
            def build(cls,state):
                if state.generation:
                    started.set()
                    if not proceed.wait(3): raise RuntimeError("timeout")
                return super().build(state)
        a=Engine(index_type=SlowIndex); n=a.create_note("old")
        errors=[]
        def rebuild():
            try: a.rebuild_index()
            except Exception as e: errors.append(e)
        thread=Thread(target=rebuild); thread.start()
        try:
            self.assertTrue(started.wait(3))
            a.rename(n.id,"new")
            self.assertTrue(a.search("new"))
        finally:
            proceed.set(); thread.join(4)
        self.assertFalse(thread.is_alive()); self.assertFalse(errors)
        self.assertTrue(a.search("new")); self.assertFalse(a.search("old"))

    def test_rollback(self):
        class FailingStore(MemoryStore):
            fail=False
            def commit(self,s):
                if self.fail: raise OSError("disk full")
                super().commit(s)
        store=FailingStore(); a=Engine(store=store)
        n=a.create_note("old"); store.fail=True
        with self.assertRaises(OSError): a.rename(n.id,"new")
        self.assertTrue(a.search("old")); self.assertFalse(a.search("new"))
        self.assertEqual(len(a.versions(n.id)),1)

    def test_new_block(self):
        from dataclasses import dataclass
        @dataclass(frozen=True)
        class TableBlock:
            id:str
            cells:tuple
            def searchable_text(self): return " ".join(self.cells)
        a=self.app
        n=a.create_note("table",[TableBlock("t",("alpha","beta"))])
        self.assertEqual(a.search("beta")[0].note_id,n.id)

if __name__=="__main__": unittest.main()
