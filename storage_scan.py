"""Поиск по именам и инвентаризация остатков. Обход не пишет на диск и не раскрывает ссылки."""
import os
import re
import stat


def key(s):
    return re.sub(r"[\W_]+", "", s.casefold())


def inside(path, root):
    path, root = os.path.normcase(path), os.path.normcase(root)
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


SUFFIXES = ("cache", "caches", "data", "userdata", "config", "settings", "logs", "updater",
            "backup", "updates", "profiles", "profile", "crashreports", "localstorage", "temp")
BASE_NAMES = {"cache", "default", "config", "system", "portable", "backup", "profiles", "settings",
              "public", "local", "roaming", "appdata", "users", "documents", "common", "savedgames",
              "desktop", "downloads", "music", "pictures", "videos", "games", "plugins", "logs",
              "resources", "runtime", "bin", "shared", "adobe", "google", "mozilla", "apple", "steamapps"}


class Matcher:
    def __init__(self, names, publisher, blocked=()):
        self.names = {key(s) for s in names if len(key(s)) >= 3} - BASE_NAMES - set(blocked)
        self.publisher = key(publisher)
        self.aliases = self.names | {n + tail for n in self.names for tail in SUFFIXES}
        self.aliases.update(self.publisher + n for n in self.names)
        if self.publisher in BASE_NAMES:
            self.aliases.discard(self.publisher)
        self.prefixes = tuple(sorted({s[:3] for s in self.aliases}))

    def match(self, name, directory):
        # Сначала дешёвый фильтр для миллионов файлов. Учитываем .имя, .имя.rc и скрытые объекты.
        if not self.prefixes:
            return False
        plain = name.lstrip("._- ").casefold()
        if plain[:3].isalnum() and not plain.startswith(self.prefixes):
            return False
        if not directory:
            plain = os.path.splitext(plain)[0]
        token = key(plain)
        return token in self.aliases or (not directory and any(token == n + "exe" for n in self.names))


def discover(matcher, roots, adjacent):
    """Проверяем и папки издателей. Не следуем за перенаправлениями и не требуем видимости в Проводнике."""
    found = {}
    pending = [(p, False) for p in roots] + [(p, True) for p in adjacent]
    seen = set()
    while pending:
        root, nested = pending.pop()
        if not root or (os.path.normcase(root), nested) in seen:
            continue
        seen.add((os.path.normcase(root), nested))
        if os.path.normcase(os.path.realpath(root)) != os.path.normcase(root):
            continue
        try:
            with os.scandir(root) as entries:
                for e in entries:
                    try:
                        if not e.is_dir(follow_symlinks=False) or e.is_junction():
                            continue
                        if matcher.match(e.name, True):
                            found[os.path.normcase(e.path)] = e.path
                        elif not nested and matcher.publisher and key(e.name) == matcher.publisher:
                            pending.append((e.path, True))
                    except OSError:
                        continue
        except OSError:
            continue
    return list(found.values())


def audit(roots, matcher, known, job, adjacent=()):
    """Суммируем каждый путь один раз. Вложенное относится к верхнему совпавшему каталогу."""
    items = []
    stats = dict(items=items, denied=0, skipped=0, scanned=0, cancelled=False, errors=[])
    known = {os.path.normcase(k): v for k, v in known.items()}
    adjacent = {os.path.normcase(p) for p in adjacent}
    neighbors = []
    stack = [(root, None) for root in roots]

    def denied(path):
        stats["denied"] += 1
        if len(stats["errors"]) < 5:
            stats["errors"].append(path)

    while stack:
        if job.cancel:
            stats["cancelled"] = True
            break
        path, owner = stack.pop()
        nearby = os.path.normcase(path) in adjacent
        stats["scanned"] += 1
        job.file, job.scanned = path, stats["scanned"]
        try:
            with os.scandir(path) as entries:
                for e in entries:
                    if job.cancel:
                        stats["cancelled"] = True
                        break
                    try:
                        s = e.stat(follow_symlinks=False)
                    except OSError:
                        denied(e.path)
                        continue
                    flags = s.st_file_attributes
                    if flags & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                        stats["skipped"] += 1
                        continue
                    folder = bool(flags & stat.FILE_ATTRIBUTE_DIRECTORY)
                    row = owner
                    if row is None or row["kind"] == "nearby":
                        kind = known.get(os.path.normcase(e.path))
                        if kind or matcher.match(e.name, folder):
                            row = dict(path=e.path, size=0, files=0, folder=folder,
                                       hidden=bool(flags & stat.FILE_ATTRIBUTE_HIDDEN),
                                       kind=kind or ("possible" if folder else "file"))
                            items.append(row)
                        elif nearby and (flags & stat.FILE_ATTRIBUTE_HIDDEN or e.name.startswith(".")):
                            row = dict(path=e.path, size=0, files=0, folder=folder, hidden=True, kind="nearby")
                            neighbors.append(row)
                    if folder:
                        stack.append((e.path, row))
                    elif row is not None:
                        row["size"] += s.st_size
                        row["files"] += 1
        except OSError:
            denied(path)
    items.sort(key=lambda i: -i["size"])
    stats["size"] = sum(i["size"] for i in items)
    stats["nearby"] = sorted(neighbors, key=lambda i: -i["size"])
    return stats
