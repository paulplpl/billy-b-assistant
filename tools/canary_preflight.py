#!/usr/bin/env python3
"""Read-only preflight for Billy's Python 3.13 Raspberry Pi canary.

Does not start/stop services, open sound devices, read .env, claim GPIO,
install packages or modify files. A successful result is not hardware
acceptance. Run as the intended service user, not root.
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from billy_runtime.environments import MINIMUM_FREE_BYTES as REQUIRED_FREE_BYTES
REQUIRED_COMMANDS = ("git", "dpkg-query")
OPTIONAL_COMMANDS = ("ffmpeg",)
BT_COMMANDS = ("bluetoothctl", "pw-cat", "pw-dump", "wireplumber")
LEGACY_PACKAGES = ("mpc", "mpd", "alsa-utils")


def os_codename():
    try:
        return platform.freedesktop_os_release().get("VERSION_CODENAME", "")
    except OSError:
        return ""


def installed(package):
    try:
        result = subprocess.run(
            ["dpkg-query", "-W", "-f=${db:Status-Status}", package],
            capture_output=True, text=True, timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.returncode == 0 and result.stdout.strip() == "installed"


def assess(*, system, machine, codename, python, free_bytes, uid,
           commands, bluetooth, legacy, loopback):
    """Pure checks, separate from local observation for hardware-free CI."""
    checks = []

    def add(name, good, detail, *, required=True):
        checks.append({"check": name,
                       "status": "PASS" if good else ("BLOCK" if required else "WARN"),
                       "detail": detail})

    add("platform", system == "Linux" and machine in ("aarch64", "arm64"),
        f"{system} / {machine}; 64-bit Linux required")
    add("distribution", codename == "trixie",
        f"{codename or 'unknown'}; supported baseline is Trixie")
    add("python", tuple(python[:2]) == (3, 13),
        ".".join(map(str, python)))
    add("free_space", free_bytes >= REQUIRED_FREE_BYTES,
        f"{free_bytes / 1024**3:.1f} GiB free; minimum {REQUIRED_FREE_BYTES / 1024**3:g} GiB before environment preparation")
    add("service_user", uid != 0, "Run as the intended non-root service user")
    for command in REQUIRED_COMMANDS + (BT_COMMANDS if bluetooth else ()):
        add(f"command:{command}", bool(commands.get(command)),
            "available" if commands.get(command) else "missing from PATH")
    add("optional:ffmpeg", True,
        "available for local conversion/USB webcam" if commands.get("ffmpeg")
        else "not installed; prepare audio on server; USB webcam unavailable")
    for name in ("mpc", "mpd"):
        present = legacy.get(name)
        add(f"legacy:{name}", present is False,
            ("installed; not required by Billy, leave in place until migration is verified"
             if present else "not installed" if present is False else "unknown"),
            required=False)
    add("legacy:snd_aloop", loopback is False,
        ("loaded; investigate old routing before retiring it" if loopback
         else "not loaded" if loopback is False else "unknown"),
        required=False)
    return {"ready_for_preparation": not any(c["status"] == "BLOCK" for c in checks),
            "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                        help="Existing filesystem directory for the candidate checkout")
    parser.add_argument("--bluetooth", action="store_true",
                        help="Require the Bluetooth command-line prerequisites")
    args = parser.parse_args()
    if not args.root.is_dir():
        parser.error("--root must be an existing directory")
    try:
        loopback = any(line.split()[0] == "snd_aloop"
                       for line in Path("/proc/modules").read_text().splitlines() if line.strip())
    except OSError:
        loopback = None
    result = assess(
        system=platform.system(), machine=platform.machine(),
        codename=os_codename(), python=sys.version_info[:3],
        free_bytes=shutil.disk_usage(args.root).free,
        uid=os.getuid() if hasattr(os, "getuid") else 0,
        commands={name: shutil.which(name) is not None
                  for name in REQUIRED_COMMANDS + BT_COMMANDS + OPTIONAL_COMMANDS},
        bluetooth=args.bluetooth,
        legacy={name: installed(name) for name in LEGACY_PACKAGES},
        loopback=loopback,
    )
    print(json.dumps(result, indent=2))
    return 0 if result["ready_for_preparation"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
