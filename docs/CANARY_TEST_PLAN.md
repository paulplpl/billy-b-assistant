# Canary deployment and acceptance — CP-01

Status: controlled foreground canary testing in progress. No tag, release,
main merge, systemd activation or production deployment.
The tested code baseline before this preparation increment is
99344e4e349594240d4bf5a1c7813b8420abd3d2 (regression workflow
47631255091 succeeded). Recheck CI for the exact candidate selected.

## Dependency disposition

MPC is an MPD client. Neither mpc nor mpd is required by the integrated
native playback path, Bluetooth, UAME, or planned Music Assistant/Sendspin.
The current dependencies/system-packages.json does not list either package.
Historical fork core/session.py published billy/music/cmd over MQTT, and
core/music_visualizer.py captured loop_capture with arecord. No direct
MPC/MPD call was found in the inspected historical modules. The external
MQTT consumer, device-local scripts and actual old ALSA config are not
available in the repository review; do not assume they have been retired.
Do not install MPC/MPD on a clean canary. Do not purge existing services,
remove snd_aloop or overwrite ~/.asoundrc or /etc/asound.conf before backup
and successful acceptance. Native ALSA/PortAudio and Bluetooth BlueZ/PipeWire/WirePlumber remain.
ALSA utilities may be useful diagnostically. FFmpeg is optional: prepare
songs on the server for now; see docs/FFMPEG_OFFLOAD.md. Do not require
FFmpeg on the Pi. USB webcam capture needs an optional local executable.
Do not purge an existing converter as part of a managed update.

## CP-01A — prepare a canary, no activation

Prefer a fresh/spare SD card with Raspberry Pi OS Trixie 64-bit, system
Python 3.13. Preserve the old bootable card or an offline backup, including
the private .env, profiles, personas, custom songs, and service configuration.
Do not commit or post that data. Do not perform an in-place major OS upgrade
through Billy. Use the intended service user, not root.

In a separate directory (not the live installation):

    git clone --no-tags --single-branch --branch integration/upstream-v2.9.0 https://github.com/paulplpl/billy-b-assistant.git billy-canary
    cd billy-canary
    git rev-parse HEAD
    python3 tools/canary_preflight.py --bluetooth

Pin the reviewed candidate SHA with git checkout --detach <reviewed-sha>
before any actual test. The preflight is read-only and does not inspect
private configuration or activate hardware. Resolve BLOCK results, record
WARN results. The checks are necessary, not sufficient (not an APT install
plan, pinmux validation, or sound-device check).

Use the existing system dependency manifest for required runtime/build/BT
packages on the clean OS. Review its onboarding-mode prerequisites
separately; do not run the legacy all-services installer on an existing
Pi, since it restarts services and configures networking. Once the native
prerequisites are present, run the native locked environment preparation
without activation:

    python3 -m billy_runtime.environments --release "$(git rev-parse HEAD)" --directory "$PWD/state/environments"

This creates a separate verified environment, prints its path, and does
not select it for service use. Keep its manifest locally. Do not replace
the active venv or point systemd at a candidate without a reviewed service
migration. Review bootstrap/update origin, configuration, service paths
and rollback before CP-01B. The fork's documented managed deployment
requires an appropriate Python 3.13 bootstrap. Fresh install and first
bootstrap procedures still need physical verification.

## CP-01A.1 — candidate native audio enumeration

After the environment builder reports success, use the exact printed
candidate environment path (not the global Python or an arbitrary latest
venv). Run its bin/python -m sounddevice as the service user. Confirm
which PortAudio indexes correspond to the physical USB mic and speaker;
ignore HDMI, default and virtual devices. Subsequent native format and
stream-open tests must use those explicit indexes, not ALSA plug aliases.
The initial test does not import Billy core or claim GPIO. Test with
competing audio services stopped, and preserve existing mixer settings.
The operator records only sanitized device and format results.

The final device-side deployment script will consolidate validated manual
steps, as specified in CI_CD.md. No activation is implied by preparation.

## CP-01B — controlled baseline hardware acceptance

Basic ALSA playback/capture passed in the owner-reported USB bench test;
see [ALSA acceptance](ALSA_ACCEPTANCE.md) for the repeatable operator test
and mixer calibration. Native audio and initial speech detection have now been demonstrated in
foreground testing. B04 native conversation lifecycle passed with AEC off;
B04.1 AEC acceptance also passed; Bluetooth acceptance remains pending. First test on a bench with safe motor supply isolation
or explicit motor disable (MOTORS_ENABLED=false); preserve actual device
configuration. Verify GPIO mapping and OS pin ownership before enabling
motors. Preferred even-header configuration is physical 4/6 power/ground,
8/10/12 = BCM14/15/18 motor signals, 14 ground, 16 = BCM23 button.
Verify actual wiring, driver supply/current, UART pinmux and LED conflict
before applying overrides. Do not assume existing installations match.
Test only one connected BT device. Start at low volume.

| Test | Required outcome |
|---|---|
| B01 clean installation | Correct Python, dependencies and native service readiness; no credentials in logs |
| B02 configuration | Explicit existing pins preserved; no duplicate or reserved GPIO resource |
| B03 audio without motors | Correct speaker/mic, no old loopback dependency or competing ALSA process |
| B04 AI and button | Native conversation start, interruption, end and idle behavior |
| B05 native local songs | Decomposed/vocal-only playback and native stop |
| B06 BT music, UAME disabled | Pair, play, single press pause/resume, double press exit to AI standby |
| B07 BT call | Ring, answer, intelligible duplex call, hang up; native wake-word recovery |
| B08 UAME, motors enabled only after electrical check | Bass tail accents, low-mid head accents, speech-band mouth; no stall, excess duty or residual motion |
| B09 mixed-only WAV | Opt-in full.wav stereo signed 16-bit 24 or 48 kHz, metadata.ini with [SONG] and positive bpm; play/stop and disable behavior |
| B10 source teardown | Repeated BT start/stop and switch to AI; no stale PCM/motor commands |
| B11 restart/recovery | Configuration retained; known-good SD card or approved rollback restores service |

### Owner-reported checkpoint (December 6, 2026)

Physical test source: 08a7265454a41ebd06c28ee7bcbc0aff4670c984. Latest
subsequent documentation baseline 9855183ce35c53d56daf4604a1b05c0baabdabf7
passed regression workflow 47686688278; the FFmpeg-free installation check
passed on ed5bad8be3c408bfb313e9130eac99eeb6b0cc00. Do not equate CI at a
later documentation-only commit with physical execution of that commit.
B01 foreground web/core startup passed (systemd and managed install pending).
B02 button worked; full motor wiring/pinmux verification remains pending.
B03 native USB input/output and wake-up sound passed; coexistence pending.
B04 PASS (7/7, owner-reported, AEC disabled, silence threshold 500):
button starts from standby; intelligible answer; at least three consecutive
turns; button interrupts speaking; subsequent press ends conversation;
silence timeout returns to standby; new conversation starts after timeout.
B04.1 PASS (7/7, owner-reported, AEC_ENABLED=true, silence threshold 500):
normal speech, no self-triggering or self-conversation, spoken and button
interruption, multi-turn conversation and timeout/recovery. Logs confirm
WebRTC AEC3 full-duplex barge-in, rejection of an invalid overlap turn,
independent post-AEC voice plus provider VAD agreement and playback stop,
then mic closure and standby after five-second timeout. One empty audio
buffer warning and a turn without assistant speech were observed; listening
and timeout recovered. Monitor recurrence; no defect established.
B05 CONDITIONALLY CLOSED (owner decision): bundle import, library visibility,
full mix, physical stop and AI after playback passed for Fishsticks. Owner
reported improvement in song recognition/playback after updating legacy
metadata and restarting. Vocals-only, volume and natural completion remain
unconfirmed. D-B05-001 fix e6eb23e71e3e1f7b263e5200051845c21ae9e1f9 passed
regression CI 47697437924; on-device retest of the patched commit is not
confirmed. D-B05-002 monitor; D-B05-003 accepted as-is. Proceed to B06
without declaring full local-song qualification.
See ALSA_ACCEPTANCE.md for calibration evidence.
Keep motors disabled and do not change global speech threshold defaults.

### B05 — defect register and retest gate

- D-B05-001 (confirmed code defect): playback loader initializes bpm=None
  and returns it when metadata is absent; dict.get('bpm', 120) does not
  replace None, causing division by None. Catalog uses 120 by default.
  Observed on a custom song copied from the older version, for which metadata
  was optional (owner confirmed). Preserve missing-file compatibility with
  the catalog default 120 BPM; reject invalid explicit BPM. Reconcile
  catalog/playback handling, including legacy metadata,
  finite positive BPM, invalid metadata and no motion/queue side effects
  before validation. Do not silently overwrite imported song data.
- D-B05-002 (observed failure, source-level contributing weaknesses):
  voice selection is unreliable beyond the known working song. Dynamic
  tool description includes enabled examples, even though playback accepts
  only custom songs. Free-text argument lacks constrained playable IDs;
  lookup tries folder then case-insensitive exact title, not keywords.
  Function handler stops AI before playback checks. Proposed fix: shared
  playable catalog and deterministic resolution of ID/title/aliases,
  ambiguity handling, reject missing/disabled/unplayable entries and
  validate before ending AI. Verify English and Cyrillic synthetic fixtures,
  missing files, duplicates, disabled entries, examples and legacy data.
  Owner clarified that the immediate problem is conversational intent routing:
  the model talks about the song instead of invoking playback. Current
  instructions have no mandatory trigger phrase. Diagnose with explicit
  play/sing commands and presence/absence of the play_song invocation
  log before changing the tool schema. Actual failing tool arguments and
  disk metadata still need collection.
- D-B05-003 (observed scenario-dependent AEC limitation): interruption
  during assistant discussion of a song was unreliable. Logs show several
  discarded overlap turns, eventual provider-confirmed playback stop,
  truncation, rejected continuation and stale VAD released after 8.1s.
  Root cause not established; owner elected to retain existing AEC behavior.
  No AEC algorithm or sensitivity changes in this increment. Preserve B04.1
  original pass and record extended barge-in regression with long ordinary and song-related replies.
  Compare false interruptions, detection/stop latency and accepted new
  user turn. Do not globally relax AEC or silence threshold without evidence.
  This is AI speech overlap, not wake-word detection during music.

Retain remaining B05 cases for regression with motors disabled, AEC enabled,
existing device calibration and UAME off. Conditional closure permits B06
but is not evidence of full local-song or Bluetooth qualification.

### OI-B05-004 — slow songs / server-side extractor (deferred)

Owner reports problems with very slow songs and suspects the separate
song extractor developed in spring 2026. Exact symptom (tempo estimate,
playback speed or animation timing), extractor version and prior workaround
are not yet established. Investigate in a separate workstream: compare source
and exported audio duration/sample rate; verify actual tempo against exported
metadata, including half/double-tempo ambiguity; verify aligned stems and
animation timing. Do not impose a tempo floor or change the device audio
pipeline based on this hypothesis. Keep prepared audio and extractor source
outside this deployment increment. No private songs or recordings in Git.

### B11.1 — unplanned configuration recovery test (PASS for observed case)

A duplicate active AEC_ENABLED assignment caused the bootstrap validator to
reject the configuration before either normal worker started. The supervisor
preserved the invalid original, served the recovery UI on port 8080 and
persisted mode=setup, needs_setup=true across reboot. /health returned
recovery=true, status=recovery; /__runtime_health returned HTTP 404. The
runtime-error file was absent, while state.json recorded the cause. Fixing
the configuration and passing the release validator did not clear the setup
interlock. The operator explicitly cleared the interlock and subsequently
completed B04.1, demonstrating restored normal operation. Exact approval
method not confirmed. Retain this evidence without copying private .env or
quarantine contents. Full software rollback, mixer persistence, known-good
snapshot promotion and managed-service recovery remain open under B11.

Run the manual ALSA script before application-level B03; do not count
its success as completing B03 until native PortAudio and coexistence pass.

Record PASS/FAIL/NOT RUN, exact commit, OS/Python, hardware variant,
and relevant sanitized diagnostics. Do not assert hardware PASS from CI.

## CP-01C — Sendspin (separate, not a release candidate)

The committed diagnostic tools/sendspin_probe.py is receive-only.
It must not be represented as a speaker. Production dependency lock,
network playback callbacks and BT/Sendspin event-to-ticket integration,
button controls and pairing/discovery remain open. Use a separate
disposable Python 3.13 test environment to evaluate the pinned prototype
dependency; do not install it into a running or locked production venv.
Verify installed MA protocol support, trusted server identity and operator
pairing, PCM reception/timestamps/overflow, disconnect and bounded cleanup.
No need for new HA integration, MPD or ALSA loopback. Do not enable live
Sendspin or publish a deployable release until the remaining ADR-016
implementation and full acceptance tests pass.

## Exit gate

CP-01A permits environment preparation only. CP-01B permits baseline bench
tests, not field rollout. Full secret-history review, C06 release identity
hardening, branch protections, bootstrap and rollback, and Sendspin
implementation/qualification remain gates before a production release.
