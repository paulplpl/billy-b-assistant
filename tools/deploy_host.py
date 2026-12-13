"""DEP-04.3b: exclusive registration of reviewed native systemd units.

Only fixed Billy unit names are accepted. No enable/start/stop, privilege
grant, network change, or deletion of an existing system file. A partial
registration is recorded by the caller and must be reconciled by DEP-05.
"""
import hashlib
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import tempfile

UNITS = ("billy.service", "billy-webconfig.service", "billy-wifi-check.service")
WIFI_UNIT = "billy-wifi-check.service"
WORKERS = ("billy-webconfig.service", "billy.service")
LEGACY = ("billy-wifi-setup.service", "billy-bluetooth.service",
          "billy-wifi-rollback.service", "billy-wifi-rollback.timer")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unit_hashes(templates):
    require(set(templates) == set(UNITS), "Unexpected unit set")
    return {name: hashlib.sha256(templates[name].encode()).hexdigest()
            for name in UNITS}


def root_dir(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0
            and not info.st_mode & 0o022 and path.resolve() == path,
            "Unsafe system configuration directory")


def absent_units(query, unit_dir):
    root_dir(unit_dir)
    for name in UNITS + LEGACY:
        require(not os.path.lexists(unit_dir / name),
                "Existing unit file requires ownership reconciliation")
        require(not os.path.lexists(unit_dir / (name + ".d")),
                "Existing unit drop-in requires ownership reconciliation")
        require(query(["systemctl", "show", name, "-p", "LoadState", "--value"]) == "not-found"
                and query(["systemctl", "show", name, "-p", "ActiveState", "--value"]) == "inactive",
                "Existing or unobservable systemd unit")
        # Reject dangling enablement links even when systemd cannot load them.
        for link in unit_dir.glob("*/*.wants/" + name):
            require(not os.path.lexists(link), "Stale enablement link")
        for folder in unit_dir.iterdir():
            if folder.name.endswith((".wants", ".requires", ".upholds")):
                require(not os.path.lexists(folder / name), "Stale enablement link")


def run_privileged(*args):
    """Fixed argv, no shell, no sudo policy changes."""
    result = subprocess.run(["sudo", "-n", *map(str, args)], capture_output=True,
                            text=True, check=False, timeout=60)
    require(result.returncode == 0, "Privileged registration command failed")
    return result.stdout.strip()


def verify_unit_file(path, expected):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0
            and info.st_gid == 0 and stat.S_IMODE(info.st_mode) == 0o644
            and info.st_nlink == 1 and path.read_text() == expected,
            "Installed unit identity or content differs")


def register(templates, query, *, unit_dir=Path("/etc/systemd/system"),
             run=run_privileged):
    """Publish files by exclusive hard link from a root-owned staging folder.

    The intent receipt is written by prepare before this function. If a
    later unit or daemon-reload fails, leave previously published files
    disabled for explicit reconciliation; never unlink a destination.
    """
    hashes = unit_hashes(templates)
    absent_units(query, unit_dir)
    with tempfile.TemporaryDirectory(prefix="billy-unit-source-") as temporary:
        source = Path(temporary)
        for name in UNITS:
            (source / name).write_text(templates[name])
            (source / name).chmod(0o600)
        raw = run("/usr/bin/mktemp", "-d", str(unit_dir / ".billy-deploy-XXXXXXXX"))
        staging = Path(raw)
        require(staging.parent == unit_dir
                and re.fullmatch(r"\.billy-deploy-[A-Za-z0-9]{8}", staging.name),
                "Unexpected privileged staging directory")
        root_dir(staging)
        require(stat.S_IMODE(staging.lstat().st_mode) == 0o700,
                "Unexpected staging directory permissions")
        # Unit templates contain no credentials. Read-only traversal lets the
        # service user verify root-owned staging files before publication.
        run("/usr/bin/chmod", "0755", "--", staging)
        try:
            for name in UNITS:
                target = staging / name
                run("/usr/bin/install", "-o", "root", "-g", "root", "-m", "0644",
                    "--", source / name, target)
                verify_unit_file(target, templates[name])
            # Recheck the entire namespace before publishing the first unit.
            absent_units(query, unit_dir)
            for name in UNITS:
                # ln -T without -f is exclusive, even if a competing file
                # or symlink appears after the preflight.
                run("/usr/bin/ln", "-T", "--", staging / name, unit_dir / name)
                run("/usr/bin/unlink", "--", staging / name)
                verify_unit_file(unit_dir / name, templates[name])
        finally:
            # Only remove known files in our root-owned staging directory.
            # An interrupted cleanup may leave a root-owned staging directory.
            for name in UNITS:
                if os.path.lexists(staging / name):
                    run("/usr/bin/unlink", "--", staging / name)
            run("/usr/bin/rmdir", "--", staging)
    run("/usr/bin/systemctl", "daemon-reload")
    return hashes


def bluetooth_paths(user):
    home = Path(pwd.getpwnam(user).pw_dir)
    require(Path(os.environ.get("HOME", "")) == home
            and os.environ.get("XDG_CONFIG_HOME", str(home / ".config")) == str(home / ".config"),
            "Nonstandard user configuration location requires review")
    return bluetooth_artifacts(home, user)


def bluetooth_artifacts(home, user):
    """Single inventory of native helper effects; no host mutation."""
    home = Path(home)
    wp = home / ".config/wireplumber"
    return {
        Path("/etc/systemd/system/billy.service.d/10-billy-realtime.conf"): "native-bluetooth",
        Path("/etc/dbus-1/system.d/billy-bluetooth.conf"): "native-bluetooth",
        wp / "wireplumber.conf.d/51-billy-bluetooth.conf": "native-bluetooth",
        wp / "bluetooth.lua.d/51-billy-bluetooth.lua": "native-bluetooth",
        wp / "main.lua.d/51-billy-alsa.lua": "native-bluetooth",
        Path("/etc/bluetooth/main.conf"): "shared-os-file",
        Path("/etc/sudoers.d/billy-bluetooth"): "obsolete",
        Path("/var/lib/systemd/linger") / user: "shared-os-state",
    }


def native_host_preflight(user):
    """Block stale Billy-specific paths before the native helper can overwrite."""
    for path, kind in bluetooth_paths(user).items():
        require(path.resolve() == path, "Host artifact has a symbolic-link ancestor")
        if kind in ("native-bluetooth", "obsolete"):
            require(not os.path.lexists(path), "Existing native host artifact requires review")
        elif os.path.lexists(path):
            info = path.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_uid == 0
                    and not info.st_mode & 0o022, "Unsafe shared OS file")


def native_host_receipt(user):
    """Record actual metadata and digests, never private file content."""
    result = {}
    for path, kind in bluetooth_paths(user).items():
        require(path.resolve() == path, "Unexpected host link")
        if not os.path.lexists(path):
            require(kind == "obsolete", "Expected native host artifact missing")
            result[str(path)] = {"classification": kind, "state": "absent"}
            continue
        info = path.lstat()
        require(kind != "obsolete" and stat.S_ISREG(info.st_mode)
                and not info.st_mode & 0o022, "Unexpected native artifact")
        result[str(path)] = {"classification": kind, "state": "present",
                             "uid": info.st_uid, "gid": info.st_gid,
                             "mode": stat.S_IMODE(info.st_mode),
                             "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    return result
