"""DEP-04.5c: inspect and explicitly reconcile an interrupted initial install.

Never restart hardware, overwrite config/data, edit native recovery or
selection, remove units, roll back APT, or adopt unknown host effects.
"""
import fcntl
import json
import os
from pathlib import Path

from billy_runtime.storage import atomic_write, transaction
from tools import deploy_activate as act, deploy_backup as backup, deploy_host
from tools import deploy_import as imp, deploy_install as ins, deploy_prepare as prep

INTERRUPTED = ("preparing", "activating", "interrupted", "reconciling")
STEPS = ("seed-config", "prepare", "import-data", "activate", "verify", "activation-approval")


def identity(root, user, revision, record):
    prep.require(record.get("root") == str(root) and record.get("user") == user
                 and record.get("revision") == revision, "Foreign transaction receipt")


def optional_record(root, relative, user, revision):
    path = root / relative
    if not os.path.lexists(path):
        return None
    prep.require(path.resolve() == path, "Receipt has a symbolic-link ancestor")
    record = act.read_record(path)
    identity(root, user, revision, record)
    return record


def lock_status(path):
    """Read-only observation: do not create a missing lock or change its bytes."""
    if not os.path.lexists(path):
        return "absent"
    prep.require(path.resolve() == path, "Unsafe lock path")
    backup.private_file(path, os.getuid())
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return "busy"
        return "free"
    finally:
        os.close(fd)


def inspect(root, user, revision, query):
    root = Path(root)
    prep.owned_directory(root)
    record = ins.read_receipt(root)
    identity(root, user, revision, record)
    phases = {}
    for label, relative, allowed in (
        ("prepare", prep.RECEIPT, ("preparing", "prepared", "interrupted")),
        ("import", imp.RECEIPT, ("importing", "imported", "interrupted")),
        ("activation", act.RECEIPT, ("starting", "activated", "failed")),
    ):
        item = optional_record(root, relative, user, revision)
        phases[label] = ("absent" if item is None else
                         item["phase"] if item.get("phase") in allowed else "unknown")
    services = {}
    for name in deploy_host.UNITS + deploy_host.LEGACY:
        services[name] = {}
        for prop, allowed in (
            ("LoadState", ("loaded", "not-found", "masked", "error", "bad-setting")),
            ("ActiveState", ("active", "inactive", "failed", "activating", "deactivating", "reloading")),
            ("UnitFileState", ("enabled", "disabled", "masked", "static", "not-found",
                               "enabled-runtime", "masked-runtime", "indirect")),
        ):
            value = act.unit_state(query, name, prop)
            services[name][prop] = value if value in allowed else "unknown"
    return {
        "phase": record["phase"] if record.get("phase") in (*INTERRUPTED, "ready", "complete", "stopped") else "unknown",
        "step": record["step"] if record.get("step") in STEPS else "unknown",
        "receipts": phases, "services": services,
        "coordinator_lock": lock_status(root / (ins.RECEIPT + ".lock")),
        "native_operation_lock": lock_status(root / "state/software/operation.lock"),
        "managed_state_present": any(os.path.lexists(root / "state/software" / p)
                                     for p in ("selection.json", "job.json")),
        "physical_acceptance": False,
    }


def snapshot_flags(root, user, record, snapshot, source_revision):
    if record.get("mode") == "fresh":
        prep.require(snapshot is None and source_revision is None, "Fresh transaction has no backup")
        return ()
    prep.require(record.get("mode") == "backup" and snapshot is not None
                 and source_revision == record.get("source_revision"), "Supply original backup identity")
    _, digest = imp.verified(root, snapshot, user, source_revision)
    prep.require(digest == record.get("snapshot_sha256"), "Snapshot identity changed")
    return ("--backup", str(snapshot), "--backup-revision", source_revision,
            "--confirm-quiescent")


def imported_matches(root, user, revision, record):
    if record.get("mode") == "backup":
        imported = optional_record(root, imp.RECEIPT, user, revision)
        prep.require(imported is not None and imported.get("phase") == "imported"
                     and imported.get("snapshot_sha256") == record.get("snapshot_sha256")
                     and imported.get("source_revision") == record.get("source_revision"),
                     "Requested import has not completed")
    else:
        prep.require(record.get("mode") == "fresh", "Unknown installation mode")


def reconcile(root, user, revision, templates, query, action, *, snapshot=None,
              source_revision=None, run=ins.run_step, privileged=deploy_host.run_privileged):
    root = Path(root)
    prep.owned_directory(root)
    path = root / ins.RECEIPT
    # Existing transaction evidence only; never create an orphan coordinator.
    backup.private_file(root / (ins.RECEIPT + ".lock"), os.getuid())
    prep.require(action in ("resume-preparation", "finalize", "stop"), "Unknown recovery action")
    with transaction(path):
        record = ins.read_receipt(root)
        identity(root, user, revision, record)
        prep.require(record.get("phase") in INTERRUPTED and record.get("step") in STEPS,
                     "No interrupted install transaction")
        prep.require(not any(os.path.lexists(root / "state/software" / p)
                             for p in ("selection.json", "job.json")),
                     "Native managed software state requires separate review")
        prep.require(lock_status(root / "state/software/operation.lock") != "busy",
                     "Native operation is still running")
        activated = optional_record(root, act.RECEIPT, user, revision)
        prepared = optional_record(root, prep.RECEIPT, user, revision)

        def save(phase, step=None):
            record["phase"] = phase
            if step is not None:
                record["step"] = step
            atomic_write(path, json.dumps(record))

        def step(command, flags=(), *, prepared=False, expect=None):
            result = run(root, user, revision, command, flags, prepared=prepared)
            prep.require(expect is None or result.get("phase") == expect,
                         "Reconciliation phase did not pass")
            return result

        if action == "resume-preparation":
            prep.require(record["step"] in ("seed-config", "prepare", "import-data")
                         and activated is None and not os.path.lexists(root / "state/recovery"),
                         "Activation/recovery evidence prevents preparation retry")
            flags = snapshot_flags(root, user, record, snapshot, source_revision)
            if prepared is None:
                prep.require(not any(os.path.lexists(root / p) for p in ("state", "venv", "private")),
                             "Partial host preparation requires manual reconciliation")
                deploy_host.absent_units(query, Path("/etc/systemd/system"))
                deploy_host.native_host_preflight(user)
            else:
                prep.require(prepared.get("phase") == "prepared",
                             "Interrupted native package/host preparation requires manual review")
                prep.service_contract(root, templates, query)
            save("reconciling")
            try:
                if prepared is None and flags:
                    save("reconciling", "seed-config")
                    step("seed-config", flags, expect="config-seeded")
                save("reconciling", "prepare")
                step("prepare", ("--confirm-quiescent", "--confirm-host-reviewed"), expect="prepared")
                if flags:
                    save("reconciling", "import-data")
                    step("import-data", flags, prepared=True, expect="imported")
                imported_matches(root, user, revision, record)
                save("ready", "activation-approval")
            except BaseException:
                save("interrupted")
                raise
            return {"phase": "ready", "activation_required": True, "physical_acceptance": False}

        prep.require(snapshot is None and source_revision is None,
                     "Backup options apply only to preparation resume")
        prep.require(record["step"] in ("activate", "verify") and prepared is not None
                     and prepared.get("phase") == "prepared" and activated is not None,
                     "No owned activation transaction to reconcile")
        prep.require(prepared.get("unit_sha256") == deploy_host.unit_hashes(templates),
                     "Prepared unit identity differs")
        # Existing native lock and directories only. Verify ownership before
        # making any privileged calls; neither action can start a worker.
        for directory in (root / "state", root / "state/software", root / "state/deployment"):
            prep.owned_directory(directory)
        backup.private_file(root / "state/software/operation.lock", os.getuid())
        with prep.operation_lock(root):
            prep.require(not any(os.path.lexists(root / "state/software" / p)
                                 for p in ("selection.json", "job.json")),
                         "Native software state appeared")
            if action == "finalize":
                prep.require(activated.get("phase") == "activated",
                             "Activation was not completed; do not restart automatically")
                imported_matches(root, user, revision, record)
                save("reconciling", "verify")
                try:
                    result = step("verify", ("--initial-baseline",), prepared=True)
                    prep.require(result.get("runtime_healthy") is True, "Runtime not verified")
                    save("complete", "verify")
                except BaseException:
                    save("interrupted")
                    raise
                return {"phase": "complete", "runtime_healthy": True, "physical_acceptance": False}
            prep.require(activated.get("phase") in ("starting", "activated", "failed"),
                         "Unrecognized activation evidence")
            prep.service_contract(root, templates, query, workers_active=None, workers_enabled=None)
            save("reconciling")
            try:
                stopped = act.stop_and_disable(query, privileged)
                prep.require(stopped, "Service shutdown not confirmed")
                prep.service_contract(root, templates, query)
                # Terminal stopped receipt: native recovery and activation
                # evidence remain intact. No blind restart is permitted.
                save("stopped")
            except BaseException:
                save("interrupted")
                raise
            return {"phase": "stopped", "stopped_and_disabled": True,
                    "manual_recovery_required": True, "physical_acceptance": False}
