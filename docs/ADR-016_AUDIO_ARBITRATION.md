# ADR-016 — Audio source arbitration

Status: owner-approved policy; implementation and physical verification pending.
This consolidated revision supersedes earlier proposals for a global arbiter,
single-press immediate AI activation during music, and generalized media recovery.

## Scope and requirements

Preserve upstream AI, telephone, local-song, wake-word, AEC and button
lifecycles, including native post-call recovery. Do not implement a
replacement global state machine. The only new peer-source arbitration
is Bluetooth media versus standalone Sendspin; use existing external-audio
ownership and teardown mechanisms with minimal changes.

| ID | Requirement |
|---|---|
| ARB-01 | Exactly one active speaker playback owner and at most one microphone consumer. |
| ARB-02 | Preserve native AI/media takeover and session lifecycle. |
| ARB-03 | Preserve native telephone priority, ringing policy, answer/hang-up controls and call AEC. |
| ARB-04 | Bluetooth media and Sendspin have equal external-media priority. Local songs retain native lifecycle. |
| ARB-05 | Latest valid new playback request wins between BT media and Sendspin. |
| ARB-06 | Connection, reconnection, retries and ordinary PCM arrivals do not by themselves trigger takeover. |
| ARB-07 | Invalidate displaced ownership generations; reject stale PCM and motion. |
| ARB-08 | Preserve native recovery semantics; no new automatic AI restart or generic suspended-source stack. |
| ARB-09 | Standalone Sendspin only initially; multiroom/group integration deferred. |
| ARB-10 | Preserve native wake-word suspension during music, AI sessions and calls; rearm according to upstream on return to standby. |
| ARB-11 | Use the existing audio renderer and motor scheduler; no competing ALSA output or direct GPIO from adapters. |
| ARB-12 | Failed transitions release ownership safely and stop stale motion. |
| ARB-13 | Preserve native physical-button semantics; implement equivalent controls for Sendspin. |

Pause a displaced external media source where supported. If it continues
sending PCM after losing ownership, discard those frames and require a new
valid play request to reclaim ownership. Avoid retry-driven takeover loops.
Retain native call priority; the default Billy ringtone is suppressed when
busy, while the optional phone ringtone mode can take ownership during
ringing as upstream permits. Do not restart a terminated AI conversation.

## Physical button behavior (final owner-approved decision)

| Current state | Action |
|---|---|
| Incoming call | Single press answers, native priority. |
| Active telephone call | Single press hangs up. |
| AI session | Native interruption and session-stop behavior. |
| Local song | Single press stops playback and ends the session. |
| Bluetooth media | Single press toggles pause/resume after native 350 ms double-tap detection; double press exits media to AI standby. |
| Sendspin media | Match Bluetooth media single/double-press behavior, including return to AI standby rather than automatically starting an AI session. |
| Idle | Native AI activation, subject to existing paused-media button context. |

Do not change the existing BT gesture logic, timing, debounce, release gating,
or telephone controls simply to introduce Sendspin. Reuse the gesture
mechanism where practical. For Sendspin, ensure a double press locally
releases playback ownership even if remote pause fails, and reject lingering
frames. Native BT pause/resume is not a requirement to automatically resume
music after every AI conversation or call. Preserve upstream recovery and
only implement the corresponding Sendspin behavior.

Source: pinned upstream bluetooth/controls.py (DOUBLE_TAP_SECONDS = 0.35,
handle_button, _single_press, _exit_worker, end_takeover), button.py
(on_button, _handle_active_session_button_press, _stop_active_session),
and bluetooth/watcher.py (_run_session).

## Native upstream wake-word and AEC evidence

Pinned upstream v2.9.0: 47a30169a542b4c8795c81ce7d588a5af4239d85.

- application/core/button.py:197–225 blocks wake-word microphone access during
  Bluetooth and active sessions; 453–508 stops the listener for takeover;
  596–630 rejects AI triggers during Bluetooth. 778–784 explicitly describes
  the lack of AEC in wake-word monitoring and delays rearming after songs.
- application/core/wakeword/listener.py:157–241 owns a RawInputStream,
  queues PCM, downmixes and resamples for Porcupine/OpenWakeWord; no AEC.
- application/core/echo_canceller.py uses native WebRTC AEC3 with 48 kHz
  mono 10 ms frames, delay accounting, noise suppression, AGC and post-AEC VAD.
- application/core/audio.py:106 constructs AI AEC from AEC_ENABLED (default
  false); AI render paths feed the playback reference. Native song rendering
  does not feed it. Bluetooth render_external_pcm uses a session canceller;
  bluetooth/endpoints.py:68–80 initializes call AEC when requested
  (default true). BT media does not capture the mic.
- Initial implementation preserves native AI/call AEC and wake-word suspension
  during music. Sendspin follows native Bluetooth media entry/exit behavior.

## OI-C05-001 — Wake-word activation during music playback

Status: OPEN / DEFERRED. Not a first-release blocker. Owner requests that
future AEC/wake-word functionality be source-agnostic across BT, Sendspin
and local music. This is distinct from UAME, which already analyzes PCM.

Future design: tap actual rendered PCM after gain/mute and channel handling
at the common renderer, account for output/capture latency and 10 ms framing,
and use existing EchoCanceller/WebRTC AEC3 for local wake-word mic processing.
No ALSA loopback. Do not feed future network-buffer audio as if audible.
Preserve native AI and call behavior, exclusive mic access, per-generation
timing, bounded buffers and privacy (no idle/music mic PCM to cloud or phone).
AEC failure while music plays must fall back to disabled wake-word detection,
not raw mic recognition. Determine whether existing AEC objects can be reused
or need separate session state. Validate CPU, latency, echo cancellation,
false triggers (including lyrics containing wake phrase), detection at several
music volumes, source handoffs and physical activation. Do not enable before
physical qualification. Revisit after standalone playback/arbitration works.


## Implementation and verification gates

1. Extend native external-media ownership minimally to distinguish BT and
   Sendspin, preserving call/AI/local-song lifecycle.
2. Verify equal-priority new-play requests, simultaneous events, stale frames,
   reconnect and pause failure; serialize handoff and stop stale motors.
3. Adapt Sendspin to native pause/resume and double-press media exit, verify
   existing Bluetooth button and call controls remain unchanged.
4. Lock Sendspin dependencies and qualify standalone MA playback and hardware.
   Multiroom and OI-C05-001 are not prerequisites.

Documentation only; no implementation or device behavior changed by this revision.

## Owner-approved refinement: literal MQTT announcements (B12.5)

Non-interactive native SAY preempts the current AI conversation, waits for
capture/session teardown and old PCM drain, then renders one literal clip
using the existing playback worker and motor scheduler. Hold native session
admission and suspend wake-word capture until completion. No automatic AI
resume or mic opening during playback. Abort rather than detach a still-live
session; preserve native Bluetooth priority, physical stop and process
shutdown. Reject local songs during the announcement, and ignore announcements
while a song is active; song-versus-announcement priority was not specified
by the owner, so preserve the active song. Interactive SAY uses the native
tracked session entry point, not an independent microphone-owning session.
No DSP/AEC/threshold changes. Physical acceptance remains pending.
