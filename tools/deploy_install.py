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


# Only exact reviewed messages may cross the private subprocess boundary.
# Never interpolate arbitrary exception text, configuration values or child logs.
SAFE_REASONS = {
    "Unsafe deployment directory": "unsafe-directory-permissions",
    "File is writable by group/other": "unsafe-file-permissions",
    "Unexpected file owner": "unexpected-file-owner",
    "Configuration must have mode 0600": "unsafe-config-permissions",
    "Existing data or source asset differs": "data-conflict",
    "New private destination is not Git-ignored; review separately": "unignored-data",
    "Existing private destination is not Git-ignored": "unignored-data",
    "Existing native host artifact requires review": "host-artifact-conflict",
    "Native host artifacts changed; reconcile before reuse": "host-artifact-drift",
    "Host artifacts differ from preparation": "host-artifact-drift",
    "Unexpected effective service state": "service-state-mismatch",
    "Interpreter prefix or native configuration validation failed": "environment-or-config-invalid",
    "Native package verification failed": "package-verification-failed",
    "Preliminary installation plan blocked": "preflight-blocked",
    "Preflight blocked": "preflight-blocked",
    "Interrupted installation requires explicit reconciliation": "reconciliation-required",
}
DIAGNOSTIC_PREFIX = "Deployment diagnostic: "
PHASES = {"plan", "seed-config", "prepare", "import-data", "activate", "verify"}


class PhaseFailure(ValueError):
    def __init__(self, phase, reason):
        self.phase = phase if phase in PHASES else "unknown"
        self.reason = reason if reason in set(SAFE_REASONS.values()) | {
            "child-failed", "invalid-child-response", "preflight-blocked"
        } else "child-failed"
        super().__init__("Installation phase failed: " + self.phase + " (" + self.reason + ")")


def diagnostic(error):
    """Fixed reason codes only; unknown exceptions remain private."""
    if isinstance(error, PhaseFailure):
        return error.phase + ": " + error.reason
    if isinstance(error, ValueError):
        return SAFE_REASONS.get(str(error), "validation-failed")
    return "operation-failed"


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
    if result.returncode != 0:
        reason = "child-failed"
        for line in result.stderr.splitlines():
            if line.startswith(DIAGNOSTIC_PREFIX):
                value = line[len(DIAGNOSTIC_PREFIX):]
                if value in SAFE_REASONS.values():
                    reason = value
        raise PhaseFailure(command, reason)
    try:
        payload = json.loads(result.stdout)
    except (ValueError, TypeError):
        raise PhaseFailure(command, "invalid-child-response") from None
    if not isinstance(payload, dict):
        raise PhaseFailure(command, "invalid-child-response")
    if command == "plan" and payload.get("preliminary_checks_pass") is not True:
        raise PhaseFailure(command, "preflight-blocked")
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
