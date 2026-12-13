#!/usr/bin/env python3
"""DEP-04: read-only planning and private application-data snapshots.

Initial installation commands require explicit preparation/activation approval.
Run as the intended unprivileged service user. No live restore or cleanup.
"""
import argparse
import contextlib
import hashlib
import json
import os
import platform
import pwd
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import canary_preflight, deploy_backup, deploy_prepare, deploy_activate, deploy_host, deploy_import, deploy_install, deploy_reconcile, deploy_verify, deploy_managed

FORK = "https://github.com/paulplpl/billy-b-assistant.git"
ORIGINS = {FORK, FORK.removesuffix(".git")}
UNITS = deploy_host.UNITS
LEGACY_UNITS = deploy_host.LEGACY
SHA = re.compile(r"[0-9a-f]{40}\Z")
SAFE_PATH = re.compile(r"/[A-Za-z0-9_./-]+\Z")
SAFE_USER = re.compile(r"[a-zA-Z_][a-zA-Z0-9_-]*\Z")


def safe_identity(root, user, revision):
    root = Path(root)
    if (not SAFE_PATH.fullmatch(str(root)) or root != root.resolve()
            or root == Path("/") or len(root.parts) < 3):
        raise ValueError("Use a canonical absolute installation path")
    if not SAFE_USER.fullmatch(user) or user == "root":
        raise ValueError("Use a non-root service account")
    if not SHA.fullmatch(revision):
        raise ValueError("Supply the full reviewed 40-character commit SHA")
    return root


def render_units(root, user, revision):
    """Render only approved native templates; never install or enable them."""
    root = safe_identity(root, user, revision)
    result = {}
    for unit in UNITS:
        template = (root / "setup/system" / unit).read_text()
        rendered = template.replace("/home/pi/billy-b-assistant", str(root))
        if unit != deploy_host.WIFI_UNIT:
            if rendered.count("\nUser=pi\n") != 1:
                raise ValueError("Unexpected service template; review before deployment")
            rendered = rendered.replace("\nUser=pi\n", "\nUser=" + user + "\n")
            launcher = "main.py" if unit == "billy.service" else "webconfig/server.py"
            if "ExecStart=" + str(root / "venv/bin/python") + " " + str(root / launcher) not in rendered.splitlines():
                raise ValueError("Unexpected native launcher")
        result[unit] = rendered
    return result


def host_manifest(home, user=None):
    """Expected paths and audit candidates, not deletion authority."""
    home = Path(home)
    wp = home / ".config/wireplumber"
    entries = [(Path("/etc/systemd/system") / unit, "managed-unit") for unit in UNITS]
    entries += [(Path("/etc/systemd/system") / unit, "legacy-or-test-review")
                for unit in LEGACY_UNITS]
    categories = {"native-bluetooth": "native-bluetooth",
                  "shared-os-file": "shared-native-config-review",
                  "obsolete": "legacy-or-test-review",
                  "shared-os-state": "shared-native-state-review"}
    entries += [(path, categories[kind]) for path, kind in
                deploy_host.bluetooth_artifacts(home, user or home.name).items()]
    entries += [
        (Path("/usr/local/sbin/billy-wifi-recover.sh"), "legacy-or-test-review"),
        (Path("/etc/asound.conf"), "legacy-or-device-review"),
        (home / ".asoundrc", "legacy-or-device-review"),
        (Path("/boot/firmware/config.txt"), "preserve-device-review"),
    ]
    for name in ("/etc/systemd/system", "/etc/sudoers.d", "/etc/dbus-1/system.d",
                 "/etc/bluetooth", "/etc/pipewire", "/etc/wireplumber",
                 "/etc/systemd/journald.conf.d", "/etc/NetworkManager", "/etc/netplan",
                 "/etc/udev/rules.d", "/etc/modules-load.d", "/etc/modprobe.d",
                 "/usr/local/bin", "/usr/local/sbin", "/etc/cron.d", "/etc/apt/sources.list.d",
                 "/etc/apt/preferences.d", "/var/lib/alsa", "/var/lib/systemd/linger"):
        entries.append((Path(name), "inventory-review"))
    entries += [(Path("/etc/NetworkManager/dnsmasq-shared.d/billy-captive-portal.conf"), "native-onboarding-review"),
                (Path("/etc/dnsmasq.d/billy-captive-portal.conf"), "legacy-or-test-review"),
                (home / ".config/systemd/user", "inventory-review"),
                (home / ".config/pipewire", "inventory-review"),
                (wp, "inventory-review")]
    return entries


def metadata(path):
    """Metadata only: do not follow links, read files or display credentials."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return {"state": "absent"}
    except OSError:
        return {"state": "unreadable"}
    kind = ("symlink" if stat.S_ISLNK(info.st_mode) else
            "directory" if stat.S_ISDIR(info.st_mode) else
            "file" if stat.S_ISREG(info.st_mode) else "other")
    return {"state": kind, "uid": info.st_uid, "gid": info.st_gid,
            "mode": format(stat.S_IMODE(info.st_mode), "04o")}


def query(args, *, cwd=None):
    """Allow only caller-selected read queries; never display stderr."""
    try:
        result = subprocess.run(args, cwd=cwd, text=True, capture_output=True,
                                timeout=15, check=False,
                                env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def tracked_permissions(root, uid, query_fn):
    """Check tracked files and their ancestors, without following directory links."""
    entries = query_fn(["git", "ls-files", "-z"], cwd=root)
    if entries is None:
        return False
    checked = set()
    try:
        for name in entries.split("\0"):
            if not name:
                continue
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts:
                return False
            path = root
            for index, part in enumerate(relative.parts):
                path = path / part
                if path in checked:
                    continue
                info = path.lstat()
                leaf = index == len(relative.parts) - 1
                if info.st_uid != uid:
                    return False
                if leaf and stat.S_ISLNK(info.st_mode):
                    continue  # Tracked link itself; never follow it here.
                if (not leaf and not stat.S_ISDIR(info.st_mode)
                        or leaf and not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode))
                        or info.st_mode & 0o022):
                    return False
                checked.add(path)
    except (OSError, ValueError):
        return False
    return True


@contextlib.contextmanager
def preparation_progress():
    """Keep native Python and inherited subprocess stdout out of CLI JSON."""
    sys.stdout.flush()
    sys.stderr.flush()
    saved = os.dup(1)
    try:
        os.dup2(2, 1)
        with contextlib.redirect_stdout(sys.stderr):
            yield
    finally:
        try:
            sys.stderr.flush()
        finally:
            os.dup2(saved, 1)
            os.close(saved)


def report_diagnostic(error):
    print(deploy_install.DIAGNOSTIC_PREFIX + deploy_install.diagnostic(error), file=sys.stderr)


def collect(root, user, revision, *, phase="plan"):
    if phase not in ("plan", "prepare", "activate", "verify"):
        raise ValueError("Unknown preflight phase")
    root = safe_identity(root, user, revision)
    account = pwd.getpwnam(user)
    checks = []

    def check(name, ok, detail):
        checks.append({"check": name, "status": "PASS" if ok else "BLOCK",
                       "detail": detail})

    check("identity", account.pw_uid != 0 and account.pw_uid == os.getuid(),
          "Run as the designated non-root service user")
    root_meta = metadata(root)
    check("root", root_meta.get("state") == "directory"
          and root_meta.get("uid") == account.pw_uid
          and not int(root_meta.get("mode", "777"), 8) & 0o022,
          "Checkout must belong to service user and not be group/other-writable; use umask 022 before clone")
    head = query(["git", "rev-parse", "HEAD"], cwd=root)
    origin = query(["git", "remote", "get-url", "origin"], cwd=root)
    dirty = query(["git", "status", "--porcelain", "--untracked-files=normal"], cwd=root)
    top = query(["git", "rev-parse", "--show-toplevel"], cwd=root)
    check("source", head == revision and top == str(root), "Exact reviewed checkout required")
    check("origin", origin in ORIGINS, "Authoritative fork HTTPS origin required")
    check("checkout", dirty == "", "Unexplained tracked/untracked changes block preparation")
    if phase == "plan":
        check("tracked_permissions", tracked_permissions(root, account.pw_uid, query),
              "Tracked files and parent directories must belong to service user and not be group/other-writable; inspect modes locally")
        check("bootstrap", metadata(root / "venv")["state"] == "absent",
              "Existing venv requires separate ownership/receipt verification; never overwrite")
    elif phase in ("activate", "verify"):
        check("bootstrap", metadata(root / "venv")["state"] == "symlink",
              "Prepared bootstrap must be present; receipt verified by operation")
    # Prepare verifies absence or a completed receipt under its native lock.
    check("configuration", metadata(root / ".env")["state"] in (("absent", "file") if phase == "plan" else ("file",)),
          "Configuration links and special files require review; values not inspected")
    try:
        free = shutil.disk_usage(root).free
    except OSError:
        free = 0
    try:
        loopback = any(line.split()[0] == "snd_aloop"
                       for line in Path("/proc/modules").read_text().splitlines() if line.strip())
    except OSError:
        loopback = None
    # Missing BT packages are preparation work, not evidence of a bad OS.
    preflight = canary_preflight.assess(
        system=platform.system(), machine=platform.machine(),
        codename=canary_preflight.os_codename(), python=sys.version_info[:3],
        free_bytes=free, uid=os.getuid(),
        commands={name: shutil.which(name) is not None
                  for name in (canary_preflight.REQUIRED_COMMANDS
                               + canary_preflight.BT_COMMANDS
                               + canary_preflight.OPTIONAL_COMMANDS)},
        bluetooth=False, legacy={name: canary_preflight.installed(name)
                                 for name in canary_preflight.LEGACY_PACKAGES},
        loopback=loopback)
    # Storage for a new environment is an install gate, not runtime health.
    building = phase == "plan" or (phase == "prepare" and not os.path.lexists(root / deploy_prepare.RECEIPT))
    for item in preflight["checks"]:
        if item["check"] == "free_space" and not building:
            item = {**item, "status": "WARN" if item["status"] == "BLOCK" else item["status"],
                    "detail": item["detail"] + "; environment creation not requested"}
        checks.append(item)
    inventory = []
    for path, disposition in host_manifest(account.pw_dir, user):
        inventory.append({"path": str(path), "classification": disposition,
                          **metadata(path)})
    for unit in (UNITS + LEGACY_UNITS if phase == "plan" else LEGACY_UNITS):
        load = query(["systemctl", "show", unit, "-p", "LoadState", "--value"])
        check("unit:" + unit, load == "not-found",
              "Existing or unobservable unit requires DEP-05 ownership review")
    try:
        rendered = render_units(root, user, revision) if root.is_dir() else {}
    except (OSError, ValueError):
        rendered = {}
    check("templates", len(rendered) == len(UNITS), "Native unit templates render correctly")
    passed = not any(c["status"] == "BLOCK" for c in checks)
    return {
        "schema": 1, "phase": phase, "root": str(root), "user": user,
        "reviewed_revision": revision, "checks": checks, "host_inventory": inventory,
        "planned_units": {name: {"sha256": hashlib.sha256(content.encode()).hexdigest(),
                                 "enable_during_prepare": False}
                          for name, content in rendered.items()},
        "bluetooth_commands": {name: shutil.which(name) is not None
                               for name in canary_preflight.BT_COMMANDS},
        "remaining_gates": [
            "Independent backup and host ownership reconciliation",
            "Package ownership, effective service/drop-in and privilege review",
            "Configuration validation, audio/GPIO/port and network checks",
            "Disk space including backup, package and environment overhead",
            "Native package transaction, locked bootstrap and explicit activation",
        ],
        "preliminary_checks_pass": passed,
        "ready_for_preparation": None if passed else False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "backup", "verify-backup", "restore", "seed-config", "prepare", "import-data", "activate", "verify", "install", "inspect-install", "reconcile-install", "update", "rollback", "update-status"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--user", required=True)
    parser.add_argument("--revision", required=True, help="Reviewed source/backup commit SHA")
    parser.add_argument("--backup", type=Path, help="New snapshot or existing verified snapshot")
    parser.add_argument("--backup-revision", help="Original backup source SHA (seed-config/import-data/install)")
    parser.add_argument("--destination", type=Path, help="New private restoration staging directory")
    parser.add_argument("--confirm-quiescent", action="store_true",
                        help="Confirm all application writers have stopped (backup or prepare)")
    parser.add_argument("--confirm-host-reviewed", action="store_true",
                        help="Confirm independent recovery backup, host audit and native package/BT changes (prepare only)")
    parser.add_argument("--confirm-hardware-reviewed", action="store_true",
                        help="Confirm wiring, pinmux, audio, physical clearance and supervised idle device (activate only)")
    parser.add_argument("--fresh-install", action="store_true",
                        help="Explicit new installation without application backup import (install only)")
    parser.add_argument("--recovery-action", choices=("resume-preparation", "finalize", "stop"),
                        help="Explicit interrupted-install reconciliation action")
    parser.add_argument("--initial-baseline", action="store_true",
                        help="Strict initial activation evidence check (verify only)")
    parser.add_argument("--release", help="Exact approved fork version tag (update only)")
    parser.add_argument("--target-commit", help="Exact approved release SHA (update/rollback)")
    parser.add_argument("--job-id", help="Native submission ID (update-status only)")
    parser.add_argument("--confirm-idle", action="store_true",
                        help="Confirm supervised idle device and no competing operator (update/rollback)")
    args = parser.parse_args(argv)
    if args.command in ("update", "rollback", "update-status"):
        submitting = args.command != "update-status"
        if (args.destination or args.fresh_install or args.recovery_action
                or args.initial_baseline or args.backup_revision
                or args.confirm_quiescent or args.confirm_hardware_reviewed
                or bool(args.release) != (args.command == "update")
                or bool(args.target_commit) != submitting
                or bool(args.backup) != submitting
                or args.confirm_idle != submitting
                or args.confirm_host_reviewed != submitting
                or bool(args.job_id) == submitting):
            parser.error("Update/rollback require approved target, current backup, host review and idle confirmation; update also requires release. Status requires job ID only.")
        try:
            root = safe_identity(args.root, args.user, args.revision)
            if Path(__file__).resolve().parents[1] != root or os.getuid() == 0 or pwd.getpwnam(args.user).pw_uid != os.getuid():
                raise ValueError("Wrong checkout or service account")
            if not collect(root, args.user, args.revision, phase="verify")["preliminary_checks_pass"]:
                raise ValueError("Preflight blocked")
            templates = render_units(root, args.user, args.revision)
            if submitting:
                if query(["sudo", "-n", "true"]) is None:
                    raise ValueError("Reviewed sudo policy required")
                result = deploy_managed.submit(
                    root, args.user, args.revision, templates, query, args.command,
                    snapshot=args.backup, version=args.release, commit=args.target_commit)
                print(json.dumps(result, indent=2))
                return 0  # Submission only; never a completed-update success.
            result = deploy_managed.status(root, args.user, args.revision, templates, query, args.job_id)
            print(json.dumps(result, indent=2))
            return 0 if result["operation_succeeded"] else 1 if result["terminal"] else 2
        except (ValueError, KeyError, OSError, RuntimeError, TypeError, ImportError,
                subprocess.SubprocessError, KeyboardInterrupt):
            print("Managed operation blocked or submission uncertain. Inspect native status locally before retrying; no completion or physical acceptance implied.", file=sys.stderr)
            return 1
    if args.release or args.target_commit or args.job_id or args.confirm_idle:
        parser.error("Managed software options require update, rollback or update-status")
    if args.initial_baseline and args.command != "verify":
        parser.error("--initial-baseline is only valid for verify")
    if args.command in ("inspect-install", "reconcile-install"):
        inspecting = args.command == "inspect-install"
        if (args.destination or args.fresh_install or args.confirm_hardware_reviewed
                or inspecting != (args.recovery_action is None)
                or (inspecting and (args.confirm_quiescent or args.confirm_host_reviewed))
                or (not inspecting and not (args.confirm_quiescent and args.confirm_host_reviewed))
                or bool(args.backup) != bool(args.backup_revision)
                or (args.backup and args.recovery_action != "resume-preparation")):
            parser.error("Inspect is read-only; reconciliation requires an action, host review and quiescence. Backup options only for preparation resume.")
        try:
            root = safe_identity(args.root, args.user, args.revision)
            if args.backup_revision:
                safe_identity(root, args.user, args.backup_revision)
            if (Path(__file__).resolve().parents[1] != root or os.getuid() == 0
                    or pwd.getpwnam(args.user).pw_uid != os.getuid()):
                raise ValueError("Wrong checkout or service account")
            if (query(["git", "rev-parse", "HEAD"], cwd=root) != args.revision
                    or query(["git", "rev-parse", "--show-toplevel"], cwd=root) != str(root)
                    or query(["git", "remote", "get-url", "origin"], cwd=root) not in ORIGINS
                    or query(["git", "status", "--porcelain", "--untracked-files=normal"], cwd=root) != ""):
                raise ValueError("Wrong or modified checkout")
            if inspecting:
                result = deploy_reconcile.inspect(root, args.user, args.revision, query)
            else:
                if args.recovery_action == "stop" and query(["sudo", "-n", "true"]) is None:
                    raise ValueError("Reviewed sudo policy required")
                result = deploy_reconcile.reconcile(
                    root, args.user, args.revision, render_units(root, args.user, args.revision),
                    query, args.recovery_action, snapshot=args.backup,
                    source_revision=args.backup_revision)
            print(json.dumps(result, indent=2))
            return 0
        except (ValueError, KeyError, OSError, RuntimeError, TypeError, ImportError,
                subprocess.SubprocessError, KeyboardInterrupt) as exc:
            report_diagnostic(exc)
            print("Inspection or reconciliation blocked. Check actual service state and private evidence locally; no safe shutdown is assumed.", file=sys.stderr)
            return 1
    if args.recovery_action:
        parser.error("--recovery-action is only valid for reconcile-install")
    if args.command == "install":
        if (args.destination or not args.confirm_host_reviewed or not args.confirm_quiescent
                or not ((args.fresh_install and not args.backup and not args.backup_revision)
                        or (not args.fresh_install and args.backup and args.backup_revision))):
            parser.error("Install requires host review, quiescence and exactly one fresh/backup mode")
        try:
            root = safe_identity(args.root, args.user, args.revision)
            if args.backup_revision:
                safe_identity(root, args.user, args.backup_revision)
            if (Path(__file__).resolve().parents[1] != root or os.getuid() == 0
                    or pwd.getpwnam(args.user).pw_uid != os.getuid()):
                raise ValueError("Wrong checkout or service account")
            # Check identity before creating even the ignored orchestration receipt/lock.
            if (query(["git", "rev-parse", "HEAD"], cwd=root) != args.revision
                    or query(["git", "rev-parse", "--show-toplevel"], cwd=root) != str(root)
                    or query(["git", "remote", "get-url", "origin"], cwd=root) not in ORIGINS):
                raise ValueError("Wrong source identity")
            result = deploy_install.install(root, args.user, args.revision, query,
                                            snapshot=args.backup, source_revision=args.backup_revision,
                                            fresh=args.fresh_install,
                                            hardware_reviewed=args.confirm_hardware_reviewed)
            print(json.dumps(result, indent=2))
            return 0
        except (ValueError, KeyError, OSError, RuntimeError, TypeError, ImportError,
                subprocess.SubprocessError, KeyboardInterrupt) as exc:
            report_diagnostic(exc)
            print("Install blocked or interrupted. Inspect private receipts and actual service state; do not retry blindly. No physical acceptance implied.", file=sys.stderr)
            return 1
    if args.fresh_install:
        parser.error("--fresh-install is only valid for install")
    if args.command in ("seed-config", "import-data"):
        if (not args.backup or not args.backup_revision or not args.confirm_quiescent
                or args.destination or args.confirm_host_reviewed or args.confirm_hardware_reviewed):
            parser.error("Import requires --backup, --backup-revision and --confirm-quiescent only")
        try:
            root = safe_identity(args.root, args.user, args.revision)
            safe_identity(root, args.user, args.backup_revision)
            if Path(__file__).resolve().parents[1] != root or os.getuid() == 0 or pwd.getpwnam(args.user).pw_uid != os.getuid():
                raise ValueError("Wrong checkout or service account")
            seeding = args.command == "seed-config"
            report = collect(root, args.user, args.revision, phase="plan" if seeding else "activate")
            if not report["preliminary_checks_pass"]:
                raise ValueError("Import preflight blocked")
            if seeding:
                result = deploy_import.seed_config(root, args.backup, args.user,
                                                   args.backup_revision, query)
            else:
                result = deploy_import.import_data(root, args.backup, args.user, args.revision,
                                                   args.backup_revision,
                                                   render_units(root, args.user, args.revision), query)
            print(json.dumps(result, indent=2))
            return 0
        except (ValueError, KeyError, OSError, RuntimeError, TypeError, ImportError,
                subprocess.SubprocessError, KeyboardInterrupt) as exc:
            report_diagnostic(exc)
            print("Import blocked or interrupted; review private snapshot and destination locally. No activation authorized.", file=sys.stderr)
            return 1
    if args.backup_revision:
        parser.error("--backup-revision is only valid for seed-config/import-data")
    if args.command in ("activate", "verify"):
        activating = args.command == "activate"
        if (args.backup or args.destination or args.confirm_host_reviewed
                or args.confirm_quiescent != activating or args.confirm_hardware_reviewed != activating):
            parser.error("Activate requires --confirm-quiescent and --confirm-hardware-reviewed; verify accepts neither")
        try:
            root = safe_identity(args.root, args.user, args.revision)
            if Path(__file__).resolve().parents[1] != root or os.getuid() == 0 or pwd.getpwnam(args.user).pw_uid != os.getuid():
                raise ValueError("Wrong checkout or service account")
            report = collect(root, args.user, args.revision, phase=args.command)
            if not report["preliminary_checks_pass"]:
                raise ValueError("Preflight blocked")
            if activating and query(["sudo", "-n", "true"]) is None:
                raise ValueError("Reviewed sudo policy required")
            operation = (deploy_activate.activate if activating else
                         deploy_activate.verify if args.initial_baseline else deploy_verify.verify)
            result = operation(root, args.user, args.revision, render_units(root, args.user, args.revision), query)
            print(json.dumps(result, indent=2))
            return 0
        except (ValueError, KeyError, OSError, RuntimeError, TypeError, ImportError,
                subprocess.SubprocessError, KeyboardInterrupt) as exc:
            report_diagnostic(exc)
            print("Activation or verification failed. Inspect local receipt and actual service state; stop the device manually if shutdown is not confirmed. No physical acceptance implied.", file=sys.stderr)
            return 1
    if args.confirm_hardware_reviewed:
        parser.error("--confirm-hardware-reviewed is only valid for activate")
    if args.command == "prepare":
        if args.backup or args.destination or not args.confirm_quiescent or not args.confirm_host_reviewed:
            parser.error("Prepare requires --confirm-quiescent and --confirm-host-reviewed; no snapshot options")
        try:
            root = safe_identity(args.root, args.user, args.revision)
            if Path(__file__).resolve().parents[1] != root:
                raise ValueError("Run prepare from the exact reviewed target checkout")
            if os.getuid() == 0 or pwd.getpwnam(args.user).pw_uid != os.getuid():
                raise ValueError("Wrong service account")
            report = collect(root, args.user, args.revision, phase="prepare")
            if not report["preliminary_checks_pass"]:
                raise ValueError("Preflight blocked")
            if query(["sudo", "-n", "true"]) is None:
                raise ValueError("Native package transaction needs reviewed sudo policy")
            with preparation_progress():
                result = deploy_prepare.prepare(root, args.user, args.revision,
                                                render_units(root, args.user, args.revision), query)
            print(json.dumps(result, indent=2))
            return 0
        except (ValueError, KeyError, OSError, RuntimeError, ImportError,
                subprocess.SubprocessError) as exc:
            report_diagnostic(exc)
            print("Preparation blocked or interrupted. No activation authorized; review private receipt and host state locally.", file=sys.stderr)
            return 1
    if args.confirm_host_reviewed:
        parser.error("--confirm-host-reviewed is only valid for prepare")
    if args.command == "plan":
        if args.backup or args.destination or args.confirm_quiescent:
            parser.error("Snapshot options are not valid for plan")
        try:
            result = collect(args.root, args.user, args.revision)
        except (ValueError, KeyError, OSError):
            print("Plan rejected: invalid identity or unavailable checkout/account", file=sys.stderr)
            return 2
        print(json.dumps(result, indent=2))
        return 0 if result["preliminary_checks_pass"] else 1
    if not args.backup or (args.command == "restore") != bool(args.destination):
        parser.error("Snapshot commands require --backup; restore additionally requires --destination")
    if args.confirm_quiescent != (args.command == "backup"):
        parser.error("Backup requires --confirm-quiescent; other commands must omit it")
    try:
        root = safe_identity(args.root, args.user, args.revision)
        account = pwd.getpwnam(args.user)
        uid = os.getuid()
        if uid == 0 or account.pw_uid != uid:
            raise ValueError("Wrong service account")
        if args.command == "backup":
            if (query(["git", "rev-parse", "HEAD"], cwd=root) != args.revision
                    or query(["git", "rev-parse", "--show-toplevel"], cwd=root) != str(root)
                    or query(["git", "remote", "get-url", "origin"], cwd=root) not in ORIGINS):
                raise ValueError("Unverified source identity")
            # Never stop services here. Foreground writers and other processes
            # are the operator's responsibility; an unknown state blocks backup.
            for unit in UNITS + LEGACY_UNITS:
                load = query(["systemctl", "show", unit, "-p", "LoadState", "--value"])
                active = query(["systemctl", "show", unit, "-p", "ActiveState", "--value"])
                if load not in ("loaded", "not-found", "masked") or active != "inactive":
                    raise ValueError("Service/timer is active or unobservable")
            manifest = deploy_backup.create(root, args.backup, args.user, args.revision, uid)
        elif args.command == "verify-backup":
            manifest = deploy_backup.verify(root, args.backup, args.user, args.revision, uid)
        else:
            manifest = deploy_backup.stage(root, args.backup, args.destination,
                                           args.user, args.revision, uid)
        result = deploy_backup.summary(manifest)
        result["operation"] = args.command
        result["restoration_staged"] = args.command == "restore"
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, KeyError, OSError, RuntimeError, RecursionError):
        print("Snapshot operation failed; no live restore performed. "
              "Review private paths, service state, source identity, space and integrity locally.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
