import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import gameboost as g
import old_versions as v
import windows_apps as w
import move_paths as m


class FeatureTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(v.key("Яйцегейт"),v.key("Yaytsegate"))
        self.assertEqual(v.key("Яйцерез"),v.key("Yaitserez"))
        self.assertNotEqual(v.key("Яйцерез"),v.key("Яйцегейт"))
        self.assertGreater(v.version("1.10.2"),v.version("1.9.9"))
        self.assertFalse(v.version("3.0 beta"))

    def test_versions(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        for ver in ("1.2","1.10","1.4"):
            folder=root/("app-"+ver)
            (folder/"_internal").mkdir(parents=True)
            (folder/"Test.exe").write_bytes(b"fixture")
        (root/"app-1.4"/"settings.json").touch()
        def info(exe):
            return dict(ProductName="Test", ProductVersion=Path(exe).parent.name[4:],CompanyName="Publisher")
        state=dict(dirs=0,cancel=False,denied=0)
        rows=v.inventory([str(root)],info,state,{})
        group=v.groups(rows,lambda p:p.endswith("1.10"),state)[0]
        self.assertEqual([i["version"] for i in group["items"] if i["action"]],["1.2"])
        self.assertEqual(group["items"][0]["reason"],"active")
        self.assertFalse(any(i["action"] for i in v.groups(rows,lambda p:False,state)[0]["items"]))
        rows[0]["publisher"]="Different"
        self.assertEqual(len(v.groups(rows,lambda p:False,state)[0]["items"]),2)

    def test_packages(self):
        with self.assertRaises(ValueError):
            w.remove(None, "Microsoft.WindowsStore", False)
        with self.assertRaises(ValueError):
            w.remove(None, "Microsoft.MicrosoftEdge.Stable;* ", True)
        row='@@{"id":"Microsoft.OutlookForWindows","installed":true,"provisioned":true,"locked":false}'
        responses=iter([row,"",""])
        calls=[]
        def run(script):
            calls.append(script)
            return 0,next(responses)
        self.assertEqual(w.remove(run,"Microsoft.OutlookForWindows",True)["items"],[])
        self.assertIn("$future=$true",calls[1])
        with self.assertRaises(ValueError):
            w.remove(lambda s:(0,row.replace('"locked":false','"locked":true')),"Microsoft.OutlookForWindows",False)

    def test_exact_paths(self):
        p=Path(self.enterContext(tempfile.TemporaryDirectory()))
        (p/"x.exe").touch()
        self.assertEqual(m.direct(r"C:\Foo\x.exe",[r"C:\Foo"],str(p)),str(p/"x.exe"))
        for name in [r"C:\Foobar\x.exe",r"C:\Foo\..\x.exe",r"C:\Foo\x.exe --arg",r"C:\Foo\missing.exe"]:
            self.assertEqual(m.direct(name,[r"C:\Foo"],str(p)),name)

    def test_refresh(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        app=root/"app"
        app.mkdir()
        (app/"test.exe").touch()
        home=root/"home"
        g.publish_junction(str(app),str(home))
        a=dict(id=str(app),path=str(app),home=str(home),name="Example",publisher="",reg="registered")
        scan=g.MvScan()
        scan.apps[str(app)]=a
        with patch.multiple(g,MVS=scan,MVJ=None,MOVED=root/"moved.json",STATE=root/"state.json"), \
                patch.object(g,"mv_drives",return_value=[dict(letter=root.drive,fs="NTFS",free=2**31,target=str(root))]), \
                patch.object(g,"mv_candidates",return_value=([],[])),patch.object(g,"audit_roots",return_value=[str(root)]), \
                patch.object(m,"update",return_value={"errors":[]}),patch.object(m,"dependencies",return_value=[]):
            g.mv_record(str(home),str(app))
            api=g.Api()
            self.assertTrue(api.mv_check(str(app),root.drive)["refresh"])
            self.assertFalse(api.mv_check(str(app),root.drive,"normal")["refresh"])
            self.assertIsNone(api.mv_go(str(app),root.drive,False,False,[],"maximum"))
            with g.MOVE_LOCK:
                self.assertEqual(g.MVJ.phase,"done")
                self.assertEqual(g.MVJ.result["issues"],[])
                self.assertFalse(g.MVJ.result["portable"])
                self.assertTrue(g.matching_link(str(home),str(app)))

    def test_detach_and_restore(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        app=root/"portable"
        app.mkdir()
        (app/"test.exe").touch()
        home=root/"old"
        g.publish_junction(str(app),str(home))
        a=dict(id=str(app),path=str(app),home=str(home),name="Example",publisher="")
        scan=g.MvScan()
        scan.running=False
        scan.apps[str(app)]=a
        job=g.MvJob(a,{})
        job.phase="done"
        job.result=dict(portable=True,home=str(home),dest=str(app))
        with patch.multiple(g,MVS=scan,MVJ=job,MOVED=root/"moved.json",MV_CACHE=root/"cache.json"), \
             patch.multiple(m,dependencies=lambda paths:[],registry=lambda *args:[],shortcuts=lambda *args:[]):
            g.mv_record(str(home),str(app))
            g.mv_portable(job,False)
            self.assertFalse(home.exists())
            self.assertTrue((app/"test.exe").exists())
            g.mv_portable(job,True)
            self.assertTrue(g.matching_link(str(home),str(app)))

    def test_profile_only_after_removal(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root/"Microsoft"/"Olk").mkdir(parents=True)
        name="Microsoft.OutlookForWindows"
        self.assertFalse(w.orphan_profiles({"items":[{"id":name,"installed":True}]},str(root)))
        self.assertEqual(w.orphan_profiles({"items":[]},str(root))[0]["id"],name)

    def test_replaced_installer(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        paths=[root/f"AppSetup-{version}.exe" for version in ("1.0","2.0")]
        for p in paths:
            p.write_bytes(b"original")
        records={str(p):dict(path=str(p),folder=str(root),identity=v.fingerprint(p),action="",keep="") for p in paths}
        records[str(paths[0])].update(action="file",keep=str(paths[1]))
        paths[0].write_bytes(b"modified after preview")
        with patch.object(m,"dependencies",return_value=[]),patch.object(g,"installed",return_value=[]), \
             patch.object(g,"mv_shortcut_roots",return_value=[]),patch.object(g,"version_references",return_value=[]), \
             patch.object(g,"mv_records",return_value={}),patch.object(g,"recycle") as recycle:
            result=g.version_delete({"rows":records},[str(paths[0])])
            self.assertEqual(result["skipped"],[str(paths[0])])
            recycle.assert_not_called()
