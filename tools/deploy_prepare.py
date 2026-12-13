"""DEP-04.3: guarded preparation of a clean, reviewed Billy checkout.

No Billy worker activation, networking migration, reboot, or release switch.
Host ownership/backup review remains an explicit operator prerequisite.
Register only absent reviewed native units; never replace existing /etc files.
"""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

from billy_runtime import environments, system_packages
from billy_runtime.storage import atomic_write
from tools import deploy_host

UNIT_NAMES = deploy_host.UNITS
WIFI_UNIT = deploy_host.WIFI_UNIT
GPIO_KEYS = ("MOTOR_HEAD_PIN", "MOTOR_MOUTH_PIN", "MOTOR_TAIL_PIN", "BUTTON_PIN")
require = deploy_host.require
RECEIPT = "state/deployment/prepare.json"


def owned_directory(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and not info.st_mode & 0o022, "Unsafe deployment directory")


def ensure_directory(path):
    if not os.path.lexists(path):
        path.mkdir(mode=0o700)
    owned_directory(path)


def regular(path, uid=None):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
            "Unexpected link or special file")
    if uid is not None:
        require(info.st_uid == uid, "Unexpected file owner")
    require(not info.st_mode & 0o022, "File is writable by group/other")
    return info


def private_config(root):
    """Check identity/privacy and hash actual bytes, without parsing settings."""
    path = root / ".env"
    info = regular(path, os.getuid())
    require(stat.S_IMODE(info.st_mode) == 0o600, "Configuration must have mode 0600")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def package_policy(root):
    """Native stdlib-only package readers are available before the locked venv."""
    require(not os.path.lexists(root / "private"),
            "Private device extensions require separate review")
    require(system_packages.onboarding_mode(root) == "unified"
            and system_packages.configured_device(root) == "fish",
            "Pilot requires unified onboarding and the stock fish")


def validate_pilot_configuration(root, *, require_gpio=False):
    """Use the native parser/schema once, then check only pilot-specific policy."""
    from billy_runtime.configuration import validate
    values = validate((root / ".env").read_bytes().decode("utf-8"), complete=True)
    validate_pilot_values(root, values, require_gpio=require_gpio)
    return values


def validate_pilot_values(root, values, *, require_gpio=False):
    """Shared deployment policy, independent of the native parser version."""
    package_policy(root)
    require(values.get("WIFI_ONBOARDING_MODE", "").lower() == "unified"
            and (values.get("BILLY_DEVICE") or "fish") == "fish"
            and values.get("BLUETOOTH_AUTO_SWITCH", "").lower() == "false",
            "Pilot configuration must explicitly select unified Wi-Fi and disable Bluetooth takeover")
    if require_gpio:
        require(all(values.get(key) for key in GPIO_KEYS),
                "All four physical GPIO assignments must be explicit")
        require(values.get("MOCKFISH", "false").lower() == "false",
                "Pilot activation requires real-device configuration")


def service_contract(root, templates, query, *, unit_dir=Path("/etc/systemd/system"),
                     workers_active=False, workers_enabled=False):
    """Verify exact native units and the requested worker state; Wi-Fi stays off."""
    for name in UNIT_NAMES:
        path = unit_dir / name
        deploy_host.verify_unit_file(path, templates[name])
        worker = name != WIFI_UNIT
        # None permits mixed worker states only for interrupted activation
        # reconciliation; exact identity and disabled Wi-Fi remain mandatory.
        active = ("active" if workers_active else "inactive") if worker else "inactive"
        enabled = ("enabled" if workers_enabled else "disabled") if worker else "disabled"
        for key, value in (("LoadState", "loaded"), ("FragmentPath", str(path)),
                           ("ActiveState", ("active", "inactive", "failed", "activating", "deactivating") if worker and workers_active is None else active),
                           ("UnitFileState", ("enabled", "disabled") if worker and workers_enabled is None else enabled),
                           ("WorkingDirectory", str(root / "setup") if name == WIFI_UNIT else str(root))):
            observed = query(["systemctl", "show", name, "-p", key, "--value"])
            require(observed in value if isinstance(value, tuple) else observed == value,
                    "Unexpected effective service state")
        user = next(line.split("=", 1)[1] for line in templates[name].splitlines()
                    if line.startswith("User="))
        require(query(["systemctl", "show", name, "-p", "User", "--value"]) == user,
                "Unexpected service user")
        # Native Bluetooth helper may add its known RT drop-in on rerun.
        dropins = query(["systemctl", "show", name, "-p", "DropInPaths", "--value"])
        allowed = str(unit_dir / "billy.service.d/10-billy-realtime.conf")
        require(dropins == "" or (name == "billy.service" and dropins == allowed),
                "Unreviewed service override")
        if dropins:
            dropin = Path(dropins)
            regular(dropin, 0)
            require(dropin.read_text() == "[Service]\nLimitRTPRIO=95\nLimitMEMLOCK=infinity\n",
                    "Unexpected realtime override")
        command = next(line.split("=", 1)[1] for line in templates[name].splitlines()
                       if line.startswith("ExecStart="))
        executable = command.split(" ", 1)[0]
        effective = query(["systemctl", "show", name, "-p", "ExecStart", "--value"])
        require(effective is not None and "{ path=" + executable + " ; argv[]=" + command + " ;" in effective
                and effective.count("{ path=") == 1, "Unexpected effective launcher")
        require(query(["systemctl", "show", name, "-p", "NeedDaemonReload", "--value"]) == "no",
                "Unit definitions need daemon reload")
    for name in deploy_host.LEGACY:
        load = query(["systemctl", "show", name, "-p", "LoadState", "--value"])
        active = query(["systemctl", "show", name, "-p", "ActiveState", "--value"])
        require(load == "not-found" and active == "inactive",
                "Legacy service must be reconciled before preparation")


@contextlib.contextmanager
def operation_lock(root):
    """Same file/inode used by native updates.execute, not storage.transaction."""
    state = root / "state"
    ensure_directory(state)
    folder = state / "software"
    ensure_directory(folder)
    path = folder / "operation.lock"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and info.st_nlink == 1 and not info.st_mode & 0o077, "Unsafe operation lock")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def validate_candidate(root, candidate, revision, *, validate_config=True):
    directory = root / "state/environments"
    require(candidate == candidate.resolve() and candidate.parent == directory,
            "Environment must be built at its final path")
    owned_directory(candidate)
    profile = environments.lock_profile()
    lock = root / "dependencies" / profile
    digest = hashlib.sha256(lock.read_text().encode()).hexdigest()
    for name in (".complete", "manifest.json"):
        regular(candidate / name, os.getuid())
    manifest = json.loads((candidate / "manifest.json").read_text())
    require(manifest.get("schema") == 1 and manifest.get("release") == revision
            and manifest.get("lock") == profile and manifest.get("lock_sha256") == digest
            and (candidate / ".complete").read_text().strip() == digest,
            "Environment completion or lock mismatch")
    python = candidate / "bin/python"
    require(python.is_file() and os.access(python, os.X_OK), "Interpreter missing")
    probe = "import sys; from pathlib import Path; "
    if validate_config:
        probe += (
            "sys.path.insert(0, sys.argv[1]); "
            "from tools.deploy_prepare import validate_pilot_configuration; "
            "validate_pilot_configuration(Path(sys.argv[1])); "
        )
    probe += "assert sys.version_info[:2] == (3,13); print(Path(sys.prefix).resolve())"
    check_interpreter(root, python, probe, candidate)
    return digest


def check_interpreter(root, python, probe, candidate):
    env = environments.clean_environment()
    env = {k: v for k, v in env.items() if not k.startswith("BILLY_")}
    env["BILLY_INSTALL_ROOT"] = str(root)
    result = subprocess.run([str(python), "-I", "-B", "-c", probe, str(root)],
                            cwd=root, env=env, capture_output=True, text=True,
                            timeout=60, check=False)
    require(result.returncode == 0 and result.stdout.strip() == str(candidate),
            "Interpreter prefix or native configuration validation failed")


def publish(root, candidate):
    # Atomic creation without replacement; never retarget an existing venv.
    path = root / "venv"
    require(not os.path.lexists(path), "Existing bootstrap will not be replaced")
    path.symlink_to(candidate.relative_to(root), target_is_directory=True)
    try:
        check_interpreter(root, path / "bin/python",
                          "import sys; from pathlib import Path; print(Path(sys.prefix).resolve())",
                          candidate)
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except BaseException:
        if path.is_symlink() and path.resolve() == candidate:
            path.unlink()
        raise


def prepare(root, user, revision, templates, query, *, unit_dir=Path("/etc/systemd/system")):
    """Prepare a clean root. Completed receipt supports verified no-op reruns.

    An interrupted or foreign receipt is deliberately not auto-repaired.
    """
    root = Path(root)
    owned_directory(root)
    config_digest = private_config(root)
    package_policy(root)
    hashes = deploy_host.unit_hashes(templates)
    receipt = root / RECEIPT
    state = root / "state"
    if os.path.lexists(state):
        owned_directory(state)
        if os.path.lexists(state / "deployment"):
            owned_directory(state / "deployment")
    # Reject inherited state before any mutation. Only this tool's successful
    # receipt permits rerun; existing native software state is not adopted.
    if os.path.lexists(receipt):
        regular(receipt, os.getuid())
        previous = json.loads(receipt.read_text())
        require(previous.get("phase") == "prepared"
                and previous.get("root") == str(root)
                and previous.get("user") == user and previous.get("revision") == revision
                and previous.get("config_sha256") == config_digest
                and previous.get("unit_sha256") == hashes,
                "Interrupted or foreign preparation requires manual reconciliation")
    else:
        previous = None
        require(not os.path.lexists(root / "venv") and not os.path.lexists(state),
                "Inherited state or bootstrap requires DEP-05 reconciliation")
    if previous is None:
        deploy_host.absent_units(query, unit_dir)
        deploy_host.native_host_preflight(user)
    else:
        service_contract(root, templates, query, unit_dir=unit_dir)
    with operation_lock(root):
        # Recheck under the shared native operation lock before mutation.
        require(private_config(root) == config_digest, "Configuration changed")
        package_policy(root)
        if previous is not None:
            service_contract(root, templates, query, unit_dir=unit_dir)
            require(deploy_host.native_host_receipt(user) == previous.get("native_host"),
                    "Native host artifacts changed; reconcile before reuse")
            require(json.loads(receipt.read_text()) == previous, "Receipt changed")
            candidate = Path(previous["environment"])
            require((root / "venv").is_symlink() and (root / "venv").resolve() == candidate,
                    "Bootstrap differs from receipt")
            require(validate_candidate(root, candidate, revision) == previous["lock_sha256"],
                    "Bootstrap lock changed")
            require(system_packages.check(root, root)["state"] == "ready",
                    "Native packages require separate review")
            check_interpreter(root, root / "venv/bin/python",
                              "import sys; from pathlib import Path; print(Path(sys.prefix).resolve())",
                              candidate)
            return {"phase": "prepared", "reused": True, "activated": False}
        folder = state / "software"
        require({p.name for p in folder.iterdir()} == {"operation.lock"}
                and {p.name for p in state.iterdir()} == {"software"},
                "Unexpected state appeared before preparation")
        ensure_directory(state / "deployment")
        record = {"schema": 1, "phase": "preparing", "root": str(root),
                  "user": user, "revision": revision, "config_sha256": config_digest,
                  "unit_sha256": hashes, "host_registration": "planned"}
        atomic_write(receipt, json.dumps(record))
        try:
            deploy_host.native_host_preflight(user)
            require(deploy_host.register(templates, query, unit_dir=unit_dir) == hashes,
                    "Unit registration did not match plan")
            service_contract(root, templates, query, unit_dir=unit_dir)
            record["host_registration"] = "registered-disabled"
            atomic_write(receipt, json.dumps(record))
            # Native dependency and Bluetooth setup, never a parallel APT path.
            system_packages.ensure(root, root, lambda _: None, repair=False)
            require(system_packages.check(root, root)["state"] == "ready",
                    "Native package verification failed")
            service_contract(root, templates, query, unit_dir=unit_dir)
            require(private_config(root) == config_digest, "Configuration changed")
            ensure_directory(state / "environments")
            candidate = environments.prepare(revision, source=root,
                                             directory=state / "environments")
            digest = validate_candidate(root, candidate, revision)
            require(private_config(root) == config_digest, "Configuration changed")
            service_contract(root, templates, query, unit_dir=unit_dir)
            publish(root, candidate)
            record.update(phase="prepared", environment=str(candidate), lock_sha256=digest,
                          native_host=deploy_host.native_host_receipt(user))
            atomic_write(receipt, json.dumps(record))
        except BaseException:
            record["phase"] = "interrupted"
            atomic_write(receipt, json.dumps(record))
            raise
        return {"phase": "prepared", "reused": False, "activated": False}
