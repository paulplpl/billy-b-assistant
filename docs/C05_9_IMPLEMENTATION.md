# C05.9 — Narrow external media ownership, increment A

ADR-016 is authoritative. No new global audio state machine.

This increment extends bluetooth/mode.py's existing claim and lock with
explicit monotonic peer-play tickets (BT and Sendspin). The latest accepted
ticket supersedes previous peer permission; an active native claim must
release before another claim is admitted. Duplicate/old play events,
canceled tickets and queued requests during calls cannot acquire a peer claim.
Existing callers of claim(route) retain native behavior.

SharedEndpoints now attaches a generation-scoped output permit to real
external PCM queue items. The single playback worker checks this permit
before audio or movement; retirement prevents later rendering, waits for an
in-flight write to finish, removes only that generation's queued blocks,
and stops the native motors. This applies even with UAME disabled.
No physical output device is added. Native Bluetooth controls, watcher,
AI/call handling and wake-word lifecycle are otherwise unchanged.

Scope limitation: the peer ticket API is not yet connected to actual
BT/Sendspin play events; the silent Sendspin probe remains silent and is not
started by the service. Do not treat this increment as completed C05.9 or
a working network player. In particular native route observation alone
does not reliably distinguish deliberate BT playback from reconnect/retry.
Next increment must establish event mapping, integrate the native watcher
handoff and Sendspin callbacks, mirror native 350 ms button gestures, and
verify physical release/motor safety and MA standalone interoperability.
Do not enable a synthetic Sendspin route in existing BT button controls
until that adapter is wired. Production dependency locks and real MA
testing remain open. Tests use synthetic PCM, mock output and no GPIO.
