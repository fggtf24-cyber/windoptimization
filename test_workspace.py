import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import gameboost as g


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(g, "STATE", self.root / "state.json"))

    def test_partial_cleanup_preserves_full_mapping(self):
        for i, cat in enumerate(g.CATEGORIES):
            parts = g.clean_parts(cat)
            if not parts:
                continue
            self.assertEqual(list(dict.fromkeys(cat[1])), [p for part in parts for p in part[1]])
            for j, part in enumerate(parts):
                self.assertEqual(g.clean_selection({str(i):[j]}, True)[0][1], part[1])
            with self.assertRaises(ValueError):
                g.clean_selection({str(i):[-1]}, True)

    def test_discord_and_firefox(self):
        for name, publisher, count in (("Discord","Discord Inc.",3),("Mozilla Firefox","Mozilla",1)):
            part=g.app_cache(dict(name=name,publisher=publisher,path=str(self.root)))
            self.assertEqual(len(part[1]),count)
            self.assertTrue(all(name.split()[-1].lower() in p.lower() for p in part[1]))

    def test_explicit_confirmation(self):
        for i, cat in enumerate(g.CATEGORIES):
            if cat[0] in g.RISKY:
                with self.assertRaises(ValueError):
                    g.clean_selection({str(i):"all"},False)
                self.assertNotIn(cat,g.clean_selection(None,False))

    def test_legacy_startup(self):
        g.STATE.write_text(json.dumps({"tray_on":True}))
        self.assertTrue(g.load()["startup"])
        g.STATE.write_text(json.dumps({"tray_on":True,"startup":False}))
        self.assertFalse(g.load()["startup"])
        self.assertTrue(g.wanted(g.load()))

    def test_history(self):
        g.remember("cleanup",size=5)
        g.remember("recycle",path="sample")
        self.assertEqual([x["kind"] for x in g.history_rows()],["recycle","cleanup"])
        g.Api().history_clear()
        self.assertEqual(g.history_rows(),[])

    def test_incremental_versions(self):
        folder=self.root/"app-2.0"
        folder.mkdir()
        path=folder/"Example.exe"
        path.write_bytes(b"test")
        cache={}
        state=dict(cancel=False,dirs=0,denied=0)
        reads=[]
        def info(p):
            reads.append(p)
            return dict(ProductName="Example",ProductVersion="2.0")
        def scan():
            return g.old_versions.inventory([str(self.root)], info, state, {},cache=cache)
        self.assertEqual(scan(),scan())
        self.assertEqual(len(reads),1)
        path.write_bytes(b"new test")
        self.assertEqual(len(scan()),1)
        self.assertEqual(len(reads),2)
        path.unlink()
        self.assertEqual(scan(),[])

    def test_family(self):
        self.assertEqual(g.old_versions.key("Яйцегейт 1.0"),g.old_versions.key("YaytseGate 1.2"))
        self.assertEqual(g.old_versions.key("Яйцерез"),g.old_versions.key("Yaytserez"))

