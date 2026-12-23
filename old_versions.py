"""Read-only inventory. Keep recommendations separate from the normal disk cleaner."""
from collections import defaultdict
import hashlib
import os
from pathlib import Path
import re
import stat


SKIP = {"windows", "windowsapps", "system volume information", "$recycle.bin", "recovery",
        "winsxs", "driverstore", "msocache", "package cache", "config.msi", "perflogs",
        ".git", ".venv", "venv", "node_modules", "__pycache__", "site-packages",
        "cache", "cache2", "code cache", "gpucache", "webview", "packages", "temp",
        "temporary internet files", ".yaytsechist", "_internal", "windows kits"}
INSTALLER = re.compile(r"(?:setup|installer|install(?:er)?[-_ ]|установщик)", re.I)
BUILD = re.compile(r"app-(?:[a-f0-9]{12,64}|\d+(?:\.\d+){1,3})$", re.I)
VERSION = re.compile(r"v?(\d+(?:\.\d+){1,3})", re.I)
TRANS = str.maketrans(dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
    ["a","b","v","g","d","e","e","zh","z","i","y","k","l","m","n","o","p","r","s","t","u","f","kh","ts","ch","sh","shch","","y","","e","yu","ya"])))


def key(name):
    name = re.sub(r"(?i)(?:[ _.-]*v?\d+(?:\.\d+){1,3})$", "", name.strip())
    s = re.sub(r"[\W_]", "", name.casefold().translate(TRANS))
    s = re.sub(r"^(?:iaits|yaits|yajts|yats)", "yayts", s)
    return re.sub(r"^yaytse(?:geyt|geit|gate)$", "yaytsegate", s)


def version(text):
    m = VERSION.fullmatch(text.strip().replace(", ", ".").replace(",", "."))
    if not m:
        return ()
    nums = tuple(map(int, m[1].split(".")))
    return nums + (0,) * (4 - len(nums)) if any(nums) else ()


def fingerprint(path):
    st = os.lstat(path)
    if st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError(path)
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def package(path, main):
    """Only a self-contained, versioned PyInstaller directory. No adjacent user data."""
    stem = Path(main).stem.lower()
    names = {n.lower() for n in os.listdir(path)}
    if "_internal" not in names or names - {main.lower(), stem+"-core.exe", "recovery.ps1", "_internal"}:
        return None
    if not (Path(path)/"_internal").is_dir() or any(
            (Path(path)/n).is_dir() for n in names if n!="_internal"):
        return None
    total = 0
    signature = hashlib.sha256()
    stack = [path]
    while stack:
        folder = stack.pop()
        with os.scandir(folder) as entries:
            for e in sorted(entries, key=lambda f:f.name):
                ident = fingerprint(e.path)
                signature.update(repr((e.path, ident)).encode("utf8", "surrogatepass"))
                if e.is_dir(follow_symlinks=False):
                    stack.append(e.path)
                else:
                    total += ident[2]
    return total, signature.hexdigest()


def inventory(roots, info, status, installed, known=(), cache=None):
    # Reuse version resources only. Registration, running processes, package
    # contents and eligibility for deletion are always checked from scratch.
    def metadata(path, identity):
        if cache is None:
            return info(path)
        key = os.path.normcase(path)
        entry = cache.get(key)
        if (isinstance(entry, list) and len(entry)==2 and entry[0]==list(identity)
                and isinstance(entry[1],dict) and all(isinstance(v,str) for v in entry[1].values())):
            status["hits"] = status.get("hits",0)+1
            return entry[1]
        data = info(path)
        cache[key] = [list(identity), data]
        status["reads"] = status.get("reads",0)+1
        return data

    stack = [(r, False) for r in roots]
    rows = []
    while stack and not status["cancel"]:
        path, project = stack.pop()
        status["dirs"] += 1
        try:
            with os.scandir(path) as entries:
                entries = [e for e in entries if e.name.casefold().endswith((".exe",".bat"))
                           or e.name.casefold() in {"version.txt","app.py","pyproject.toml","package.json","cargo.toml",".sln"}
                           or e.is_dir(follow_symlinks=False)]
            names = {e.name.casefold():e for e in entries}
            project = project or bool(names.keys() & {".git", "pyproject.toml", "package.json", "cargo.toml", ".sln"})
            for e in entries:
                if e.name.casefold() in SKIP or not e.is_dir(follow_symlinks=False) or e.is_junction():
                    continue
                stack.append((e.path, project))
            build = bool(BUILD.fullmatch(os.path.basename(path)))
            app = installed.get(os.path.normcase(path))
            candidates = []
            for name,e in names.items():
                if not name.endswith(".exe") or name.startswith(("unins", "uninstall")) or not e.is_file(follow_symlinks=False):
                    continue
                if name.endswith(("-core.exe","helper.exe","crashreporter.exe","updater.exe")):
                    continue
                setup = bool(INSTALLER.search(name))
                if not (build or setup or app or os.path.normcase(path) in known or
                        key(Path(name).stem)==key(os.path.basename(path)) or VERSION.fullmatch(os.path.basename(path))):
                    continue
                identity = fingerprint(e.path)
                meta = metadata(e.path, identity)
                product = meta.get("ProductName") or (app or {}).get("name") or re.sub(INSTALLER, "", Path(name).stem)
                v = meta.get("ProductVersion") or meta.get("FileVersion") or (app or {}).get("version","")
                publisher = meta.get("CompanyName") or (app or {}).get("publisher","")
                if not product or len(key(product)) < 3 or key(product) in {"setup","installer","install","update","application","microsoftwindowsoperatingsystem","sfxlibrary"}:
                    continue
                if not v and not app and not setup:
                    continue
                candidates.append((setup, e, product, v, publisher, identity))
            # A launcher implemented as a script can have a newer version than its uninstaller.
            if "version.txt" in names and "app.py" in names and any(n.endswith(".bat") for n in names):
                f = names["version.txt"]
                if f.is_file(follow_symlinks=False) and f.stat().st_size < 80:
                    v = Path(f.path).read_text(encoding="utf-8-sig").strip()
                    if version(v):
                        meta = info(names["uninstall.exe"].path) if "uninstall.exe" in names else {}
                        candidates.append((False,names["app.py"],meta.get("ProductName") or os.path.basename(path),v,meta.get("CompanyName",""),fingerprint(names["app.py"].path)))
                        project = True
            for setup, e, product, v, pub, identity in candidates:
                kind = "installer" if setup else "build" if build else "app"
                rows.append(dict(path=e.path, folder=path, name=product, publisher=pub, version=v,
                                 size=identity[2], identity=identity, kind=kind, project=project,
                                 registered=bool(app), registration=(app or {}).get("id",""), stamp=int(identity[3]/1e9)))
        except (OSError, ValueError):
            status["denied"] += 1
    return rows


def release_scope(folder, value):
    """Separate installations stay separate. Collapse staging subfolders
    only inside the same explicitly versioned project build."""
    path = Path(folder)
    if version(value):
        for parent in path.parents:
            if parent.name.casefold() not in {".build","build","dist","releases"}:
                continue
            release = path.relative_to(parent).parts[0]
            m = re.search(r"(?i)(?:^|[ _.-])v?(\d+(?:\.\d+){1,3})$", release)
            if m and version(m[1])==version(value):
                return os.path.normcase(str(parent/release))
    return os.path.normcase(folder)


def consolidate(rows):
    buckets = defaultdict(list)
    for r in rows:
        number = version(r["version"])
        # Installers and independently registered instances can have different scopes.
        scope = release_scope(r["folder"],r["version"]) if r["project"] else os.path.normcase(r["folder"])
        if not number or r["kind"]=="installer":
            scope = r["path"]
        buckets[(scope,key(r["name"]),number,key(r["publisher"]),r["registration"],r["kind"])].append(r)
    for items in buckets.values():
        def rank(r):
            p = Path(r["path"])
            return (key(p.stem)!=key(r["name"]), "app" not in p.parts, -r["size"], r["path"].casefold())
        main = min(items,key=rank)
        main["files"] = [r["path"] for r in items]
        yield main


def groups(rows, active, status):
    families = defaultdict(list)
    for row in consolidate(rows):
        families[key(row["name"])].append(row)
    result = []
    for family, items in families.items():
        if len(items)<2 or status["cancel"]:
            continue
        publishers = {key(i["publisher"]) for i in items if i["publisher"]}
        buckets = defaultdict(list)
        for i in items:
            buckets[key(i["publisher"]) if len(publishers)>1 else ""].append(i)
        for group in buckets.values():
            if len(group)<2:
                continue
            for i in group:
                i["active"] = any(active(os.path.dirname(p)) for p in i["files"]) if i["kind"]!="installer" else active(i["path"])
            group.sort(key=lambda i:(version(i["version"]), i["active"], i["registered"],i["kind"]!="installer", i["stamp"]),reverse=True)
            for i in group:
                i.update(reason="review", action="", keep="")
                candidates = [j for j in group if j!=i and j["kind"]==i["kind"] and
                              (i["kind"]!="build" or os.path.dirname(i["folder"])==os.path.dirname(j["folder"]))]
                top = candidates[0] if candidates else None
                if i["active"]:
                    i["reason"]="active"
                elif i["registered"]:
                    i["reason"]="registered"
                    if (not i["project"] and i["kind"]=="app" and i["registration"] and version(i["version"])
                            and any(j["registered"] and j["registration"]!=i["registration"]
                                    and version(j["version"])>version(i["version"])
                                    and j["publisher"] and key(i["publisher"])==key(j["publisher"]) for j in candidates)):
                        i["uninstall"]=i["registration"]
                elif i["project"]:
                    i["reason"]="project"
                elif version(i["version"]) and (not top or version(i["version"]) > version(top["version"])):
                    i["reason"]="latest"
                elif top and version(i["version"]) and version(i["version"]) < version(top["version"]):
                    i["reason"]="older"
                    if not i["publisher"] or key(i["publisher"])!=key(top["publisher"]) or top["project"]:
                        continue
                    protected = {"program files", "program files (x86)", "appdata", "programdata", "common files",
                                 "backup", "backups", "recovery", ".build", "build", "windows.old"}
                    if (i["kind"]=="installer" and not protected.intersection(Path(i["folder"].lower()).parts)
                            and not any("backup" in part for part in Path(i["folder"].lower()).parts)
                            and re.sub(r"[\d._ -]","",Path(i["path"]).stem.casefold()) ==
                                re.sub(r"[\d._ -]","",Path(top["path"]).stem.casefold())):
                        i.update(action="file", keep=top["path"])
                    elif (i["kind"]=="build" and top["active"] and
                          Path(i["path"]).name.casefold()==Path(top["path"]).name.casefold()):
                        try:
                            check=package(i["folder"],Path(i["path"]).name)
                            if check:
                                i.update(action="folder",keep=top["path"],size=check[0],signature=check[1])
                        except OSError:
                            status["denied"]+=1
            if not any(version(i["version"]) for i in group):
                continue
            result.append(dict(name=group[0]["name"],publisher=next((i["publisher"] for i in group if i["publisher"]),""),items=group))
    return sorted(result,key=lambda g:(-sum(i["size"] for i in g["items"] if i["action"]),-len(g["items"]),g["name"]))
