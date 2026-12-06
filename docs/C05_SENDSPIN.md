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
Standalone player only initially; defer multiroom/group integration. Retain protocol-required clock handling for single-player playback. Verify actual Music Assistant standalone/group eligibility and avoid group-wide control side effects. Use the common playback ownership policy, suspend wake-word capture during Sendspin music as upstream does for Bluetooth/local music, and permit explicit AI activation with a physical gesture. Resume eligible interrupted music. Native AI/call AEC unchanged. Source-independent AEC for wake-word detection during music is OI-C05-001, deferred. No additional Home Assistant integration.

Final owner clarification: implement only BT-versus-Sendspin peer arbitration (latest valid play request wins). Preserve upstream AI/call/local-song lifecycle and AEC. Keep immediate single-button music cutoff and native phone controls; avoid global arbiter redesign. See ADR-016 final clarification.
