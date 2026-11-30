import tempfile
import unittest
from pathlib import Path
from dataclasses import dataclass
from noteworthy import Engine, SQLiteStore, ParagraphBlock, ChecklistBlock, BlockCodec

class SQLiteTests(unittest.TestCase):
    def test_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"notes.db"
            store=SQLiteStore(path); app=Engine(store)
            n=app.create_note("Linux",[ChecklistBlock("a",(("Learn",True),))])
            app.attach_tag(n.id,"Study")
            app.save(n.id,[ParagraphBlock("b","Python")])
            store.close()
            store=SQLiteStore(path); app=Engine(store)
            try:
                self.assertEqual(app.search("python")[0].note_id,n.id)
                self.assertEqual(app.search_by_tag("study")[0].note_id,n.id)
                self.assertEqual(len(app.versions(n.id)),2)
                app.restore_version(n.id,app.versions(n.id)[0].id)
                self.assertEqual(app.content(n.id)[0].items,(("Learn",True),))
            finally: store.close()

    def test_codec_extension(self):
        @dataclass(frozen=True)
        class TableBlock:
            id:str
            cells:tuple
            def searchable_text(self): return " ".join(self.cells)
        codec=BlockCodec()
        codec.register(TableBlock,decode=lambda p:TableBlock(p["id"],tuple(p["cells"])))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"notes.db"
            store=SQLiteStore(path,codec); a=Engine(store)
            n=a.create_note("Table",[TableBlock("t",("alpha","beta"))])
            store.close()
            store=SQLiteStore(path,codec); a=Engine(store)
            try: self.assertEqual(a.search("beta")[0].note_id,n.id)
            finally: store.close()
