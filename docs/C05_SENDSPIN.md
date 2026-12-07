# C05.6 — Sendspin / Music Assistant feasibility

Owner approved: use Python 3.13; no mandatory HA integration beyond existing
upstream. Music Assistant is the music provider, controller and server. Billy
is a Sendspin player, not a service-specific client. No independent Spotify
authentication, HA custom integration, audio sidecar or ALSA loopback.

Reviewed source: https://github.com/Sendspin/aiosendspin/tree/11c62537c1adc333321ee77ed2811a3fea4c3f9e (11.0.0).
The library implements handshake, encryption/pairing, protocol messages and
clock conversion, but audio callbacks contain the negotiated encoded payload;
it is not a complete player. Advertise PCM only initially. Reference CLI's
Sendspin 1.0 support requires Music Assistant 2.10.7+; verify compatibility
with the actual installed MA and library version.

This commit adds a bounded timestamped PCM buffer and an explicitly invoked
**silent receive-only diagnostic** (tools/sendspin_probe.py). It connects to an
operator-specified trusted server URL, uses private persisted identity/pairing
state, receives 48 kHz stereo s16 PCM, consumes it on the converted local
clock, and reports aggregate UAME analysis counts. It never opens ALSA or
moves motors. No automatic discovery or service startup yet; aiosendspin
11.0.0 is listed in a prototype input file, not added to production locks.
The actual API handshake, pairing and playback delivery remain untested.

Before activating a real player:
- resolve and hash dependencies in the existing Python 3.13 ARM64 environment;
  verify no conflict with existing aiohttp/zeroconf/crypto dependencies;
- implement persistent device identity, mDNS discovery/listener, authenticated
  pairing UI, availability and volume/mute commands;
- extend native external-audio ownership minimally for BT media vs Sendspin;
  preserve upstream AI, call and local-song lifecycle, one output worker;
- extend timestamp buffer into scheduled rendering with actual output latency,
  clock drift correction, bounded queue, cancellation/clear and underrun policy;
  analyze the PCM that is actually rendered; preserve stereo output when possible;
- confirm Music Assistant discovery, playback, stop/seek/volume, reconnect,
  multiple Billy identities, and source takeover without HA-specific code;
- verify synchronization and physical motion on the canary before enabling.

Do not call this a working network speaker yet. Full standalone stream player is an acceptance gate; multiroom is deferred. These are requirements, not claims from a source commit.

## Owner-approved arbitration scope (ADR-016)
Standalone player only; multiroom deferred. Retain protocol-required clock
handling. Extend native ownership only for BT versus Sendspin, latest valid
new playback request wins. Preserve upstream AI, telephone, local-song,
wake-word, AEC and recovery lifecycle. Mirror native BT button behavior:
single press toggles pause/resume after the 350 ms double-tap window; double
press exits media to AI standby, not automatic AI conversation startup.
Native telephone controls take precedence. No independent global arbiter,
additional HA integration or generic resume stack. OI-C05-001 remains open.
Verify MA standalone operation, remote pause/resume, local exit on pause
failure, stale-frame rejection and unchanged upstream controls.
