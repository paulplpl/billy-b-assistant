"""Cross-phase deployment contract on a disposable root; no host mutation."""
import hashlib
import json
import os
from pathlib import Path
import time

import pytest

from billy_runtime import updates, recovery
from billy_runtime.configuration import validate
from tools import deploy, deploy_activate as act, deploy_backup as backup
from tools import deploy_import as imp, deploy_install as ins
from tools import deploy_managed as managed, deploy_prepare as prep, deploy_verify as verify
from test_deploy_prepare import setup, REV
from test_updates import candidate

USER, OLD, TARGET = "operator", "b" * 40, "c" * 40
REAL_CONTRACT = prep.service_contract
SOURCE = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("fresh", [False, True])
@pytest.mark.parametrize("pins", [(17, 22, 27, 24), (18, 14, 15, 23)], ids=["hardware-b", "hardware-a"])
def test_complete_deployment_lifecycle(setup, monkeypatch, fresh, pins):
    root, preparation_calls = setup
    env = root / ".env"
    with env.open("a") as out:
        for name, pin in zip(prep.GPIO_KEYS, pins):
            out.write(f"{name}={pin}\n")
    initial = env.read_bytes()
    (root / "setup/system").mkdir(parents=True)
    for name in prep.UNIT_NAMES:
        (root / "setup/system" / name).write_bytes(
            (SOURCE / "setup/system" / name).read_bytes())
    templates = deploy.render_units(root, USER, REV)
    units = root.parent / "units"
    units.mkdir()
    vault = root.parent / "vault"
    vault.mkdir(mode=0o700)
    original = vault / "original"
    if os.getuid() == 0:
        monkeypatch.setattr(backup, "check_identity", lambda root, *a: Path(root))
    if not fresh:
        profile = root / "profiles/test.json"
        profile.parent.mkdir()
        profile.write_text('{"synthetic": true}')
        backup.create(root, original, USER, OLD, os.getuid())
        env.unlink()
        profile.unlink()
        profile.parent.rmdir()

    service = {name: {"ActiveState": "inactive", "SubState": "dead",
                      "UnitFileState": "disabled", "NRestarts": "0", "MainPID": "0"}
               for name in prep.UNIT_NAMES}
    mutations = []

    def query(args, **kw):
        if args[0] == "git":
            if args[1] == "check-ignore":
                return ""
            if args[1] == "ls-files":
                return None
            if args[1] == "remote":
                return deploy.FORK
            if args[1] == "ls-remote":
                return TARGET + "\t" + args[3]
            raise AssertionError(args)
        name, prop = args[2], args[4]
        if name not in service:
            return {"LoadState": "not-found", "ActiveState": "inactive"}[prop]
        command = next(x[10:] for x in templates[name].splitlines()
                       if x.startswith("ExecStart="))
        user = next(x[5:] for x in templates[name].splitlines() if x.startswith("User="))
        return {**service[name], "LoadState": "loaded" if (units / name).exists() else "not-found",
                "FragmentPath": str(units / name), "User": user,
                "WorkingDirectory": str(root / "setup" if name == prep.WIFI_UNIT else root),
                "DropInPaths": "", "NeedDaemonReload": "no",
                "ExecStart": "{ path=" + command.split()[0] + " ; argv[]=" + command + " ; }"}[prop]

    def register(templates, *args, **kw):
        preparation_calls.append("registration")
        for name, value in templates.items():
            (units / name).write_text(value)
        return prep.deploy_host.unit_hashes(templates)

    def check_unit(path, expected):
        assert path.read_text() == expected

    monkeypatch.setattr(prep.deploy_host, "register", register)
    monkeypatch.setattr(prep.deploy_host, "verify_unit_file", check_unit)
    monkeypatch.setattr(prep, "service_contract",
                        lambda root, templates, query, **kw:
                        REAL_CONTRACT(root, templates, query,
                                      **{**kw, "unit_dir": units}))
    # Probe boundary is synthetic, but actual native configuration validation
    # and bootstrap manifest/receipt checks run in each phase.
    def probe(root, python, code, candidate):
        assert python.is_file()
        if "validate_pilot_configuration" in code:
            prep.validate_pilot_configuration(root)
        if "from billy_runtime.configuration import validate" in code:
            validate(env.read_text(), complete=True)
    monkeypatch.setattr(prep, "check_interpreter", probe)
    monkeypatch.setattr(prep.sys, "prefix", str(root / "state/environments/candidate"))
    reports = root.parent / "reports"
    reports.mkdir(mode=0o700)
    for module in (act, updates, recovery):
        monkeypatch.setattr(module, "runtime_directory", lambda *_: reports)
    clock = [time.time()]
    monkeypatch.setattr(time, "time", lambda: clock[0])

    def health():
        since = clock[0]
        clock[0] += updates.HEALTH_WINDOW + 1
        digest = hashlib.sha256(env.read_bytes()).hexdigest()
        recovery.Recovery(root).state(mode="healthy", good=digest, needs_setup=False)
        for role in ("core", "web"):
            updates.atomic_write(reports / (role + ".json"), json.dumps({
                "since": since, "seen": clock[0], "revision": digest,
                "software": updates.generation(root), "effective": "synthetic",
                "healthy": True, "identity": role}))

    def service_run(executable, action, name):
        assert executable == "/usr/bin/systemctl" and name in act.WORKERS
        mutations.append((action, name))
        state = service[name]
        if action == "start":
            state.update(ActiveState="active", SubState="running", MainPID="100")
            if all(service[n]["ActiveState"] == "active" for n in act.WORKERS):
                health()
        elif action == "enable":
            state["UnitFileState"] = "enabled"
        elif action == "stop":
            state.update(ActiveState="inactive", SubState="dead", MainPID="0")
        elif action == "disable":
            state["UnitFileState"] = "disabled"
        else:
            pytest.fail("Unexpected service mutation")

    def step(root, user, revision, command, flags, *, prepared):
        if command == "plan":
            return {"preliminary_checks_pass": True}  # OS/account preflight simulated
        if command == "seed-config":
            return imp.seed_config(root, original, user, OLD, query)
        if command == "prepare":
            return prep.prepare(root, user, revision, templates, query, unit_dir=units)
        assert prepared
        if command == "import-data":
            return imp.import_data(root, original, user, revision, OLD, templates, query)
        if command == "activate":
            return act.activate(root, user, revision, templates, query, run=service_run)
        if command == "verify":
            operation = act.verify if "--initial-baseline" in flags else verify.verify
            return operation(root, user, revision, templates, query)
        pytest.fail("Unexpected phase")

    def install(hardware=False):
        return ins.install(root, USER, REV, query, fresh=fresh,
                           snapshot=None if fresh else original,
                           source_revision=None if fresh else OLD,
                           hardware_reviewed=hardware, run=step)

    assert install()["phase"] == "ready"
    assert not mutations and not (root / act.RECEIPT).exists()
    assert install(hardware=True)["phase"] == "complete"
    assert install()["reused"] and len(mutations) == 4
    assert prep.WIFI_UNIT not in [name for _, name in mutations]
    bootstrap = (root / "venv").resolve()
    receipts = {p: (root / p).read_bytes() for p in (prep.RECEIPT, act.RECEIPT, ins.RECEIPT)}
    assert env.read_bytes() == initial
    profile = root / "profiles/test.json"
    if fresh:
        profile.parent.mkdir(exist_ok=True)
        profile.write_text('{"synthetic": true}')
    original_profile = profile.read_bytes()
    snapshot = vault / "before-update"
    # Simulate quiescence and restore the healthy service state.
    for name in reversed(act.WORKERS):
        service_run("/usr/bin/systemctl", "stop", name)
    backup.create(root, snapshot, USER, REV, os.getuid())
    for name in act.WORKERS:
        service_run("/usr/bin/systemctl", "start", name)
    staged = backup.stage(root, snapshot, vault / "staged", USER, REV, os.getuid())
    assert staged["records"][".env"]["sha256"] == hashlib.sha256(initial).hexdigest()
    queued_ids = []
    monkeypatch.setattr(updates, "dispatch", lambda root, identity, **kw: queued_ids.append(identity))

    def candidate_preparation(root, work):
        record = candidate(root, "c" * 32 if not updates.state(root) else "d" * 32)
        record.update(commit=TARGET, version="v9.0.0")
        source, python = updates.resolve(record, root)
        updates.atomic_write(source.parent / "release.json", json.dumps(record))
        python.chmod(0o700)
        updates.share_data(source, root)
        return record
    monkeypatch.setattr(updates, "prepare_candidate", candidate_preparation)

    def native_command(args, root, **kw):
        if args[:2] == ["git", "diff"]:
            return None
        if args[:2] == ["git", "rev-parse"]:
            return REV
        assert args == ["sudo", "-n", "systemctl", "start", "--no-block", "billy.service"]
        health()
    monkeypatch.setattr(updates, "command", native_command)

    def submit(action, commit, version=None):
        result = managed.submit(root, USER, REV, templates, query, action,
                                snapshot=snapshot, version=version, commit=commit)
        assert not result["operation_succeeded"]
        identity = result["job_id"]
        assert queued_ids[-1] == identity
        assert not managed.status(root, USER, REV, templates, query, identity)["terminal"]
        return identity

    identity = submit("update", TARGET, "v9.0.0")
    updates.execute(root, identity)
    result = managed.status(root, USER, REV, templates, query, identity)
    assert result["operation_succeeded"] and result["selected_commit"] == TARGET
    assert install()["reused"]
    identity = submit("rollback", REV)
    updates.execute(root, identity)
    result = managed.status(root, USER, REV, templates, query, identity)
    assert result["operation_succeeded"] and result["selected_commit"] == REV

    # A failed probation rolls back natively, not via the deployment wrapper.
    identity = submit("update", TARGET, "v9.0.0")
    monkeypatch.setattr(updates, "wait_healthy", lambda *_: False)
    updates.execute(root, identity)
    health()
    result = managed.status(root, USER, REV, templates, query, identity)
    assert result["native_job_state"] == "rolled_back"
    assert result["runtime_healthy"] and not result["operation_succeeded"]
    assert result["selected_commit"] == REV
    assert install()["reused"]
    assert (root / "venv").resolve() == bootstrap
    assert env.read_bytes() == initial and profile.read_bytes() == original_profile
    assert all((root / p).read_bytes() == content for p, content in receipts.items())
    assert preparation_calls.count("registration") == preparation_calls.count("packages") == 1
