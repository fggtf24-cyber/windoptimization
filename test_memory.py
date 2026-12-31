import ctypes
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import gameboost as g


class AutoMemoryTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.log = root / "auto.json"
        self.enterContext(patch.multiple(g, AUTO_LOG=self.log, STATE=root / "state.json"))
        self.clean = self.enterContext(patch.object(g, "clean_ram", return_value=123))
        self.st = dict(g.DEFAULTS, auto_on=True, int_on=True, int_min=5, ram_mask=255)

    def test_pause_and_resume(self):
        for load, now, expected in [(99, 150, (155, 100)), (50, 400, (405, 405)), (99, 400, (405, 405))]:
            with self.subTest(load=load, now=now):
                self.clean.reset_mock()
                self.log.write_text("previous")
                with patch.object(g, "auto_pause_reason", side_effect=["After Effects", ""]):
                    timers = g.auto_clean(self.st, load, now, 100, 100)
                    self.assertEqual(timers, (100, 100))
                    self.clean.assert_not_called()
                    self.assertEqual(self.log.read_text(), "previous")
                    self.assertEqual(g.auto_clean(self.st, load, now+5, *timers), expected)
                self.clean.assert_called_once_with(255 & ~g.FREEZES)
                self.assertEqual(json.loads(self.log.read_text()), {"time": now+5, "freed": 123})

    def test_no_scan_when_not_due(self):
        with patch.object(g, "auto_pause_reason") as check:
            g.auto_clean(self.st, 99, 129, 100, 100)
            g.auto_clean(self.st, 89, 399, 100, 100)
            g.auto_clean(g.DEFAULTS, 99, 9999, 0, 0)
            check.assert_not_called()
            self.clean.assert_not_called()

    def test_manual_cleanup_available(self):
        with patch.object(g, "auto_pause_reason", return_value="Adobe Media Encoder"), patch.object(g, "remember"):
            api = g.Api()
            self.assertEqual(api.mem(True)["pause"], "Adobe Media Encoder")
            self.assertEqual(api.clean_ram(), 123)
            self.clean.assert_called_once_with(g.RAM_DEFAULT)

    def test_snapshot_failure_skips_cleanup(self):
        with patch.object(g.k32e, "CreateToolhelp32Snapshot", return_value=ctypes.c_void_p(-1).value):
            self.assertEqual(g.auto_pause_reason(), "unknown")
            self.assertEqual(g.auto_clean(self.st, 99, 400, 100, 100), (100, 100))
            self.clean.assert_not_called()
            self.assertFalse(self.log.exists())

    def test_process_names(self):
        for name, app in [("AfterFX.EXE", "After Effects"), ("aerender.exe", "After Effects"),
                          ("Adobe Media Encoder.exe", "Adobe Media Encoder"), ("OtherAfterFX.exe", "")]:
            def first(handle, entry):
                ctypes.cast(entry, ctypes.POINTER(g.ProcessEntry)).contents.szExeFile = name
                return True

            def end(handle, entry):
                ctypes.set_last_error(18)
                return False

            with self.subTest(name=name), patch.object(g.k32e, "Process32FirstW", first), \
                    patch.object(g.k32e, "Process32NextW", end):
                self.assertEqual(g.auto_pause_reason(), app)

    def test_native_snapshot_sees_this_process(self):
        with patch.object(g, "RENDER_APPS", {Path(g.sys.executable).name.lower(): "Test"}):
            self.assertEqual(g.auto_pause_reason(), "Test")
