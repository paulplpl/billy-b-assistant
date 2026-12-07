#!/usr/bin/env python3
"""Explicitly invoked, receive-only Sendspin / Music Assistant feasibility probe.

No ALSA output, GPIO, application startup or automatic LAN discovery. This
diagnostic registers a temporary test player and consumes timestamped PCM only.
Do not use it as a real speaker; it is intentionally silent.
"""
import argparse
import asyncio
from importlib.metadata import version
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "application"))
from core.sendspin_buffer import TimestampedPCMBuffer
from core.uame import MotionAnalyzer


async def run(args):
    if sys.version_info[:2] != (3, 13):
        raise RuntimeError("Use Billy's Python 3.13 environment")
    if version("aiosendspin") != "11.0.0":
        raise RuntimeError("Probe requires the reviewed aiosendspin==11.0.0")
    from aiosendspin.client import SendspinClient
    from aiosendspin.client.models import PairingSupport
    from aiosendspin.models.player import ClientHelloPlayerSupport, SupportedAudioFormat
    from aiosendspin.models.types import AudioCodec, Roles
    from aiosendspin.noise.keys import Identity
    from aiosendspin.noise.trust_store import FileClientPairingStore

    url = urlsplit(args.url)
    if url.scheme not in ("ws", "wss") or not url.hostname or url.username or url.password:
        raise ValueError("Use an explicit trusted Sendspin WebSocket URL without credentials")
    if not args.pair and not args.server_id:
        raise ValueError("Specify the trusted --server-id, or use --pair for operator-approved first pairing")

    state = args.state_dir.expanduser().resolve()
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    if state.stat().st_uid != os.getuid() or state.stat().st_mode & 0o077:
        raise PermissionError("Use a private state directory (owner only, mode 0700)")
    key = state / "identity.bin"
    if key.exists():
        if key.is_symlink() or key.stat().st_uid != os.getuid() or key.stat().st_mode & 0o077:
            raise PermissionError("Identity must be a private regular file")
        identity = Identity.from_private_bytes(key.read_bytes())
    else:
        identity = Identity.generate()
        fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as out:
            out.write(identity.private_bytes)
    store = await FileClientPairingStore.open(state / "pairing.json")

    async def display(code, *, grouped):
        if code is not None:
            print("Confirm this pairing code in Music Assistant:", grouped or code, flush=True)

    pairing = PairingSupport(pairing_code_display=display) if args.pair else None
    client = SendspinClient(
        identity=identity, client_name=args.name, roles=[Roles.PLAYER],
        pairing_store=store, pairing_support=pairing,
        player_support=ClientHelloPlayerSupport(
            supported_formats=[SupportedAudioFormat(
                codec=AudioCodec.PCM, channels=2, sample_rate=48000, bit_depth=16)],
            buffer_capacity=2 * 1024 * 1024),
        state_supported_commands=[],
    )
    buf = TimestampedPCMBuffer()
    analyzer = MotionAnalyzer(48000)
    stopped = asyncio.Event()
    stats = {"chunks": 0, "frames": 0, "tail": 0, "head": 0, "format_errors": 0,
             "unsynchronized": 0}

    def reset(*_):
        buf.clear()
        analyzer.reset()

    def receive(timestamp, payload, fmt, _send_ahead):
        p = fmt.pcm_format
        if fmt.codec != AudioCodec.PCM or (p.sample_rate, p.channels, p.bit_depth) != (48000, 2, 16):
            stats["format_errors"] += 1
            return
        if not client.is_time_synchronized():
            stats["unsynchronized"] += 1
            return
        try:
            buf.push(client.compute_play_time(timestamp), payload, client.now_us())
        except ValueError:
            stats["format_errors"] += 1

    client.add_stream_start_listener(reset)
    client.add_stream_clear_listener(reset)
    client.add_stream_end_listener(reset)
    client.add_disconnect_listener(stopped.set)
    client.add_audio_chunk_listener(receive)
    if args.pair:
        client.open_pairing_window()
    try:
        await client.connect(args.url, expected_server_id=args.server_id)
        print("Connected silent diagnostic player. Select it in Music Assistant.", flush=True)
        deadline = asyncio.get_running_loop().time() + args.seconds
        while not stopped.is_set() and asyncio.get_running_loop().time() < deadline:
            item = buf.pop_due(client.now_us())
            if item is None:
                await asyncio.sleep(0.005)
                continue
            _, raw = item
            stereo = np.frombuffer(raw, dtype="<i2").reshape(-1, 2)
            mono = stereo.astype(np.int32).mean(axis=1).astype(np.int16)
            result = analyzer.process(mono)
            stats["chunks"] += 1
            stats["frames"] += mono.size
            stats["tail"] += int(result.tail)
            stats["head"] += int(result.head)
    finally:
        reset()
        await client.disconnect()
        print({**stats, "dropped": buf.dropped}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--server-id")
    parser.add_argument("--pair", action="store_true")
    parser.add_argument("--name", default="Billy Sendspin diagnostic (silent)")
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--state-dir", type=Path,
                        default=Path.home() / ".local/state/billy-sendspin-probe")
    args = parser.parse_args()
    if not 1 <= args.seconds <= 600:
        parser.error("--seconds must be 1–600")
    asyncio.run(run(args))
