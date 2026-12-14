"""DEP-04.5a: import verified private data into a reviewed, inactive clean root.

Same-root reinstall only. The backup's original source SHA is independent of
the new checkout SHA. Never import native runtime metadata or private devices.
No live restore, service changes, configuration overwrite or release switch.
"""
import hashlib
import json
import os
from pathlib import Path

from billy_runtime.storage import atomic_write
from tools import deploy_backup as backup, deploy_prepare as prep, deploy_host

RECEIPT = "state/deployment/import.json"


def verified(root, snapshot, user, source_revision):
    manifest = backup.verify(root, snapshot, user, source_revision, os.getuid())
    identity = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    return manifest["records"], identity


def seed_config(root, snapshot, user, source_revision, query):
    """Exclusive pre-bootstrap .env seed; native full validation occurs in prepare."""
    root, snapshot = Path(root), Path(snapshot)
    records, identity = verified(root, snapshot, user, source_revision)
    prep.owned_directory(root)
    deploy_host.absent_units(query, Path("/etc/systemd/system"))
    prep.require(not any(os.path.lexists(root / name) for name in ("state", "venv", "private")),
                 "Config seeding requires a clean inactive root")
    target = root / ".env"
    if os.path.lexists(target):
        prep.require(prep.private_config(root) == records[".env"]["sha256"],
                     "Existing configuration differs; never overwrite")
    else:
        prep.require(query(["git", "check-ignore", "-q", "--", ".env"], cwd=root) == "",
                     "Configuration destination must be Git-ignored")
        backup.read_regular(snapshot / "data/.env", os.getuid(), target=target, private=True)
        backup.sync_dir(root)
    prep.require(prep.private_config(root) == records[".env"]["sha256"]
                 and verified(root, snapshot, user, source_revision)[1] == identity,
                 "Configuration or snapshot changed")
    prep.package_policy(root)
    return {"phase": "config-seeded", "native_full_validation": False, "activated": False}


def import_entries(root, records, query):
    """Check every destination before writing any payload. Never replace defaults."""
    from billy_runtime import updates
    allowed = (set(updates.SHARED) - {"state"}) | {"persona.ini", "state/last_song.json", "news_sources.json"}
    directories, files = [], []
    preserved = 0
    for relative, record in sorted(records.items()):
        if relative in (".env", "state"):
            continue
        if relative == "private" or relative.startswith("private/"):
            preserved += record["type"] == "file"
            continue
        # Every leaf must belong to an explicit permitted native shared path.
        if not any(relative == p or relative.startswith(p + "/")
                   or (record["type"] == "directory" and p.startswith(relative + "/"))
                   for p in allowed):
            raise ValueError("Unclassified snapshot path")
        target = root / relative
        prep.require(target.resolve() == target, "Symbolic-link destination")
        if record["type"] == "directory":
            if os.path.lexists(target):
                prep.owned_directory(target)
            else:
                directories.append(target)
            continue
        if os.path.lexists(target):
            prep.regular(target, os.getuid())
            actual = backup.read_regular(target, os.getuid())
            prep.require(actual == record, "Existing data or source asset differs")
            tracked = query(["git", "ls-files", "--error-unmatch", "--", relative], cwd=root)
            if tracked != relative:
                backup.private_file(target, os.getuid())
                prep.require(query(["git", "check-ignore", "-q", "--", relative], cwd=root) == "",
                             "Existing private destination is not Git-ignored")
        else:
            prep.require(query(["git", "check-ignore", "-q", "--", relative], cwd=root) == "",
                         "New private destination is not Git-ignored; review separately")
            files.append((relative, target, record))
    return directories, files, preserved


def import_data(root, snapshot, user, revision, source_revision, templates, query):
    """After prepare, before activate. Retry only the identical verified snapshot.

    No legacy state directory, software selection, environment or native recovery
    files copied. Incomplete import receipt blocks initial activation.
    """
    from tools import deploy_activate
    root, snapshot = Path(root), Path(snapshot)
    records, identity = verified(root, snapshot, user, source_revision)
    prep.owned_directory(root / "state/deployment")
    path = root / RECEIPT
    with prep.operation_lock(root):
        prep.require(not os.path.lexists(root / deploy_activate.RECEIPT)
                     and not os.path.lexists(root / "state/recovery"),
                     "Import is restricted to unactivated prepared installations")
        digest = deploy_activate.validate_prepared(root, user, revision, templates)
        prep.service_contract(root, templates, query)
        prep.require(digest == records[".env"]["sha256"],
                     "Prepared config differs from snapshot; review migration separately")
        record = {"schema": 1, "root": str(root), "user": user,
                  "revision": revision, "source_revision": source_revision,
                  "snapshot_sha256": identity, "config_sha256": digest}
        if os.path.lexists(path):
            prior = deploy_activate.read_record(path)
            prep.require(all(prior.get(k) == v for k, v in record.items())
                         and prior.get("phase") in ("importing", "interrupted", "imported"),
                         "Different or foreign import transaction")
        record["phase"] = "importing"
        atomic_write(path, json.dumps(record))
        try:
            directories, files, preserved = import_entries(root, records, query)
            for directory in sorted(directories, key=lambda p: len(p.parts)):
                # Structural ancestors can already exist; never follow links.
                prep.require(directory.resolve() == directory, "Destination changed")
                if not os.path.lexists(directory):
                    backup.make_dir(directory)
                    backup.sync_dir(directory.parent)
                prep.owned_directory(directory)
            for relative, target, expected in files:
                prep.owned_directory(target.parent)
                prep.require(target.resolve() == target, "Destination changed")
                actual = backup.read_regular(snapshot / "data" / relative, os.getuid(),
                                             target=target, private=True)
                prep.require(actual == expected, "Snapshot changed while copying")
                backup.sync_dir(target.parent)
            missing_dirs, missing_files, _ = import_entries(root, records, query)
            prep.require(not missing_dirs and not missing_files
                         and verified(root, snapshot, user, source_revision)[1] == identity
                         and prep.private_config(root) == digest,
                         "Final data import verification failed")
            record["phase"] = "imported"
            atomic_write(path, json.dumps(record))
        except BaseException:
            record["phase"] = "interrupted"
            atomic_write(path, json.dumps(record))
            raise
    return {"phase": "imported", "private_extension_files_retained_in_backup": preserved,
            "activated": False}
