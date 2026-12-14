"""Private application-data snapshots for DEP-04; no live restore.

Operator must quiesce all writers. This is not a host/SD recovery image.
Use only a trusted service account and a private, local destination.
"""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

DATA = (".env", "persona.ini", "profiles", "personas", "knowledge",
        "custom_songs", "models", "wakewords", "private",
        "sounds/wake-up/custom", "sounds/response-history",
        "state/last_song.json", "news_sources.json")
# Native software/recovery/absolute-path metadata is intentionally excluded.
FILE_DATA = {".env", "persona.ini", "state/last_song.json", "news_sources.json"}
SCHEMA = 1
BUFFER = 1024 * 1024


def fail():
    # No private filenames, values or underlying exception details in CLI.
    raise ValueError("Private snapshot validation failed")


def canonical(path):
    path = Path(path)
    if not path.is_absolute() or path.resolve() != path:
        fail()
    return path


def owned(info, uid):
    if info.st_uid != uid:
        fail()


def private_dir(path, uid):
    info = path.lstat()
    owned(info, uid)
    if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700:
        fail()


def private_file(path, uid):
    info = path.lstat()
    owned(info, uid)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600):
        fail()
    return info


def outside(root, path):
    root, path = canonical(root), canonical(path)
    if path == root or path.is_relative_to(root) or root.is_relative_to(path):
        fail()
    if any(os.path.lexists(p / ".git") for p in (path, *path.parents)):
        fail()
    return path


def new_directory(root, path, uid):
    path = outside(root, path)
    private_dir(path.parent, uid)
    path.mkdir(mode=0o700)  # exclusive; never overwrite or adopt
    path.chmod(0o700)
    return path


def signature(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns, info.st_mode, info.st_uid, info.st_gid, info.st_nlink)


def read_regular(path, uid, *, target=None, private=False):
    before = path.lstat()
    owned(before, uid)
    if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
            or (private and stat.S_IMODE(before.st_mode) != 0o600)):
        fail()
    digest = hashlib.sha256()
    size = 0
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as src:
        if signature(os.fstat(src.fileno())) != signature(before):
            fail()
        out = None
        try:
            if target is not None:
                out = os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT |
                                       os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb")
                os.fchmod(out.fileno(), 0o600)
            while chunk := src.read(BUFFER):
                size += len(chunk)
                digest.update(chunk)
                if out is not None:
                    out.write(chunk)
            if out is not None:
                out.flush()
                os.fsync(out.fileno())
            if (size != before.st_size or signature(os.fstat(src.fileno())) != signature(before)
                    or signature(path.lstat()) != signature(before)):
                fail()
        finally:
            if out is not None:
                out.close()
    return {"type": "file", "size": size, "sha256": digest.hexdigest()}


def make_dir(path):
    path.mkdir(mode=0o700)
    path.chmod(0o700)


def copy_entry(source, target, uid, original, relative):
    if source.resolve() != source:
        fail()
    info = source.lstat()
    owned(info, uid)
    original[relative] = {"mode": stat.S_IMODE(info.st_mode),
                          "uid": info.st_uid, "gid": info.st_gid}
    if stat.S_ISDIR(info.st_mode):
        make_dir(target)
        for child in sorted(source.iterdir()):
            copy_entry(child, target / child.name, uid, original,
                       relative + "/" + child.name)
        if signature(source.lstat()) != signature(info):
            fail()
    else:
        read_regular(source, uid, target=target)


def ensure_parents(base, relative, uid):
    parent = base
    for part in Path(relative).parts[:-1]:
        parent = parent / part
        if not os.path.lexists(parent):
            make_dir(parent)
        private_dir(parent, uid)


def allowed(relative):
    # Only exact approved paths, their descendants, and structural ancestors.
    return any(relative == name or relative.startswith(name + "/")
               or name.startswith(relative + "/") for name in DATA)


def scan(base, uid):
    """Reconstruct the exact private tree; reject links, extras and special files."""
    private_dir(base, uid)
    records = {}

    def walk(folder):
        before = folder.lstat()
        for child in sorted(folder.iterdir()):
            name = child.relative_to(base).as_posix()
            if not allowed(name) or any(name.startswith(p + "/") for p in FILE_DATA):
                fail()
            if child.resolve() != child:
                fail()
            info = child.lstat()
            owned(info, uid)
            if stat.S_ISDIR(info.st_mode):
                if name in FILE_DATA:
                    fail()
                private_dir(child, uid)
                records[name] = {"type": "directory"}
                walk(child)
            else:
                # Ancestors such as state/ cannot be files.
                if any(path.startswith(name + "/") for path in DATA) or (name in DATA and name not in FILE_DATA):
                    fail()
                records[name] = read_regular(child, uid, private=True)
        if signature(folder.lstat()) != signature(before):
            fail()

    walk(base)
    if records.get(".env", {}).get("type") != "file":
        fail()
    return records


def write_private(path, content):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                           os.O_NOFOLLOW, 0o600), "wb") as out:
        os.fchmod(out.fileno(), 0o600)
        out.write(content)
        out.flush()
        os.fsync(out.fileno())


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def sync_tree(base):
    for folder, _, _ in os.walk(base, topdown=False, followlinks=False):
        sync_dir(Path(folder))


def check_identity(root, user, revision, uid):
    root = canonical(root)
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]*", user) or user == "root":
        fail()
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        fail()
    if uid != os.getuid() or uid == 0:
        fail()
    return root


def read_control(path, uid):
    before = private_file(path, uid)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as src:
        if signature(os.fstat(src.fileno())) != signature(before):
            fail()
        data = src.read()
        if signature(os.fstat(src.fileno())) != signature(before):
            fail()
    return data


def verify(root, backup, user, revision, uid):
    root = check_identity(root, user, revision, uid)
    backup = outside(root, backup)
    private_dir(backup, uid)
    if {p.name for p in backup.iterdir()} != {"data", "manifest.json", ".complete"}:
        fail()
    raw = read_control(backup / "manifest.json", uid)
    marker = read_control(backup / ".complete", uid)
    if marker != (hashlib.sha256(raw).hexdigest() + "\n").encode():
        fail()
    manifest = json.loads(raw)
    if (not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA
            or manifest.get("source_root") != str(root)
            or manifest.get("source_revision") != revision
            or manifest.get("service_user") != user
            or manifest.get("uid") != uid):
        fail()
    if manifest.get("records") != scan(backup / "data", uid):
        fail()
    return manifest


def create(root, backup, user, revision, uid):
    root = check_identity(root, user, revision, uid)
    info = root.lstat()
    owned(info, uid)
    if not stat.S_ISDIR(info.st_mode):
        fail()
    # A failed snapshot remains explicitly incomplete; no destructive cleanup.
    backup = new_directory(root, backup, uid)
    data = backup / "data"
    make_dir(data)
    original = {}
    for relative in DATA:
        source = root / relative
        # Inspect all existing ancestors even if the leaf is absent.
        parent = root
        for part in Path(relative).parts[:-1]:
            parent = parent / part
            if not os.path.lexists(parent):
                break
            info = parent.lstat()
            owned(info, uid)
            if not stat.S_ISDIR(info.st_mode):
                fail()
        if not os.path.lexists(source):
            continue
        if (relative in FILE_DATA) != stat.S_ISREG(source.lstat().st_mode):
            fail()
        ensure_parents(data, relative, uid)
        copy_entry(source, data / relative, uid, original, relative)
    records = scan(data, uid)
    manifest = {"schema": SCHEMA, "source_root": str(root),
                "source_revision": revision, "service_user": user, "uid": uid,
                "records": records, "original_metadata": original}
    raw = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    write_private(backup / "manifest.json", raw)
    sync_tree(backup)
    write_private(backup / ".complete", (hashlib.sha256(raw).hexdigest() + "\n").encode())
    sync_dir(backup)
    sync_dir(backup.parent)
    return verify(root, backup, user, revision, uid)


def stage(root, backup, destination, user, revision, uid):
    """Verify before creating an independent staging directory, never apply it."""
    manifest = verify(root, backup, user, revision, uid)
    backup = canonical(backup)
    destination = outside(root, destination)
    if destination.is_relative_to(backup) or backup.is_relative_to(destination):
        fail()
    destination = new_directory(root, destination, uid)
    source = backup / "data"
    original = {}
    for child in sorted(source.iterdir()):
        copy_entry(child, destination / child.name, uid, original, child.name)
    if scan(destination, uid) != manifest["records"]:
        fail()
    sync_tree(destination)
    sync_dir(destination.parent)
    # Detect changes in backup during staging; no runtime or service calls.
    if verify(root, backup, user, revision, uid)["records"] != manifest["records"]:
        fail()
    return manifest


def summary(manifest):
    files = [r for r in manifest["records"].values() if r["type"] == "file"]
    return {"file_count": len(files), "bytes": sum(r["size"] for r in files),
            "integrity_verified": True, "live_restore": False,
            "independent_host_backup_required": True}
