"""Windows, Python 3.12. Tests modify only temporary directories and mock registry exports."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import gameboost as g


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path.cwd())))
        self.local, self.roaming = self.root / "Local", self.root / "Roaming"
        self.enterContext(patch.multiple(g, L=str(self.local), R=str(self.roaming), APPS={}, TREE=None,
                                         STATE=self.root / "state.json", MOVED=self.root / "moved.json",
                                         MOVE_JOURNAL=self.root / "move.json", MV_CACHE=self.root / "programs.json",
                                         REG_BACKUP=self.root / "backups", MVS=g.MvScan(), MVJ=None))
        self.api = g.Api()
        self.enterContext(patch.object(g, "data_roots", return_value=[str(self.local), str(self.roaming)]))
        self.enterContext(patch.object(g, "audit_roots", return_value=[str(self.root)]))
        self.enterContext(patch.object(g, "mv_shortcut_roots", return_value=[str(self.root)]))
        self.enterContext(patch.object(g.move_paths, "registry", return_value=[]))
        self.enterContext(patch.object(g, "MV_MORE", {}))
        self.enterContext(patch.object(g, "PREPARED", {}))

    def file(self, path, data=b"data"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (time.time() - 10,) * 2)
        return str(path)

    def scan(self):
        g.TREE = g.Scan(str(self.local))
        g.tree_walk(g.TREE)

    def test_partial_and_zero(self):
        busy = self.file(self.local / "folder" / "busy")
        self.file(self.local / "folder" / "free", b"x" * 10000)
        empty = self.file(self.local / "empty", b"")
        self.scan()
        with open(busy, "rb"):
            result = self.api.tree_delete(str(self.local / "folder"), True)
        self.assertFalse(result["ok"])
        self.assertIn("busy", result["error"])
        self.assertEqual(result["removed"], 10000)
        self.assertEqual(g.TREE.root.size, 4)
        self.assertTrue(self.api.tree_delete(empty, True)["ok"])
        self.assertEqual(g.TREE.root.count, 1)
        self.assertTrue(self.api.tree_delete(busy, True)["ok"])
        self.assertEqual(self.api.tree_files(), [])

    def test_space_not_file_size(self):
        p = self.file(self.local / "big.bin", b"x" * (2 ** 20))
        self.scan()
        u = g.shutil.disk_usage(self.root)
        with patch.object(g.shutil, "disk_usage", return_value=u):
            r = self.api.tree_delete(p, True)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["removed"], 2 ** 20)
        self.assertEqual(r["before"], r["after"])

    def test_outside_and_replaced_parent(self):
        outside = self.file(self.target / "keep")
        p = self.file(self.local / "dir" / "keep")
        self.scan()
        (self.local / "dir").rename(self.local / "original")
        g._winapi.CreateJunction(str(self.target), str(self.local / "dir"))
        for path in [p, outside, str(self.local), str(self.local / "dir")]:
            self.assertFalse(self.api.tree_delete(path, True)["ok"], path)
        self.assertTrue(os.path.isfile(outside))

    def test_cleanup_skips_busy_and_foreign_junction(self):
        keep = self.file(self.target / "cache" / "keep")
        busy = self.file(self.local / "busy")
        self.file(self.local / "free")
        link = self.root / "fake"
        g._winapi.CreateJunction(str(self.target), str(link))
        cats = [("test", [str(self.local), str(link / "cache")], 0, True)]
        with patch.object(g, "CATEGORIES", cats), open(busy, "rb"):
            r = self.api.clean_disk()
        self.assertEqual(r["removed"], 4)
        self.assertEqual(r["skipped"], 2)
        self.assertTrue(os.path.isfile(keep))
        self.assertTrue(os.path.isfile(busy))

    def test_backup_required(self):
        with patch.object(g, "run", return_value=(1, "failed")) as run:
            self.assertFalse(g.remove_leftover({"path": r"HKCU\Software\Example", "kind": "reg"}, []))
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[1], "export")

    def test_partial_bin(self):
        before, after = g.RBInfo(24, 200, 2), g.RBInfo(24, 80, 1)
        report = {"skipped": 0, "errors": []}
        with patch.object(g, "bin_info", side_effect=[before, after]), \
                patch.object(g.ctypes.windll.shell32, "SHEmptyRecycleBinW", return_value=1):
            self.assertEqual(g.clean(("test", None, 0), report=report), 120)
        self.assertEqual(report["skipped"], 1)

    def test_installed_application_unchecked(self):
        folder = self.local / "Discord"
        self.file(folder / "Update.exe")
        a = dict(name="Discord", publisher="Discord Inc.", id=r"HKCU\Software\MissingTest",
                 location=str(folder), cmd="", icon="")
        with patch.object(g, "key_exists", return_value=True):
            items = g.leftovers(a, roots=[str(self.local)], soft=[])
        self.assertEqual(len(items), 2)
        self.assertTrue(all(i.get("review") for i in items))

    def test_uninstaller_removed_link(self):
        profile = self.roaming / "Mozilla" / "Firefox"
        data = self.target / "Profile"
        self.file(data / "settings")
        g.mv_record(str(profile), str(data))
        a = dict(name="Mozilla Firefox (x64 en-US)", publisher="Mozilla", id=r"HKCU\Software\MissingTest",
                 location="", cmd="", icon="")
        items = g.leftovers(a, roots=[], soft=[])
        self.assertEqual([x["path"] for x in items], [str(data)])
        self.assertTrue(items[0]["review"])
        profile.parent.mkdir(parents=True)
        g._winapi.CreateJunction(str(self.target), str(profile))
        self.assertFalse(g.leftovers(a, roots=[], soft=[]))
        self.assertTrue(g.mv_warnings())

    def test_failure_after_second_copy(self):
        parts = []
        for name in ("app", "data"):
            src = self.root / name
            self.file(src / "data")
            parts.append(dict(src=str(src), link=str(src), dest=str(self.target / name)))
        job = g.MvJob({}, {"parts": parts})
        copy = g.mv_copy

        def corrupt(job, src, dest):
            copy(job, src, dest)
            if "data" + g.MOVING in src:
                Path(dest, "data").write_bytes(b"oops")

        with patch.object(g, "mv_copy", corrupt):
            g.mv_run(job)
        self.assertEqual(job.phase, "error")
        self.assertFalse(g.MOVE_JOURNAL.exists())
        for p in parts:
            self.assertEqual(Path(p["src"], "data").read_bytes(), b"data")
            self.assertFalse(os.path.lexists(p["dest"]))
        self.assertEqual(list(self.target.iterdir()), [])

    def test_collision_at_publication(self):
        src, dest = str(self.root / "app"), str(self.target / "app")
        self.file(Path(src, "x"))
        job = g.MvJob({}, dict(src=src, link=src, dest=dest))
        verify = g.mv_verify

        def collide(*args):
            verify(*args)
            self.file(Path(dest, "other"))

        with patch.object(g, "mv_verify", collide):
            g.mv_run(job)
        self.assertEqual(job.phase, "error")
        self.assertTrue(Path(src, "x").exists())
        self.assertTrue(Path(dest, "other").exists())

    def test_separate_installations(self):
        current = self.local / "Focusrite Control 2"
        app = dict(name="Focusrite Control 2", location=str(current), cmd=str(current / "unins000.exe"))
        self.assertIsNone(g.mv_reg_for(str(self.local / "Focusrite"), [app], app["name"]))
        self.assertIs(g.mv_reg_for(str(current), [app], app["name"]), app)

    def test_driver_package(self):
        drivers = self.local / "Focusrite" / "Drivers"
        self.file(drivers / "FocusriteMedia.INF")
        self.file(drivers / "FocusriteMedia.cat")
        self.file(drivers / "amd64" / "audio.sys")
        for path in [drivers, drivers.parent, drivers / "amd64"]:
            with self.assertRaises(OSError):
                g.check_driver_folder(str(path))
        app = dict(id="driver", path=str(drivers), home="", name="Focusrite Audio Drivers", publisher="Focusrite")
        g.MVS.apps["driver"] = app
        drive = dict(letter=self.target.drive, target=str(self.target), fs="NTFS", free=2**31)
        with patch.object(g, "mv_drives", return_value=[drive]):
            if self.root.drive != self.target.drive:
                self.assertIn("error", self.api.mv_check("driver", self.target.drive))
            self.assertIn("error", self.api.mv_delete("driver"))
        self.assertTrue(drivers.exists())

    def test_dangling_destination(self):
        if self.root.drive == self.target.drive:
            self.skipTest("Two drives required")
        source = self.local / "Mozilla Firefox"
        self.file(source / "firefox.exe")
        link = self.target / source.name
        old = self.root / "old"
        old.mkdir()
        g._winapi.CreateJunction(str(old), str(link))
        old.rmdir()
        app = dict(id="ff", path=str(source), name=source.name, publisher="Mozilla")
        drive = dict(letter=self.target.drive, target=str(self.target), fs="NTFS", free=2**31)
        with patch.object(g, "mv_drives", return_value=[drive]):
            plan = g.mv_plan(app, self.target.drive)
        self.assertIn(str(link), plan["warning"])
        self.assertEqual(plan["dest"], str(link) + " (2)")
        self.assertTrue(g.matching_link(str(link), str(old)))

    def test_junction_inherits_parent_permissions(self):
        link = self.root / "app"
        # На Windows 0700 закрывает ссылку для обычного пользователя,
        # если программу перенёс процесс с повышенными правами.
        with patch.object(os, "mkdir", wraps=os.mkdir) as mkdir:
            g.publish_junction(str(self.target), str(link))
        self.assertTrue(g.matching_link(str(link), str(self.target)))
        self.assertTrue(mkdir.called)
        for call in mkdir.call_args_list:
            self.assertNotEqual(call.args[1] if len(call.args)>1 else call.kwargs.get("mode"), 0o700)

    def test_rollback_after_switching_first_link(self):
        parts = []
        for name in ("app", "data"):
            src = self.root / name
            self.file(src / "data")
            parts.append(dict(src=str(src), link=str(src), dest=str(self.target / name)))
        job = g.MvJob({}, {"parts": parts})
        junction = g._winapi.CreateJunction

        def fail_second(dest, link):
            if dest == parts[1]["dest"]:
                os.mkdir(link)  # Windows успела создать каталог до отказа в создании junction
                raise OSError("second link")
            junction(dest, link)

        with patch.object(g._winapi, "CreateJunction", fail_second):
            g.mv_run(job)
        self.assertEqual(job.phase, "error")
        self.assertIn("second link", job.error)
        for p in parts:
            self.assertFalse(g._is_link(p["src"]))
            self.assertEqual(Path(p["src"], "data").read_bytes(), b"data")
        self.assertEqual(list(self.target.iterdir()), [])
        self.assertFalse(g.MOVE_JOURNAL.exists())

    def test_failed_cleanup_recovery(self):
        src, dest = str(self.root / "app"), str(self.target / "app")
        self.file(Path(src, "x"))
        job = g.MvJob({}, dict(src=src, link=src, dest=dest))
        with patch.object(g, "wipe", return_value=False):
            g.mv_run(job)
        self.assertTrue(job.result["left"])
        self.assertTrue(g.MOVE_JOURNAL.exists())
        Path(dest).rename(self.target / "offline")
        with self.assertRaises(OSError):
            g.mv_recover()
        self.assertTrue(Path(job.result["left"], "x").exists())
        (self.target / "offline").rename(dest)
        g.mv_recover()
        self.assertFalse(g.MOVE_JOURNAL.exists())
        self.assertFalse(os.path.exists(job.result["left"]))
        self.assertTrue(Path(src, "x").exists())

    def test_interrupted_copy(self):
        src, dest = str(self.root / "app"), str(self.target / "app")
        self.file(Path(src, "x"))
        job = g.MvJob({}, dict(src=src, link=src, dest=dest))
        with patch.object(g, "mv_copy", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            g.mv_run(job)
        g.mv_recover()
        self.assertTrue(Path(src, "x").exists())
        self.assertFalse(g.MOVE_JOURNAL.exists())
        self.assertEqual(list(self.target.iterdir()), [])

    def cross_drive(self, family, split):
        if self.root.drive == self.target.drive:
            self.skipTest("Run on a drive other than %TEMP% for cross-volume tests")
        discord = family == "discord"
        name = "Discord" if discord else "Mozilla Firefox"
        src = self.local / name
        self.file(src / ("Update.exe" if discord else "firefox.exe"))
        if discord:
            self.file(src / "app-1.0" / "Discord.exe")
        profiles = g.profile_paths(family)
        for folder in profiles:
            self.file(Path(folder, "profile.dat"))
        app = dict(id=str(src), name=name, publisher="Discord Inc." if discord else "Mozilla",
                   path=str(src), home="", drive=self.root.drive, size=1)
        g.MVS.apps[app["id"]] = app
        drives = [dict(letter=p.drive, target=str(p), fs="NTFS", free=2**31) for p in (self.root, self.target)]

        def move(item, drive, include):
            error = self.api.mv_go(item["id"], drive, False, include, mode="normal")
            self.assertIsNone(error)
            with g.MOVE_LOCK:
                progress = self.api.mv_progress()
                self.assertEqual(progress["phase"], "done", progress)
                self.assertFalse(progress["result"]["left"])
                return progress["result"]["item"]

        with patch.object(g, "mv_drives", return_value=drives):
            app = move(app, self.target.drive, not split)
            if split:
                self.assertFalse(g._is_link(profiles[0]))
                app = move(app, self.target.drive, True)
            self.assertEqual(len(g.mv_moved()), 1 + len(profiles))
            for path in [str(src), *profiles]:
                self.assertTrue(g._is_link(path))
                self.assertEqual(Path(path).resolve().drive, self.target.drive)
                self.assertFalse(os.path.exists(path + g.MOVING))
            cache = self.file(Path(profiles[0], "Cache", "x"))
            self.assertEqual(g.clean(("test", [os.path.dirname(cache)], 0)), 4)
            self.assertFalse(os.path.exists(cache))
            app = move(app, self.root.drive, True)
            self.assertEqual(app["path"], str(src))
            self.assertEqual(g.mv_records(), {})
            self.assertFalse((self.target / ".Yaytsechist").exists())
            for p in profiles:
                self.assertFalse(g._is_link(p))
                self.assertEqual(Path(p, "profile.dat").read_bytes(), b"data")

    def test_discord_existing_move(self):
        self.cross_drive("discord", True)

    def test_firefox_three_folders(self):
        self.cross_drive("firefox", False)

    def test_generic_hidden_and_remaining(self):
        if self.root.drive == self.target.drive:
            self.skipTest("Two drives required")
        src = self.root / "Apps" / "Comet"
        exe = self.file(src / "Comet.exe")
        hidden = self.file(src / "opaque" / "no-name")
        self.file(self.roaming / "Acme" / "Comet" / "prefs")
        self.file(self.local / "Comet Cache" / "cache.dat")
        near = self.root / "Apps" / ".Comet-data"
        self.file(near / "secret")
        self.file(src.parent / "Comet.ini", b"ini")
        self.file(src.parent / ".other" / "unknown.bin", b"other")
        self.file(self.root / "Deep" / "more" / "Comet" / "x", b"extra")
        self.file(self.root / "Comet unrelated" / "keep")
        for path in (hidden, str(near)):
            self.assertTrue(g.k32e.SetFileAttributesW(path, 2))
        for path in (exe, str(src)):
            Path(path + ":metadata").write_bytes(b"stream")
        a = dict(id=str(src), path=str(src), name="Acme Comet 2.4", publisher="Acme Inc.", home="", size=1)
        g.MVS.apps[a["id"]] = a
        drives = [dict(letter=p.drive, target=str(p), fs="NTFS", free=2**31) for p in (self.root, self.target)]
        with patch.object(g, "mv_drives", return_value=drives):
            preview = self.api.mv_check(a["id"], self.target.drive)
            self.assertEqual(len(preview["extras"]), 3, preview)
            parts = preview["parts"] + [p for p in preview["extras"] if "Cache" not in p["src"]]
            expected = [[p["src"], p["dest"]] for p in parts]
            self.assertIsNone(self.api.mv_go(a["id"], self.target.drive, False, True, expected, "full"))
            with g.MOVE_LOCK:
                status = self.api.mv_progress()
                self.assertEqual(status["phase"], "done", status)
                result = status["result"]
            self.assertTrue(g._is_link(str(near)))
            self.assertTrue(g.k32e.GetFileAttributesW(str(Path(hidden).resolve())) & 2)
            self.assertTrue(g.k32e.GetFileAttributesW(str(near.resolve())) & 2)
            for path in (exe, str(src)):
                self.assertEqual(Path(path + ":metadata").read_bytes(), b"stream")
            self.assertEqual(result["audit"]["size"], 12, result["audit"])
            self.assertEqual(result["audit"]["nearby"][0]["size"], 5)
            self.assertEqual(len(result["audit"]["links"]), 3)
            follow = self.api.mv_check(result["item"]["id"], self.target.drive)
            self.assertEqual(len(follow["extras"]), 2, follow)
            back = self.api.mv_check(result["item"]["id"], self.root.drive)
            self.assertEqual(len(back["extras"]), 2, back)

    def test_adobe_version_and_shared(self):
        if self.root.drive == self.target.drive:
            self.skipTest("Two drives required")
        src = self.root / "Adobe After Effects 2026"
        self.file(src / "AfterFX.exe")
        for name in ("After Effects/26.0", "After Effects/25.0", "Common", "OOBE"):
            self.file(self.roaming / "Adobe" / name / "prefs")
        app = dict(id=str(src), path=str(src), home="", publisher="Adobe Inc.", name=src.name, version="26.2")
        extras, blocked = g.mv_candidates(app, dict(letter=self.target.drive, target=str(self.target)))
        self.assertEqual([p["src"] for p in extras], [str(self.roaming / "Adobe/After Effects/26.0")])
        self.assertIn(str(self.roaming / "Adobe/Common"), blocked)

    def test_creative_cloud_suite(self):
        if self.root.drive == self.target.drive:
            self.skipTest("Two drives required")
        suite=self.root/"Program Files"/"Adobe"
        src=suite/"Adobe Creative Cloud"
        self.file(src/"ACC"/"Creative Cloud.exe")
        self.file(suite/"Adobe Creative Cloud Experience"/"CCXProcess.exe")
        self.file(suite/"Adobe Premiere Pro 2026"/"Premiere.exe")
        plugin=suite/"Common"/"Plug-ins"/"7.0"/"MediaCore"/"Sample.prm"
        self.file(plugin,b"test plug-in")
        license=suite.parent/"Common Files"/"Adobe"/"Keyfiles"/"test"
        self.file(license)
        app=dict(id=str(src),name=src.name,publisher="Adobe",path=str(src),home="",drive=self.root.drive,size=1)
        g.MVS.apps[app["id"]]=app
        drives=[dict(letter=p.drive,target=str(p),fs="NTFS",free=2**31) for p in (self.root,self.target)]
        with patch.object(g,"adobe_root",return_value=suite),patch.object(g,"mv_drives",return_value=drives),patch.object(g.move_paths,"dependencies",return_value=[]):
            for dest in (self.target,self.root):
                plan=g.mv_plan(app,dest.drive)
                self.assertEqual(len(plan["parts"]),4,plan)
                expected=[[p["src"],p["dest"]] for p in plan["parts"]]
                self.assertIsNone(self.api.mv_go(app["id"],dest.drive,False,True,expected,"maximum"))
                with g.MOVE_LOCK:
                    progress=self.api.mv_progress()
                    self.assertEqual(progress["phase"],"done",progress)
                    app=progress["result"]["item"]
                    self.assertEqual(progress["result"]["issues"],[])
                self.assertEqual(plugin.resolve().drive,dest.drive)
                self.assertEqual(plugin.read_bytes(),b"test plug-in")
                self.assertEqual(license.resolve().drive,self.root.drive)
            self.assertFalse(g.mv_moved())

    def test_new_install(self):
        if self.root.drive == self.target.drive:
            self.skipTest("Two drives required")
        base = str(self.root)
        d = dict(letter=self.target.drive, target=str(self.target), fs="NTFS")
        with patch.object(g, "install_roots", return_value=[base]), patch.object(g, "mv_drives", return_value=[d]):
            for invalid in ("..", "CON", "Common Files", "a\\..", "A/B/C", ".hidden", "C:\\", "Microsoft"):
                self.assertIn("error", self.api.mv_install(base, invalid, d["letter"]), invalid)
            name = r"Adobe\Adobe Photoshop 2026"
            plan = self.api.mv_install(base, name, d["letter"])
            self.assertFalse(os.path.lexists(plan["link"]))
            self.assertEqual(plan, self.api.mv_install(base, name, d["letter"], plan))
            self.assertIsNone(self.api.mv_install_undo(plan["link"]))
            self.assertFalse(os.path.lexists(plan["link"]))
            self.assertFalse(os.path.lexists(plan["dest"]))
            self.assertEqual(plan, self.api.mv_install(base, name, d["letter"], plan))
            self.file(Path(plan["link"], "mock.exe"))
            self.assertTrue(self.api.mv_install_undo(plan["link"]))
            self.assertEqual(Path(plan["dest"], "mock.exe").read_bytes(), b"data")
            self.assertIn("error", self.api.mv_install(base, name, d["letter"]))

    def test_partial_audit_and_no_link_traversal(self):
        self.file(self.local / "Comet" / "x")
        self.file(self.target / "Comet" / "skip")
        g._winapi.CreateJunction(str(self.target), str(self.local / "pointer"))
        match = g.storage.Matcher(["Comet"], "")
        job = g.MvJob({}, {})
        roots = [str(self.local), str(self.root / "missing")]
        report = g.storage.audit(roots, match, {}, job)
        self.assertEqual((report["size"], report["denied"], report["skipped"]), (4, 1, 1))
        job.cancel = True
        self.assertTrue(g.storage.audit(roots, match, {}, job)["cancelled"])


if __name__ == "__main__":
    unittest.main()
