# ADR-016 — Audio source arbitration

## Final owner clarification — upstream-first implementation scope

Preserve upstream AI, telephone, local-song and wake-word lifecycles, native
call/AI AEC, and native recovery after calls. Do not introduce a replacement
global state machine or change existing upstream priorities unnecessarily.
The new peer-source arbitration is limited to Bluetooth media versus Sendspin:
the latest valid new playback request wins; connection/reconnection, retry
and ordinary PCM arrivals cannot seize ownership. Adapt Sendspin to the
existing upstream external-audio ownership and teardown interfaces with
minimal changes. Keep the one-renderer, stale-generation rejection and
motor-stop safety invariants. No new HA integration.

Retain the previously approved single-press immediate music cutoff (phone
answer/hang-up controls take precedence). Do not wait for a remote pause
acknowledgement or double-press timer. Preserve native AI session controls.
Resume eligible interrupted music where supported by the existing lifecycle
and source adapter, but do not redesign native call/AI recovery or add a
generic resume stack. Do not automatically restart an interrupted AI session.
Local songs retain native ownership/lifecycle rather than joining a new
three-way peer-source arbiter. Multiroom and source-independent wake-word AEC
(OI-C05-001) remain deferred.

This clarification supersedes earlier broad arbiter proposals and any
conflicting wording below. C05.9 is now a minimal extension of upstream
ownership for BT/Sendspin, with regression coverage for unchanged upstream
behavior, immediate button cutoff, simultaneous play requests, reconnect,
pause failure and stale frames. Implementation and physical verification
remain pending.


Status: owner-approved policy, implementation pending. Initial release scope:
AI, Bluetooth media and calls, local songs, standalone Sendspin, UAME. Music
Assistant remains optional; no new HA-specific integration.

## Required policy

| ID | Requirement |
|---|---|
| ARB-01 | Exactly one active speaker playback owner and at most one microphone consumer. |
| ARB-02 | Explicit AI activation preempts all music. |
| ARB-03 | Protect an answered Bluetooth call from AI activation and music; retain native call button controls. Ringing alone does not seize playback. |
| ARB-04 | Bluetooth media, Sendspin and standalone local songs have equal priority. |
| ARB-05 | Latest valid new playback request wins among media sources. |
| ARB-06 | Connection, reconnection, retries and ordinary PCM arrivals do not trigger takeover. |
| ARB-07 | Invalidate displaced session generations; reject stale PCM and motion. |
| ARB-08 | Automatically resume one eligible media source after temporary AI/call interruption, unless user stopped or replaced it, or source is unavailable. No resume stack or automatic fallback after normal media replacement. |
| ARB-09 | Initial Sendspin operation is standalone only; multiroom/group integration deferred. Verify MA compatibility; no group-wide pause/resume. |
| ARB-10 | Suspend wake-word detection during all music, AI sessions and calls, as upstream does. Physical activation of AI must remain available during music. Rearm wake word after playback and acoustic tail end. |
| ARB-11 | Use existing playback worker and motor scheduler, no competing ALSA output or direct GPIO from media adapters. |
| ARB-12 | Failed transitions safely release ownership, invalidate stale work and stop motors. |

During AI or an answered call, media cannot preempt. Reject new media
requests rather than maintaining an unbounded queue (proposed initial
implementation). Pause a displaced source where supported. If pause fails,
discard its PCM and require a new deliberate play request; do not allow
packet-driven takeover loops. Resume only after verifying source eligibility
and a fresh ownership grant. For explicit AI activation during music, choose
a deterministic button gesture while preserving existing BT playback controls
where feasible. Exact gesture and incoming call answered during an active
AI session remain detailed-design edge cases; an established call is protected.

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
- Initial implementation preserves AI/call AEC and follows the upstream
  wake-word suspension strategy for every music source. The central arbiter
  must distinguish protected calls from media so physical AI activation
  can interrupt music. Do not simply retain the current blanket BT block.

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

1. Pure arbiter with table-driven event sequence tests: latest explicit
   media request, protected AI/calls, reconnect and stale packets ignored,
   one suspended source, explicit stop, pause failure and simultaneous requests.
2. Integrate ownership tokens into native playback worker and UAME; invalidate
   old generation before handoff, flush only its pending audio, stop old motors,
   account for in-flight writes and microphone release. Bound network operations
   and reject stale callbacks; no unbounded lock hold.
3. Adapt native BT/button/local song lifecycle and Sendspin to arbiter. Retain
   wake-word suspension and rearm behavior; validate physical gesture and call
   controls. Test source pause/resume and MA standalone operation, including
   disconnect/reconnect without accidental takeover.
4. Lock Sendspin production dependencies and qualify network playback and
   canary hardware; multiroom and OI-C05-001 not prerequisites.

This document records accepted policy, not implemented behavior. No code,
device settings, release or deployment changed by this documentation commit.

## Owner clarification — physical button priority

The phone call has first priority; the physical button has second priority.
A single valid button press during any music (BT, Sendspin, standalone local)
must immediately revoke the music's local output/motion permission and initiate
AI activation, without waiting for a remote pause acknowledgement or a double
press timer. Retain one eligible suspended music record for resumption under
ARB-08. Actual audible cutoff is bounded by in-flight audio/device buffering;
measure it. This supersedes the previously unresolved media button gesture.
Do not change native button behavior for an active or ringing call (answer
or hang up), or normal AI session controls. Preserve debounce/release gating.

Upstream source follow-up: controls.py:58–70 checks ringing before AI or media
button handling; watcher.py:233–280 stops the active AI session when the call
route takes over and rearms idle wake-word capture on exit. ringer.py:105–139
suppresses Billy's local ringtone when AI or Bluetooth owns audio. The
BLUETOOTH_RINGTONE=phone option can take over during ringing; with the default
billy setting the watcher waits for the answered call. Keep the native call
path as the reference. Proposed detailed policy: terminate (not automatically
recreate) AI on answered-call takeover, preserve any previously eligible
suspended music record, and restore it after call ends; otherwise return to
idle. This AI/call recovery detail is subject to owner confirmation.

Documentation only; arbitration implementation and device testing pending.
