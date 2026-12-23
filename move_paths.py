"""Windows launch paths. Only touch existing local shortcuts and exact App Paths values."""
import base64
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import winreg


APP_PATHS = r"Software\Microsoft\Windows\CurrentVersion\App Paths"


def direct(value, sources, target):
    if not isinstance(value, str) or not value or "%" in value or ";" in value:
        return value
    quoted = value.startswith('"') and value.endswith('"')
    path = value[1:-1] if quoted else value
    if '"' in path or not os.path.isabs(path) or os.path.normpath(path) != path:
        return value
    for src in sources:
        if os.path.normcase(path) == os.path.normcase(src):
            new = target
        elif os.path.normcase(path).startswith(os.path.normcase(src) + "\\"):
            new = os.path.join(target, path[len(src)+1:])
        else:
            continue
        if not os.path.exists(new) or os.path.normcase(os.path.realpath(new)) != os.path.normcase(new):
            return value
        return f'"{new}"' if quoted else new
    return value


def registry(sources, target):
    for hive, key in (("HKCU", winreg.HKEY_CURRENT_USER), ("HKLM", winreg.HKEY_LOCAL_MACHINE)):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(key, APP_PATHS, 0, winreg.KEY_READ | view) as root:
                    names = [winreg.EnumKey(root, i) for i in range(winreg.QueryInfoKey(root)[0])]
            except OSError:
                continue
            for name in names:
                try:
                    path = APP_PATHS + "\\" + name
                    with winreg.OpenKey(key, path, 0, winreg.KEY_READ | view) as k:
                        exe, kind = winreg.QueryValueEx(k, "")
                        if kind != winreg.REG_SZ or not exe.lower().strip('"').endswith(".exe"):
                            continue
                        if direct(exe, sources, target) == exe:
                            continue
                        for field in ("", "Path"):
                            old, kind = winreg.QueryValueEx(k, field)
                            new = direct(old, sources, target)
                            if kind == winreg.REG_SZ and new != old:
                                yield dict(hive=hive, path=path, view=view, field=field, old=old, new=new)
                except OSError:
                    continue


def write_value(row, reverse=False):
    key = winreg.HKEY_CURRENT_USER if row["hive"] == "HKCU" else winreg.HKEY_LOCAL_MACHINE
    with winreg.OpenKey(key, row["path"], 0, winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE | row["view"]) as k:
        old, new = row["old"], row["new"]
        if reverse:
            old, new = new, old
        if winreg.QueryValueEx(k, row["field"]) != (old, winreg.REG_SZ):
            raise OSError(row["path"])
        winreg.SetValueEx(k, row["field"], 0, winreg.REG_SZ, new)


# Fixed command; filenames and values are JSON on stdin, never PowerShell source.
SHELL = r"""
$ErrorActionPreference='Stop'
[Console]::InputEncoding=[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$w=New-Object -ComObject WScript.Shell
$items=ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd())
foreach($i in $items) {
  try {
    $s=$w.CreateShortcut($i.path)
    if($i.new) {
      $args0=$s.Arguments
      $s.TargetPath=$i.new
      if($i.cwd){$s.WorkingDirectory=$i.cwd}
      if($i.icon){$s.IconLocation=$i.icon}
      $s.Save()
      $s=$w.CreateShortcut($i.path)
      if($s.TargetPath -ne $i.new -or $s.Arguments -cne $args0){throw 'shortcut verification'}
    }
    [pscustomobject]@{path=$i.path;exe=$s.TargetPath;cwd=$s.WorkingDirectory;icon=$s.IconLocation} | ConvertTo-Json -Compress
  } catch { if($i.new){throw} }
}
"""


def powershell(script, items):
    if not items:
        return []
    exe = os.path.join(os.environ["SystemRoot"], r"System32\WindowsPowerShell\v1.0\powershell.exe")
    p = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", script],
                       input=json.dumps(items), capture_output=True, encoding="utf8", errors="replace",
                       creationflags=subprocess.CREATE_NO_WINDOW, timeout=45)
    if p.returncode:
        raise OSError(p.stderr[:250])
    return [json.loads(line) for line in p.stdout.splitlines() if line.strip()]


def shell(items):
    return powershell(SHELL, items)


def dependencies(paths):
    """Report only names, never the arguments or credentials of scheduled tasks."""
    return powershell(r"""
$ErrorActionPreference='Stop'
[Console]::InputEncoding=[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$paths=ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd())
function Check-ProgramPath($kind,$name,$value) {
    $v=[Environment]::ExpandEnvironmentVariables([string]$value)
    foreach($p in $paths) {
        if($v.IndexOf(($p+'\'),[StringComparison]::OrdinalIgnoreCase) -ge 0) {
            [pscustomobject]@{kind=$kind;name=$name} | ConvertTo-Json -Compress
            return
        }
    }
}
Get-CimInstance Win32_Service | ForEach-Object { Check-ProgramPath service $_.Name $_.PathName }
Get-ScheduledTask | ForEach-Object {
    $name=$_.TaskPath+$_.TaskName
    foreach($action in $_.Actions) {
        Check-ProgramPath task $name ($action.Execute+' '+$action.Arguments+' '+$action.WorkingDirectory)
    }
}
""", paths)


def shortcuts(roots, sources, target):
    files = {}
    for root in roots:
        if not os.path.isdir(root) or os.path.normcase(os.path.realpath(root)) != os.path.normcase(root):
            continue
        for base, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if not (Path(base, d).is_junction() or Path(base, d).is_symlink())] if root.lower().endswith("programs") else []
            for name in names:
                if name.lower().endswith(".lnk"):
                    p = Path(base, name)
                    if not p.is_symlink() and p.stat().st_size < 1024*1024:
                        files[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    for item in shell([dict(path=p) for p in files]):
        old = item["exe"]
        new = direct(old, sources, target)
        if old == new or not new.lower().endswith(".exe"):
            continue
        icon, sep, number = (item["icon"] or "").rpartition(",")
        changed = direct(icon, sources, target)
        cwd = direct(item["cwd"], sources, target)
        yield dict(path=item["path"], digest=files[item["path"]], new=new,
                   icon=changed+sep+number if changed != icon else "", cwd=cwd if cwd != item["cwd"] else "")


def replace_shortcut(row, original):
    path = Path(row["path"])
    fd, tmp = tempfile.mkstemp(suffix=".lnk", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(original)
        if not shell([{**row, "path": tmp}]):
            raise OSError(tmp)
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != row["digest"]:
            raise OSError(str(path))
        # ReplaceFile preserves the destination ACL, including for common shortcuts.
        if path.stat().st_nlink != 1 or os.path.normcase(os.path.realpath(path)) != os.path.normcase(str(path)):
            raise OSError(str(path))
        if not ctypes.windll.kernel32.ReplaceFileW(str(path), tmp, None, 0, None, None):
            raise ctypes.WinError()
    finally:
        Path(tmp).unlink(missing_ok=True)


def update(sources, target, roots, backup, save):
    report = dict(shortcuts=0, registry=0, errors=[], backup="")
    changes = {"target":target, "sources":sources, "registry":[], "shortcuts":[]}

    def snapshot():
        save(backup, changes)
        report["backup"] = str(backup)

    try:
        for row in registry(sources, target):
            changes["registry"].append(row)
            snapshot()
            write_value(row)
            report["registry"] += 1
    except OSError as e:
        report["errors"].append(str(e))
    try:
        for row in shortcuts(roots, sources, target):
            try:
                original = Path(row["path"]).read_bytes()
                changes["shortcuts"].append(dict(path=row["path"], original=base64.b64encode(original).decode()))
                snapshot()
                replace_shortcut(row, original)
                report["shortcuts"] += 1
            except (OSError, subprocess.SubprocessError) as e:
                report["errors"].append(str(e))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        report["errors"].append(str(e))
    return report
