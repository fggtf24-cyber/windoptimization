"""Run directly on Windows. The hidden WebView uses the real UI with isolated test data."""
import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import webview
import gameboost as g


class TestApi(g.Api):
    def windows_packages(self):
        return dict(provision=True,items=[dict(name="Outlook",id="Microsoft.OutlookForWindows",version="1.2",
                                               installed=True,provisioned=True,locked=False)])

    def windows_remove(self,name,scope):
        assert name=="Microsoft.OutlookForWindows" and scope is False
        return dict(provision=True,items=[])

    def gpu_catalog(self,refresh=False):
        return [dict(name="RTX test",stamp=1780600000,
                     choices=[dict(version="621.99",branch="Game Ready",id="123",size="1 GB",ready=True),
                              dict(version="621.99",branch="Studio",id="111",ready=False)],
                     reports={"621.99":[dict(title="Sample report",source="Test",warning=True,link="")]*2})]

    def gpu_install(self,*args):
        raise AssertionError("Never install a driver during the test")

    def versions_start(self, letters, full):
        assert letters==[root.drive] and not full

    def nvidia(self):
        return dict(cards=[dict(name='RTX test',version='621.47')],notes={},resets=0)

    def versions_status(self):
        return dict(busy=False,dirs=10,denied=1,groups=[dict(name="Example",publisher="Test",items=[
            dict(version="2.0",kind="build",reason="active",size=42,path="keep.exe",stamp=1,action=""),
            dict(version="1.0",kind="installer",reason="older",size=123,path="old.exe",stamp=1,action="file")])])

    def versions_delete(self,paths):
        assert paths==["old.exe"]
        return dict(removed=paths,skipped=[])

    def scan(self):
        return [4096]*len(g.CATEGORIES)

    def category_info(self,index):
        return [dict(name=p[0],size=512) for p in g.clean_parts(g.CATEGORIES[index])]

    def apps(self):
        return []

    def app_request(self):
        return None

    def update_check(self):
        return None

    def get(self):
        return {**super().get(), "lang": "en", "ask_delete": True}

    def tree_delete(self, path, forever=False):
        assert forever and Path(path).parent == root
        return super().tree_delete(path, forever)

    def mv_scan(self):
        pass  # Only the temporary fixture in MVS, no real app scan or recovery.

    def mv_drives(self):
        return [dict(letter=p.drive, root=p.anchor, target=str(p), fs="NTFS", label="Test",
                     free=2**31, total=2**32, system=p==root, hdd=p==target) for p in (root, target)]


def check(window):
    js = window.evaluate_js

    def wait(expr):
        for _ in range(120):
            if js(expr):
                return
            time.sleep(.1)
        raise AssertionError((expr, js("uiErrors.slice(-2)"),js("[mv.started,mv.running,mv.apps.length,appMode]"), js("document.querySelector('#mvCard').innerText"), g.MVJ and g.MVJ.result))

    def delete(name):
        js(f"""document.querySelector('[data-path$="{name}"]').click();
               document.getElementById('mKill').click();""")
        wait("document.querySelector('#mBtns button')?.textContent === 'Delete permanently'")
        js("document.querySelector('#mBtns button').click()")
        wait("!mDeleting && document.getElementById('mOutcome').textContent.includes('Free on')")
        print(js("document.getElementById('mOutcome').textContent"))

    try:
        window.events.loaded.wait(15)
        js("window.uiErrors=[];window.onunhandledrejection=e=>uiErrors.push(String(e.reason.stack||e.reason));window.onerror=m=>uiErrors.push(m);void 0")
        wait("document.querySelectorAll('#cats .row').length > 0")
        wait("document.querySelectorAll('#homeDisks button').length===2")
        with patch.object(g, "auto_pause_reason", return_value="After Effects"):
            js("S.auto_on=true;visit('s3')")
            wait("!$('autoPause').hidden && $('autoPause').textContent.includes('paused while After Effects')")
            assert js("!$('ramBtn').disabled")
            js("setLang('ru')")
            wait("$('autoPause').textContent.includes('на паузе, пока работает After Effects')")
        with patch.object(g, "auto_pause_reason", return_value=""):
            js("poll();void 0")
            wait("$('autoPause').hidden && !$('autoPause').textContent")
        js("S.auto_on=false")
        print("WebView automatic memory pause OK")
        js("setLang('ru');visit('s8')")
        assert js("document.getElementById('status').textContent==='Готово'")
        wait("document.querySelector('#gpu select')!==null")
        wait("document.querySelector('#gpu .choiceTrigger')!==null")
        assert js("document.querySelector('#gpu select').offsetWidth===0")
        js("setLang('en');visit('home')")
        assert js("document.getElementById('status').textContent==='Ready' && STATIC.every(x=>x[2] in EN)")
        js("document.getElementById('inspectPC').click()")
        wait("document.getElementById('beginVersions')!==null")
        assert js("document.querySelectorAll('#steps input:checked').length===1")
        js("document.getElementById('beginVersions').click()")
        wait("versionReport?.groups.length===1 && !scanning")
        js("visit('history');visit('s2');document.querySelector('#cats .cleanGroup .link').click()")
        wait("document.querySelector('#cats .child')!==null")
        js("document.querySelector('#cats .child').click()")
        assert js("S.cats.some(c=>c.picks && c.picks.size>0)")
        js("document.querySelector('[data-view=s2]').click();document.getElementById('oldVersions').click()")
        wait("document.getElementById('beginVersions')!==null")
        js("document.getElementById('beginVersions').click()")
        wait("document.querySelector('#steps details')!==null")
        js("document.getElementById('recycleAll').click()")
        wait("!document.getElementById('steps').children.length && document.querySelector('#mBtns button')!==null")
        js("document.querySelector('#mBtns button:last-child').click();document.getElementById('windowsApps').click()")
        wait("document.querySelector('#steps .directRemove')!==null")
        assert js("!document.querySelector('#steps input').checked")
        js("document.querySelector('#steps .directRemove').click()")
        wait("document.getElementById('mText').textContent.includes('Outlook')")
        js("document.querySelector('#mBtns button:last-child').click();visit('s8');themeSet('light',false)")
        wait("document.querySelector('#gpu .driverUpdate')!==null")
        js("document.querySelector('#gpu .driverUpdate').click()")
        wait("document.getElementById('mTitle').textContent.includes('621.99')")
        js("document.querySelector('#mBtns button:last-child').click()")
        assert js("!drv.started && document.documentElement.dataset.theme==='light'")
        js("themeSet('dark',false);visit('s4');visit('s3');visit('s1')")
        print("WebView cleanup reviews OK")
        js("""document.querySelector('[data-view="s5"]').click()""")
        wait("document.querySelector('#mDrives button') !== null")
        js("mStart(" + json.dumps(str(root)) + ", 0); void 0")
        wait("document.querySelectorAll('#mList [data-path]').length === 3")
        delete("large.bin")
        assert not (root / "large.bin").exists()
        assert js("document.getElementById('modal').hidden")
        js("document.querySelector('#mOutcome button').click()")
        wait("!document.querySelector('#mOutcome button').disabled")
        delete("empty.txt")
        assert not (root / "empty.txt").exists()
        assert js("document.querySelectorAll('#mList [data-path]').length === 1")
        with (root / "busy.dat").open("rb"):
            delete("busy.dat")
            wait("document.getElementById('mText').textContent.includes('busy.dat')")
            assert js("!document.getElementById('modal').hidden")
            assert js("document.getElementById('mText').textContent.includes('Items not removed')")
        assert (root / "busy.dat").exists()
        print("WebView delete OK")
        js("document.querySelector('#mBtns button:last-child').click()")
        js("""document.querySelector('[data-view="s7"]').click()""")
        wait("document.querySelector('#mvBoard .tile[data-id]') !== null")
        js("document.getElementById('boardDirection').click()")
        assert js("mv.rev && document.querySelectorAll('#mvBoard .drv').length===2")
        js("document.querySelector('#boardTools .choiceTrigger').click()")
        wait("!document.getElementById('choiceMenu').hidden")
        js("document.querySelectorAll('#choiceMenu button')[1].click()")
        assert js("mv.sort==='name' && document.querySelector('#choiceMenu').hidden")
        assert js("document.querySelector('#mvBoard .ssd') && !!document.querySelector('#mvBoard .hdd')")
        js("document.querySelectorAll('#s7 .appTabs button')[1].click();document.querySelector('#mvTable button').click()")
        wait("document.querySelector('#infoAbout .entryRow')!==null")
        js("infoClose();document.querySelector('#s7 .appTabs button').click()")
        js("document.querySelector('#mvBoard .tile[data-id]').dispatchEvent(new MouseEvent('contextmenu', {bubbles:true}))")
        wait("document.querySelectorAll('#mvCtx button').length === 4")
        js("document.querySelector('#mvCtx button').click()")
        wait("document.querySelector('#mvData .row') !== null")
        assert js("document.querySelector('#mvModes [aria-pressed=true]').dataset.mode === 'maximum'")
        for mode in ("normal","full","maximum"):
            js(f"document.querySelector('#mvModes [data-mode={mode}]').click()")
            wait(f"document.querySelector('#mvModes [aria-pressed=true]').dataset.mode === '{mode}'")
            assert js("document.querySelector('#mvData .row').getAttribute('aria-checked')") == str(mode!="normal").lower()
        assert js("document.querySelector('#mvData .row').getAttribute('aria-checked') === 'true'")
        js("document.querySelector('#mvData .row').click();document.querySelector('#mvModes [data-mode=full]').click()")
        wait("document.querySelector('#mvModes [aria-pressed=true]').dataset.mode==='full'")
        assert js("document.querySelector('#mvData .row').getAttribute('aria-checked')==='false'")
        js("document.querySelector('#mvData .row').click();document.querySelector('#mvModes [data-mode=maximum]').click()")
        wait("document.querySelector('#mvModes [aria-pressed=true]').dataset.mode==='maximum'")
        assert js("document.getElementById('mvBtns').getBoundingClientRect().bottom<=innerHeight")
        js("document.querySelector('#mvBtns button').click()")
        wait("document.querySelector('#mvTitle').textContent === 'Ready'")
        wait("document.querySelector('#mvData').textContent.includes('Folders checked')")
        assert js("document.querySelector('#mvData').textContent.includes('Discord.ini')")
        assert (app / "Update.exe").resolve().drive == target.drive
        assert (profile / "user.dat").resolve().drive == target.drive
        assert (profile / "user.dat").read_bytes() == b"private"
        print("WebView move with profile OK")
        js("document.querySelector('#mvBtns button:last-child').click()")
        js("mvInstall();void 0")
        wait("document.querySelector('#steps.install input') !== null")
        js("document.querySelector('#steps.install input').value='SampleApp'; document.querySelector('#steps.install input').dispatchEvent(new Event('input'))")
        js("document.querySelector('#mBtns button').click()")
        wait("document.querySelector('#mBtns button').textContent === 'Prepare folder'")
        js("document.querySelector('#mBtns button').click()")
        wait("document.querySelector('#mTitle').textContent === 'Folder ready'")
        assert (root / "SampleApp").resolve() == (target / "SampleApp")
        print("WebView install redirect OK")
        js("visit('history')")
        wait("document.querySelector('#movesLog button')!==null")
        assert any(row["kind"]=="move" for row in g.history_rows())
        assert not js("uiErrors"),js("uiErrors")
        passed.append(True)
    finally:
        window.destroy()


if __name__ == "__main__":
    passed = []
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory(dir=Path.cwd()) as dest:
        root = Path(tmp) / "files"
        root.mkdir()
        target = Path(dest)
        if root.drive == target.drive:
            raise SystemExit("Run from a drive other than %TEMP%")
        g.STATE = Path(tmp) / "state.json"
        g.MOVE_JOURNAL = Path(tmp) / "move.json"
        g.MOVED = Path(tmp) / "moved.json"
        g.MV_CACHE = Path(tmp) / "programs.json"
        g.L, g.R = str(Path(tmp) / "Local"), str(Path(tmp) / "Roaming")
        app, profile = Path(g.L, "Discord"), Path(g.R, "discord")
        app.mkdir(parents=True)
        profile.mkdir(parents=True)
        (app / "Update.exe").write_bytes(b"fixture")
        (profile / "user.dat").write_bytes(b"private")
        g.MVS = g.MvScan()
        g.MVS.phase, g.MVS.running = "done", False
        g.MVS.apps[str(app)] = dict(id=str(app), path=str(app), drive=app.drive, home="", name="Discord",
                                   publisher="Discord Inc.", size=7, icon="", reg="", uninst=False)
        g.mv_drives = TestApi().mv_drives
        g.install_roots = lambda: [str(root)]
        Path(tmp, "Discord.ini").write_bytes(b"ini")
        g.audit_roots = lambda parts: [tmp]
        g.data_roots = lambda: [g.L, g.R]
        g.mv_shortcut_roots = lambda: [tmp]
        g.move_paths.registry = lambda sources, target: []
        (root / "large.bin").write_bytes(os.urandom(8 * 2**20))
        (root / "empty.txt").touch()
        (root / "busy.dat").write_bytes(b"busy")
        w = webview.create_window("Storage test", str(g.ASSETS / "ui.html"), hidden=True,
                                  js_api=TestApi(), width=900, height=600)
        webview.start(check, w)
    if not passed:
        raise SystemExit(1)
