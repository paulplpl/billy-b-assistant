"""DEP-04.5d: current-runtime verification, not initial installation replay.

Read-only checks of historical installation identity, native current selection,
selected interpreter/schema, systemd and native two-worker health. No repairs,
selection writes, recovery approvals, service changes or configuration writes.
"""
import os
from pathlib import Path
import re
import sys

from tools import deploy_activate as act, deploy_host, deploy_prepare as prep

SHA = re.compile(r"[a-f0-9]{40,64}\Z")
ID = re.compile(r"[a-f0-9]{32}\Z")


def record_if_present(path):
    if not os.path.lexists(path):
        return None
    prep.require(path.resolve() == path, "Native metadata path is not canonical")
    return act.read_record(path)


def historical_installation(root, user, revision, templates):
    """Installation evidence remains immutable after ordinary settings saves."""
    for directory in (root, root / "state", root / "state/deployment"):
        prep.owned_directory(directory)
    prepared = act.read_record(root / prep.RECEIPT)
    activated = act.read_record(root / act.RECEIPT)
    for record, phase in ((prepared, "prepared"), (activated, "activated")):
        prep.require(record.get("schema") == 1 and record.get("phase") == phase
                     and record.get("root") == str(root) and record.get("user") == user
                     and record.get("revision") == revision, "Installation receipt identity mismatch")
    prep.require(activated.get("config_sha256") == prepared.get("config_sha256")
                 and prepared.get("unit_sha256") == deploy_host.unit_hashes(templates),
                 "Historical preparation and activation differ")
    candidate = Path(prepared["environment"])
    prep.require((root / "venv").is_symlink() and (root / "venv").resolve() == candidate
                 and Path(sys.prefix).resolve() == candidate and sys.version_info[:2] == (3, 13),
                 "Use the original prepared bootstrap interpreter")
    prep.require(prep.validate_candidate(root, candidate, revision, validate_config=False)
                 == prepared["lock_sha256"], "Bootstrap manifest changed")
    return prepared, activated


def native_snapshot(root):
    """Strictly distinguish absent state from malformed native metadata.

    Native selection may intentionally fall back to baseline for recovery;
    such fallback must not be reported as a healthy selected release.
    """
    from billy_runtime import updates
    from tools.deploy_reconcile import lock_status
    folder = updates.directory(root)
    prep.owned_directory(folder)
    prep.require(lock_status(folder / "operation.lock") == "free",
                 "Native operation lock absent or busy")
    state = record_if_present(folder / "selection.json")
    job = record_if_present(folder / "job.json")
    if state is not None:
        prep.require(isinstance(state.get("generation"), str)
                     and ID.fullmatch(state["generation"])
                     and state.get("trial") is False
                     and isinstance(state.get("current"), dict),
                     "Selection is incomplete, invalid or on trial")
    if job is not None:
        prep.require(job.get("state") in ("complete", "failed", "rolled_back"),
                     "Native software job is active or unrecognized")
    return state, job


def selected_runtime(root, state, revision):
    from billy_runtime import updates
    expected = updates.baseline(root) if state is None else state["current"]
    # Use native resolve and selection; do not implement release resolution.
    source, python = updates.resolve(expected, root)
    selected, selected_source, selected_python, generation = updates.selection(root)
    prep.require(selected == expected and selected_source == source
                 and selected_python == python
                 and updates.generation(root) == f"{generation}:{expected['id']}",
                 "Native selected release does not match intended selection")
    if expected["id"] == "baseline":
        commit = revision
    else:
        prep.require(isinstance(expected.get("commit"), str) and SHA.fullmatch(expected["commit"]),
                     "Managed release commit identity missing")
        commit = expected["commit"]
        prep.require(source.resolve() == source and python.parent.parent.resolve() == python.parent.parent,
                     "Managed source or environment path is not canonical")
        prep.owned_directory(source)
        prep.owned_directory(python.parent.parent)
    prep.require(python.is_file() and os.access(python, os.X_OK),
                 "Selected interpreter unavailable")
    return expected, source, python, f"{generation}:{expected['id']}", commit


def selected_configuration(root, source, python):
    """Validate using the selected release's actual native schema/interpreter."""
    candidate = python.parent.parent.resolve()
    probe = (
        "import sys; from pathlib import Path; "
        "sys.path.insert(0, " + repr(str(source)) + "); "
        "from billy_runtime.configuration import validate; "
        "validate((Path(sys.argv[1])/'.env').read_bytes().decode('utf-8'), complete=True); "
        "assert sys.version_info[:2] == (3,13); print(Path(sys.prefix).resolve())"
    )
    prep.check_interpreter(root, python, probe, candidate)


def verify(root, user, revision, templates, query):
    root = Path(root)
    prepared, activated = historical_installation(root, user, revision, templates)
    state, job = native_snapshot(root)
    selected, source, python, generation, commit = selected_runtime(root, state, revision)
    digest = prep.private_config(root)
    # Stable pilot constraints remain distinct from the selected application schema.
    from billy_runtime.configuration import validate_bootstrap
    values = validate_bootstrap((root / ".env").read_bytes().decode("utf-8"), complete=True)
    prep.package_policy(root)
    prep.require(values.get("WIFI_ONBOARDING_MODE", "").lower() == "unified"
                 and (values.get("BILLY_DEVICE") or "fish") == "fish"
                 and values.get("BLUETOOTH_AUTO_SWITCH", "").lower() == "false"
                 and all(values.get(key) for key in prep.GPIO_KEYS)
                 and values.get("MOCKFISH", "false").lower() == "false",
                 "Current configuration differs from approved pilot policy")
    selected_configuration(root, source, python)
    prep.require(prep.system_packages.check(source, root)["state"] == "ready",
                 "Selected release system components need attention")
    # Artifact drift is reported separately from runtime health. Native package
    # repair may legitimately change shared OS or Bluetooth files.
    host_changed = deploy_host.native_host_receipt(user) != prepared.get("native_host")
    prep.service_contract(root, templates, query, workers_active=True, workers_enabled=True)
    prep.require(act.worker_status(query, enabled=True, require_zero_restarts=False),
                 "Workers not active and running")
    pids = [act.unit_state(query, name, "MainPID") for name in act.WORKERS]
    prep.require(act.current_health(root, digest, generation, activated["started"]),
                 "Current native runtime not healthy")
    # Read-only observation, not an atomic snapshot. Recheck metadata, settings,
    # service identity and worker health before returning a positive result.
    prep.require(native_snapshot(root) == (state, job)
                 and prep.private_config(root) == digest
                 and [act.unit_state(query, name, "MainPID") for name in act.WORKERS] == pids,
                 "Runtime changed during verification; retry")
    prep.service_contract(root, templates, query, workers_active=True, workers_enabled=True)
    prep.require(act.worker_status(query, enabled=True, require_zero_restarts=False)
                 and act.current_health(root, digest, generation, activated["started"]),
                 "Current runtime health changed")
    return {"phase": "activated", "runtime_healthy": True,
            "software": "baseline" if selected["id"] == "baseline" else "managed",
            "selected_commit": commit,
            "configuration_changed_since_install": digest != activated["config_sha256"],
            "host_artifacts_changed_since_install": host_changed,
            "native_job_state": "absent" if job is None else job["state"],
            "physical_acceptance": False}
