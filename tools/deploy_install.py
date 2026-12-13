"""DEP-04.5b: compose existing deployment commands, not a new runtime.

The checkout and independent recovery backup already exist. Initial install
is deliberately split at the hardware approval boundary. No host cleanup,
live replacement, or automatic interrupted transaction recovery.
"""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys

from billy_runtime.storage import atomic_write, transaction
from tools import deploy_backup as backup, deploy_import, deploy_prepare as prep

# Git-ignored, outside state/ so first preparation can still require no state.
RECEIPT = ".env.deploy-install.json"


def read_receipt(root):
    path = root / RECEIPT
    backup.private_file(path, os.getuid())
    value = json.loads(path.read_text())
    prep.require(isinstance(value, dict) and value.get("schema") == 1,
                 "Invalid install receipt")
    return value


def run_step(root, user, revision, command, flags=(), *, prepared=False):
    """Call the existing CLI, including its phase-specific checks.

    Post-prepare commands must execute in the stable bootstrap interpreter.
    Do not expose child stdout/stderr on failure (it may contain private data).
    """
    python = root / "venv/bin/python" if prepared else Path(sys.executable)
    args = [str(python), "-B", str(root / "tools/deploy.py"), command,
            "--root", str(root), "--user", user, "--revision", revision, *flags]
    result = subprocess.run(args, cwd=root, capture_output=True, text=True,
                            env={k: v for k, v in os.environ.items()
                                 if not k.startswith(("BILLY_", "PYTHON"))},
                            check=False)
    prep.require(result.returncode == 0, "Installation phase failed: " + command)
    payload = json.loads(result.stdout)
    prep.require(isinstance(payload, dict), "Invalid phase result")
    return payload


def install(root, user, revision, query, *, snapshot=None, source_revision=None,
            fresh=False, hardware_reviewed=False, run=run_step):
    """Prepare/import first; a subsequent invocation can authorize activation.

    Explicit host approval and quiescence are checked by the CLI. This
    orchestration lock is distinct from the native operation lock, which
    each existing mutating phase acquires independently.
    """
    root = Path(root)
    prep.owned_directory(root)
    prep.require((fresh and snapshot is None and source_revision is None)
                 or (not fresh and snapshot is not None and source_revision is not None),
                 "Choose a fresh install or a verified backup")
    path = root / RECEIPT
    lock = root / (RECEIPT + ".lock")
    for item in (path, lock):
        prep.require(query(["git", "check-ignore", "-q", "--", item.name], cwd=root) == "",
                     "Installation evidence must be Git-ignored")
        if os.path.lexists(item):
            backup.private_file(item, os.getuid())
    with transaction(path):
        intent = {"schema": 1, "root": str(root), "user": user,
                  "revision": revision, "mode": "fresh" if fresh else "backup",
                  "source_revision": source_revision}
        if not fresh:
            _, identity = deploy_import.verified(root, snapshot, user, source_revision)
            intent["snapshot_sha256"] = identity
        prior = read_receipt(root) if os.path.lexists(path) else None
        flags = ("--backup", str(snapshot), "--backup-revision", source_revision,
                 "--confirm-quiescent") if not fresh else ()

        def step(command, args=(), *, prepared=False):
            print("Install phase: " + command, file=sys.stderr, flush=True)
            return run(root, user, revision, command, args, prepared=prepared)

        def save(phase, stage):
            atomic_write(path, json.dumps({**intent, "phase": phase, "step": stage}))

        if prior is not None:
            prep.require(all(prior.get(k) == v for k, v in intent.items()),
                         "Installation identity changed")
            if prior.get("phase") == "complete":
                result = step("verify", prepared=True)
                prep.require(result.get("runtime_healthy") is True, "Runtime not verified")
                return {"phase": "complete", "runtime_healthy": True,
                        "physical_acceptance": False, "reused": True}
            prep.require(prior.get("phase") == "ready",
                         "Interrupted installation requires explicit reconciliation")
            if not hardware_reviewed:
                return {"phase": "ready", "activation_required": True,
                        "physical_acceptance": False}
        else:
            prep.require(not hardware_reviewed,
                         "Hardware approval must follow successful preparation")
            plan = step("plan")
            prep.require(plan.get("preliminary_checks_pass") is True,
                         "Preliminary installation plan blocked")
            prep.require(not any(os.path.lexists(root / p) for p in ("state", "venv", "private")),
                         "Initial install requires clean root and no inherited runtime")
            if fresh:
                prep.private_config(root)
                prep.package_policy(root)
            stage = "seed-config" if not fresh else "prepare"
            save("preparing", stage)
            try:
                if not fresh:
                    result = step("seed-config", flags)
                    prep.require(result.get("phase") == "config-seeded", "Config seed failed")
                stage = "prepare"
                save("preparing", stage)
                result = step("prepare", ("--confirm-quiescent", "--confirm-host-reviewed"))
                prep.require(result.get("phase") == "prepared", "Preparation failed")
                if not fresh:
                    stage = "import-data"
                    save("preparing", stage)
                    result = step("import-data", flags, prepared=True)
                    prep.require(result.get("phase") == "imported", "Data import failed")
                save("ready", "activation-approval")
            except BaseException:
                save("interrupted", stage)
                raise
            return {"phase": "ready", "activation_required": True,
                    "physical_acceptance": False}

        # Only a separate invocation, after the durable ready receipt, may
        # authorize hardware. Revalidate the requested backup before starting.
        stage = "import-data" if not fresh else "activate"
        save("activating", stage)
        try:
            if not fresh:
                result = step("import-data", flags, prepared=True)
                prep.require(result.get("phase") == "imported", "Data import failed")
            stage = "activate"
            save("activating", stage)
            result = step("activate", ("--confirm-quiescent", "--confirm-hardware-reviewed"),
                          prepared=True)
            prep.require(result.get("phase") == "activated"
                         and result.get("runtime_healthy") is True, "Activation failed")
            stage = "verify"
            save("activating", stage)
            result = step("verify", ("--initial-baseline",), prepared=True)
            prep.require(result.get("runtime_healthy") is True, "Final verification failed")
            save("complete", "verify")
        except BaseException:
            save("interrupted", stage)
            raise
        return {"phase": "complete", "runtime_healthy": True,
                "physical_acceptance": False, "reused": False}


def activation_gate(root, user, revision):
    """Prevent standalone activation from skipping a recorded install import."""
    path = root / RECEIPT
    if not os.path.lexists(path):
        return
    record = read_receipt(root)
    # A stale activating receipt is not permission to start. The parent
    # must still hold the native storage.transaction orchestration lock.
    lock = root / (RECEIPT + ".lock")
    backup.private_file(lock, os.getuid())
    fd = os.open(lock, os.O_RDWR | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            raise ValueError("Install coordinator is not active; reconcile first")
    finally:
        os.close(fd)
    prep.require(record.get("root") == str(root) and record.get("user") == user
                 and record.get("revision") == revision
                 and record.get("phase") == "activating" and record.get("step") == "activate",
                 "Install transaction must authorize activation")
    if record.get("mode") == "backup":
        from tools.deploy_activate import read_record
        imported = read_record(root / deploy_import.RECEIPT)
        prep.require(imported.get("phase") == "imported"
                     and imported.get("snapshot_sha256") == record.get("snapshot_sha256")
                     and imported.get("source_revision") == record.get("source_revision"),
                     "Requested backup import is not complete")
    else:
        prep.require(record.get("mode") == "fresh", "Invalid installation mode")
