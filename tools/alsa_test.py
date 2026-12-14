#!/usr/bin/env python3
"""Operator-run ALSA speaker/microphone acceptance test.

Uses explicit ALSA card IDs, not changing numerical card indexes. No GPIO,
network, Python audio dependencies, service management, or mixer changes.
The operator must stop competing audio applications and set a safe volume.
Temporary microphone recordings are removed on normal exit or Ctrl-C.
Never execute the physical tests in CI.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

COMMANDS = ("aplay", "arecord", "speaker-test", "amixer")


def card_id(value):
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*", value):
        raise argparse.ArgumentTypeError("Use an ALSA card ID from aplay/arecord -l")
    return value


def pcm(card, device):
    return f"plughw:CARD={card},DEV={device}"


def device_number(value):
    try:
        number = int(value)
    except ValueError:
        number = -1
    if not 0 <= number <= 255:
        raise argparse.ArgumentTypeError("Expected device number 0..255")
    return number


def run(command, timeout=15):
    print("+ " + " ".join(command), flush=True)
    subprocess.run(command, check=True, timeout=timeout)


def confirm(message):
    if input(message + " [y/N] ").strip().lower() not in {"y", "yes"}:
        raise RuntimeError("Operator did not confirm; test not passed")


def enumerate_devices():
    run(["aplay", "-l"])
    run(["arecord", "-l"])


def exercise(speaker, mic, speaker_device=0, mic_device=0):
    output = pcm(speaker, speaker_device)
    capture = pcm(mic, mic_device)
    run(["amixer", "-c", speaker, "scontents"])
    confirm("Audio services stopped, intended devices selected and volume safe?")
    run(["speaker-test", "-D", output, "-c", "2", "-r", "48000",
         "-F", "S16_LE", "-t", "sine", "-l", "1"], timeout=30)
    confirm("Speaker test audible and clean?")
    with tempfile.TemporaryDirectory(prefix="billy-alsa-") as temporary:
        recording = str(Path(temporary) / "mic-test.wav")
        confirm("Ready to speak for the next five seconds? Recording stays local.")
        run(["arecord", "-D", capture, "-f", "S16_LE", "-r", "48000",
             "-c", "1", "-d", "5", recording], timeout=15)
        run(["aplay", "-D", output, recording], timeout=15)
        confirm("Recorded speech audible and intelligible?")
    print("PASS: operator-confirmed basic ALSA playback and capture.")
    print("Native PortAudio format/device selection and Bluetooth coexistence remain separate tests.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="List devices only; no recording or playback")
    parser.add_argument("--speaker", type=card_id, help="ALSA playback card ID")
    parser.add_argument("--mic", type=card_id, help="ALSA capture card ID")
    parser.add_argument("--speaker-device", type=device_number, default=0)
    parser.add_argument("--mic-device", type=device_number, default=0)
    args = parser.parse_args(argv)
    if args.list and (args.speaker or args.mic):
        parser.error("Use --list separately from --speaker/--mic")
    if not args.list and not (args.speaker and args.mic):
        parser.error("Specify --list or both --speaker and --mic")
    if not args.list and (os.getuid() == 0 or not sys.stdin.isatty()):
        parser.error("Run the hardware test interactively as the non-root service user")
    required = COMMANDS[:2] if args.list else COMMANDS
    missing = [name for name in required if not shutil.which(name)]
    if missing:
        print("Missing ALSA utilities: " + ", ".join(missing) +
              ". Install alsa-utils if needed.", file=sys.stderr)
        return 1
    try:
        enumerate_devices()
        if not args.list:
            exercise(args.speaker, args.mic, args.speaker_device, args.mic_device)
        return 0
    except (OSError, subprocess.SubprocessError, RuntimeError, EOFError, KeyboardInterrupt) as exc:
        print(f"NOT PASSED: {exc or type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
