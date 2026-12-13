"""DEP-04.4: explicitly authorized initial baseline activation and verification.

Requires the prepared bootstrap interpreter. Never edits configuration or
software selection, approves recovery, enables Wi-Fi checking or deploys
from CI. Physical acceptance remains an operator responsibility.
"""
import json
import os
from pathlib import Path
import signal
import sys
import time

from billy_runtime.storage import atomic_write, runtime_directory
from tools import deploy_host, deploy_prepare as prep

WORKERS = deploy_host.WORKERS
RECEIPT = "state/deployment/activation.json"


def read_record(path):
    info = prep.regular(path, os.getuid())
    prep.require(info.st_mode & 0o777 == 0o600, "Unsafe receipt permissions")
    value = json.loads(path.read_text())
    prep.require(isinstance(value, dict), "Invalid receipt")
    return value


def native_configuration(root, candidate):
    # Must use the actual prepared interpreter, never system Python.
    prep.require(Path(sys.prefix).resolve() == candidate and sys.version_info[:2] == (3, 13),
                 "Run with the prepared root/venv/bin/python interpreter")
    prep.validate_pilot_configuration(root, require_gpio=True)
    # Physical pinmux, audio and wiring are not inferred from static validation.


def baseline_only(root):
    from billy_runtime import updates
    for name in ("selection.json", "job.json"):
        prep.require(not os.path.lexists(updates.directory(root) / name),
                     "Existing managed release state requires separate review")


def validate_prepared(root, user, revision, templates):
    record = read_record(root / prep.RECEIPT)
    digest = prep.private_config(root)
    prep.require(record.get("phase") == "prepared" and record.get("root") == str(root)
                 and record.get("user") == user and record.get("revision") == revision
                 and record.get("config_sha256") == digest
                 and record.get("unit_sha256") == deploy_host.unit_hashes(templates),
                 "Preparation receipt differs from reviewed configuration")
    candidate = Path(record["environment"])
    prep.require((root / "venv").is_symlink() and (root / "venv").resolve() == candidate,
                 "Bootstrap link differs from receipt")
    prep.require(prep.validate_candidate(root, candidate, revision, validate_config=False) == record["lock_sha256"],
                 "Bootstrap manifest mismatch")
    prep.require(deploy_host.native_host_receipt(user) == record.get("native_host"),
                 "Host artifacts differ from preparation")
    native_configuration(root, candidate)
    prep.require(prep.system_packages.check(root, root)["state"] == "ready",
                 "Native package prerequisites need attention")
    baseline_only(root)
    return digest


def unit_state(query, name, prop):
    return query(["systemctl", "show", name, "-p", prop, "--value"])


def worker_status(query, *, enabled, require_zero_restarts=True):
    for name in WORKERS:
        pid = unit_state(query, name, "MainPID")
        if not (pid and pid.isdigit() and int(pid) > 0
                and unit_state(query, name, "ActiveState") == "active"
                and unit_state(query, name, "SubState") == "running"
                and unit_state(query, name, "UnitFileState") == ("enabled" if enabled else "disabled")
                and (not require_zero_restarts or unit_state(query, name, "NRestarts") == "0")):
            return False
    return True


def health_evidence(root, digest, started):
    """Reuse native probation checks, and reject stale reports/recovery mode."""
    from billy_runtime import updates
    baseline_only(root)
    return current_health(root, digest, updates.generation(root), started)


def current_health(root, digest, generation, started):
    from billy_runtime import updates
    from billy_runtime.recovery import Recovery
    if not updates.healthy(root, generation):
        return False
    store = Recovery(root)
    state = store.read_state()
    if (state.get("mode") != "healthy" or state.get("good") != digest
            or state.get("needs_setup") or os.path.lexists(store.directory / "runtime-error")):
        return False
    try:
        reports = [updates.read_json(runtime_directory(root) / f"{role}.json")
                   for role in ("core", "web")]
        return all(r["since"] >= started and r["revision"] == digest
                   and r.get("identity") for r in reports)
    except (OSError, ValueError, TypeError, KeyError):
        return False


def wait_health(root, digest, started, query, *, timeout=None):
    from billy_runtime import updates
    deadline = time.monotonic() + (updates.VALIDATION_TIMEOUT if timeout is None else timeout)
    while time.monotonic() < deadline:
        baseline_only(root)
        prep.require(prep.private_config(root) == digest, "Configuration changed during startup")
        for name in WORKERS:
            prep.require(unit_state(query, name, "ActiveState") == "active"
                         and unit_state(query, name, "NRestarts") == "0",
                         "Worker stopped or restarted during startup")
        if worker_status(query, enabled=False) and health_evidence(root, digest, started):
            return
        time.sleep(1)
    raise RuntimeError("Native startup probation did not pass")


def stop_and_disable(query, run):
    # Both units belonged to this transaction and were inactive/disabled before
    # it. Stop the core first, continue cleanup if an individual command fails.
    ok = True
    for action in ("stop", "disable"):
        for name in reversed(WORKERS):
            try:
                run("/usr/bin/systemctl", action, name)
            except Exception:
                ok = False
    return ok and all(unit_state(query, name, "ActiveState") == "inactive"
                      and unit_state(query, name, "UnitFileState") == "disabled"
                      for name in WORKERS)


def activate(root, user, revision, templates, query, *, run=deploy_host.run_privileged):
    root = Path(root)
    path = root / RECEIPT
    prep.require(not os.path.lexists(path), "Prior activation requires reconciliation")
    # Do not create native operation directories on an unprepared root.
    prep.owned_directory(root / "state/deployment")
    with prep.operation_lock(root):
        prep.require(not os.path.lexists(path), "Prior activation requires reconciliation")
        digest = validate_prepared(root, user, revision, templates)
        from tools.deploy_install import activation_gate
        activation_gate(root, user, revision)
        from billy_runtime import updates
        from tools.deploy_import import RECEIPT as IMPORT_RECEIPT
        if os.path.lexists(root / IMPORT_RECEIPT):
            imported = read_record(root / IMPORT_RECEIPT)
            prep.require(imported.get("phase") == "imported"
                         and imported.get("root") == str(root)
                         and imported.get("user") == user
                         and imported.get("revision") == revision
                         and imported.get("config_sha256") == digest,
                         "Data import requires reconciliation before activation")
        prep.service_contract(root, templates, query)
        prep.require(not os.path.lexists(root / "state/recovery"),
                     "Existing recovery state requires native review")
        record = {"schema": 1, "phase": "starting", "root": str(root),
                  "user": user, "revision": revision, "config_sha256": digest,
                  "started": time.time(), "software": updates.generation(root)}
        atomic_write(path, json.dumps(record))
        # SIGTERM is handled like a normal interruption. SIGKILL/power loss
        # cannot be caught; the durable receipt then blocks a blind retry.
        def interrupted(*_):
            raise InterruptedError("Activation interrupted")
        old_handler = signal.signal(signal.SIGTERM, interrupted)
        try:
            for name in WORKERS:
                run("/usr/bin/systemctl", "start", name)
            wait_health(root, digest, record["started"], query)
            prep.service_contract(root, templates, query, workers_active=True)
            for name in WORKERS:
                run("/usr/bin/systemctl", "enable", name)
            prep.service_contract(root, templates, query, workers_active=True, workers_enabled=True)
            prep.require(worker_status(query, enabled=True)
                         and health_evidence(root, digest, record["started"])
                         and prep.private_config(root) == digest,
                         "Final startup verification failed")
            baseline_only(root)
            record["phase"] = "activated"
            atomic_write(path, json.dumps(record))
        except BaseException:
            # Preserve native recovery evidence and configuration; do not
            # authorize repairs or restore settings here.
            try:
                record["stopped_and_disabled"] = stop_and_disable(query, run)
            except BaseException:
                record["stopped_and_disabled"] = False
            record["phase"] = "failed"
            atomic_write(path, json.dumps(record))
            if not record["stopped_and_disabled"]:
                raise RuntimeError("Activation failed; service shutdown not confirmed") from None
            raise
        finally:
            signal.signal(signal.SIGTERM, old_handler)
    return {"phase": "activated", "runtime_healthy": True, "physical_acceptance": False}


def verify(root, user, revision, templates, query):
    """Read-only initial baseline verification; no service or recovery changes."""
    root = Path(root)
    record = read_record(root / RECEIPT)
    digest = validate_prepared(root, user, revision, templates)
    from billy_runtime import updates
    prep.require(record.get("phase") == "activated" and record.get("root") == str(root)
                 and record.get("revision") == revision and record.get("user") == user
                 and record.get("config_sha256") == digest
                 and record.get("software") == updates.generation(root), "Activation receipt mismatch")
    prep.service_contract(root, templates, query, workers_active=True, workers_enabled=True)
    prep.require(worker_status(query, enabled=True)
                 and health_evidence(root, digest, record["started"])
                 and prep.private_config(root) == digest, "Normal runtime not verified")
    return {"phase": "activated", "runtime_healthy": True, "physical_acceptance": False}
