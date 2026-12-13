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
B04.1 AEC acceptance also passed; Bluetooth is blocked at the native transport layer. First test on a bench with safe motor supply isolation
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
| B10 source teardown | B10.1 local music/AI/standby transitions and cleanup; B10.2 external audio handoff and cleanup |
| B11 restart/recovery | Configuration retained; known-good SD card or approved rollback restores service |

### Owner-reported checkpoint (December 6, 2026)

Physical test source: 08a7265454a41ebd06c28ee7bcbc0aff4670c984. Latest
subsequent documentation baseline 9855183ce35c53d56daf4604a1b05c0baabdabf7
passed regression workflow 47686688278; the FFmpeg-free installation check
passed on ed5bad8be3c408bfb313e9130eac99eeb6b0cc00. Do not equate CI at a
later documentation-only commit with physical execution of that commit.
B01 foreground web/core startup passed (systemd and managed install pending).
B02 PASS for tested Hardware B: owner-confirmed BCM mapping, idle pinmux,
working button and individual motor tests (see B08). Other hardware pending.
B03 PASS for local native USB input/output, wake-up sound and tested local
source transitions; Bluetooth coexistence remains unqualified.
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
Motor enable was subsequently tested on Hardware B under B08; do not change
global speech threshold defaults or enable motors on unverified hardware.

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

### B06 — Bluetooth music (BLOCKED, owner disposition December 6, 2026)

Owner-reported provisioning, discovery/pairing and connection passed. The
native Bluetooth media path failed before audible playback. Trixie ARM64:
BlueZ 5.82-1.1+rpt1, PipeWire/pipewire-bin/libspa-0.2-bluetooth
1.4.2-1+rpt5, WirePlumber 0.5.8-2. Local Audio Sink and Handsfree, remote
Audio Source and Handsfree Audio Gateway were advertised. The phone was
paired, bonded and trusted after initial authorization issues. The physical
USB PCM devices were not claimed by PipeWire in the sampled idle check.

- D-B06-001 (open, native transport): source node repeatedly created and
  destroyed even with Billy stopped. Journal showed creation, suspended
  state, default-source assignment and destruction several times per second.
  BlueZ MediaTransport state oscillated pending/idle; no sustained active
  state observed. Direct pw-cat to ALSA test produced no audible audio.
  Android and iPhone both reproduced the symptom. Root cause unknown.
- D-B06-002 (open, application robustness): repeated Bluetooth takeover and
  release with target-not-found during unstable node attachment. Review EOF
  handling, bounded attachment retries and failed-route suppression once
  transport is available; no application fix claimed.
- Unsuccessful experiments: WirePlumber restart/reconnection, SBC only,
  SBC plus A2DP-only, RTKit installation (warnings gone, still silent),
  narrowly scoped D-Bus method-return/error policy exception (rejections
  gone, still silent). These do not establish a cause. Temporary policy and
  WirePlumber overrides are to be removed; restoration not independently
  audited. RTKit is present on the test device, not a new mandatory package.
- Candidate BlueZ rpt2 changelog fixes extended LE advertising bytes, not an
  explicit A2DP fix. APT simulation would update BlueZ and existing
  libbluetooth3 together; no upgrade/downgrade confirmed. Retain the required
  transitive library. Future diagnostic: bounded simultaneous HCI and BlueZ
  D-Bus traces, with private identifiers and raw logs kept off Git.

Owner elected to defer further troubleshooting, preserve native Bluetooth
architecture, and disable automatic Bluetooth switching for local tests.
B06 music playback/gestures and B07 calls/wake-word recovery remain
unqualified; B10.2 external transitions deferred. This is not a waiver of
Bluetooth release qualification.

### B08 — UAME and motor control (PASS for local scope)

Owner accepted unconditional local-scope B08 closure after B09. Actual
Hardware B wiring, not the preferred even-header layout: head BCM17
(physical 11), mouth BCM22 (15), tail BCM27 (13), button BCM24 (18).
Preserve per-device overrides and upstream default profiles. Idle pinctrl
reported motor lines unassigned with pull-downs, button input low.
Owner-reported electrical readiness and individual actuator operation
passed. No measured current or temperature values supplied.

| Case | Owner-reported result |
|---|---|
| B08.1 GPIO/electrical readiness | PASS on tested hardware |
| B08.2 individual motors | PASS; intentionally short movement |
| B08.3–5 synthetic PCM mouth/tail/head | Actuators responded; individual selectivity not independently recorded |
| B08.6 actual mixed music | PASS; owner reported very good animation |
| B08.7 idle/silence | PASS |
| B08.8 stop/cleanup | PASS |
| B08.9 supervised mechanical/thermal behavior | PASS (qualitative) |

Retain existing UAME bands, thresholds, refractory intervals and pulse
durations; no new DSP or motor tuning. Synthetic diagnostic used 75, 200
and 1000 Hz PCM through MotionSession and native movement functions.
Individual pulses: mouth 60%/100 ms, tail 80%/120 ms, head 80%/350 ms.
Mixed-only local test has full.wav and positive BPM, no vocal/drum stems or
explicit choreography. Bluetooth-driven animation and other hardware
variants remain unqualified. Do not turn UAME on globally by default.

### B09 — mixed-only local playback (PASS 4/4)

- B09.1 opt-in full-only playback and animation passed.
- B09.2 natural completion, replay, interruption and no residual motion passed.
- B09.3 disabled UAME rejects missing-vocals song; application remains
  operational. Log shows AI stopped before song validation and a handled
  WebSocket close timeout. Track validation order under D-B05-002 and monitor
  timeout recurrence; no new root cause or fix established.
- B09.4 existing decomposed-song playback with UAME enabled passed.

D-B05-002 recognition difficulty recurred before successful mixed playback.
Do not count AI recognition reliability as qualified by this test. Proposed
new UI requirement (not implemented): distinct Preview (browser), Play on
device and Stop device controls for deterministic calibration/acceptance.
Native MQTT command exists but MQTT and HA integration were not tested;
do not make them prerequisites for local playback. No private songs in Git.

### B10.1 — local source transitions (PASS 7/7)

| Case | Owner-reported result |
|---|---|
| B10.1.1 music interruption and cleanup | PASS |
| B10.1.2 natural completion then AI | PASS |
| B10.1.3 AI to mixed-only song | PASS |
| B10.1.4 AI to decomposed song | PASS |
| B10.1.5 AI interruption then music | PASS |
| B10.1.6 five repeated source transitions | PASS |
| B10.1.7 foreground application shutdown and restart | PASS |

No residual motion, stale audio or resource conflict reported within tested
local scope. B10.2 external-source transitions deferred (B06 blocked,
Sendspin not qualified). Physical source identity remains the last recorded
08a7265454a41ebd06c28ee7bcbc0aff4670c984; no later checkout reported.
No claim of executing the later BPM-fix commit or this documentation
revision on hardware. Proceed to B11 managed deployment/recovery, not field
release. Managed startup, process failure, known-good snapshot and
configuration retention, software rollback and post-reboot regression
remain open.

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

## B12/B13 — native MQTT and Home Assistant (in progress)

Owner-reported on the prior canary application: MQTT connection after both
credentials were populated; HA discovery, entity state and remote song control
(B13.1.1–3) passed; B12.4 remote Listen/stop and B12.6 song passed. Last-song
publication passed; full mood/state, namespace, reconnect/offline and direct
HA API tests pending. B12.5a one-shot idle SAY passed; B12.5b during AI failed:
announcement entered the conversation, repeated mic-timeout resets and mouth
flapping persisted. D-B12-002 ownership defect confirmed; D-B12-003/004
prolonged mic activity and motion reproduced, exact causal chain unproven.
Owner approved native session teardown, single announcement, no mic/auto-resume.
D-B12-001: prior code required nonempty username AND password even for anonymous
broker. Owner approved optional authentication: host enables MQTT, credentials
optional, password without username invalid. No actual broker credentials or
private address recorded. Candidate fixes require CI and physical retest;
B12.5b remains failed on old source until then. Retest idle/active/cancelled
announcement, normal AI after, authenticated/anonymous broker and reconnect.
Existing retained native-command replay protection remains a separate open risk.
B11 managed deployment remains pending.

### B12 candidate retest and provisional mitigation (December 6, 2026)

Canary update to candidate 4a51cd229daaaa257d7a5825dc59d33bc90721bf
was instructed and subsequent owner-reported tests were performed after
redeployment; the running SHA was not independently captured in the supplied
device logs. CI run 47723786885 passed the regression gate, UI and both
Python 3.13 architectures (1730 passed, 20 warnings each). Earlier run
47719950393 failed 17 existing test cases due to fixture incompatibilities;
the corrective test-only commit restored coverage without skips.

| Case | Owner-reported result / scope |
|---|---|
| B12.1a | PASS anonymous MQTT connection and interaction after update |
| B12.1b | Authenticated connection on updated candidate pending |
| B12.5a | PASS standby announcement |
| B12.5b | FAIL approved interruption behavior; active AI not interrupted; prolonged session and tail motion observed |
| B12.5c | PASS physical button interruption |
| B12.5d | Initial FAIL: conversation starts but does not terminate; diagnostic retests below pass with mitigation |
| B12.5e | Repeated-announcement acceptance pending |
| B12.5f | PASS: announcement ignored during music; owner accepts preserving active song |
| DIAG-B12-001 | PASS normal physical-button conversation terminates after five seconds of inactivity; final RMS 161.7 |
| DIAG-B12-002 | PASS HA Listen starts conversation; automatic timeout and mic closure observed; final RMS 11.3 |
| DIAG-B12-003 | Conditional PASS: SAY ignored during active conversation, eventual automatic termination and mic closure; final RMS 89.0. Owner provisionally accepts ignored announcement, not a verified interruption implementation |

**D-B12-004 / OI-B12-004: OPEN, mitigation provisionally accepted by owner.**
Disable microphone-timeout tail animation on the affected canary
(MIC_TIMEOUT_TAIL_FLAP=false). Retain existing microphone sensitivity and
AEC calibration. Do not change global defaults, GPIO, song animation,
AEC DSP or UAME. Repeated tail motion during timeout countdown and repeated
above-threshold microphone activity suggest mechanical-acoustic feedback;
the exact causal chain and generality across hardware remain unproven.
Revisit motor-noise isolation, the existing short motor-noise guard and
timeout/voice-detection behavior with controlled, bounded tests. Restore
timeout tail animation only if it can be verified not to prolong a session
or trigger false user turns. Do not run prolonged uncontrolled motor tests.

D-B12-003: mitigated for tested automatic termination paths, not root-cause
closed. Repeated barge-in confirmations also appeared during the third
diagnostic; whether actual user speech was present is not established.
D-B12-002 remains open: expected interruption was not demonstrated, and
no final architecture change to busy-SAY rejection is authorized here.
Do not infer explicit SAY rejection logic from the observed behavior alone.
D-B12-001 anonymous broker correction accepted; authenticated retest remains
outstanding. Continue B12/B13 remaining tests before B11 managed deployment.
Keep MQTT and HA optional; retain device-local configuration and private logs
outside Git. This record changes no application behavior or release status.

### B12 remaining native MQTT checks (owner-reported)

| Case | Result |
|---|---|
| B12.2 | PASS: changing MQTT_DEVICE_ID produces a new namespace on the same canary; simultaneous independent devices not tested |
| B12.3 | PASS: state and mood telemetry |
| B12.5e | PASS: repeated ordinary plain-text announcements; JSON payload repetition not separately tested |
| B12.7 | PASS: broker restart and MQTT recovery |
| B12.8 | PASS: independent local operation during broker interruption |

The new namespace showed the previous last-song value and mood. Source review
confirms that song_manager persists last-song state in state/last_song.json
independently of MQTT_DEVICE_ID; mqtt.on_connect republishes this value
with retain=True under the current namespace. Changing the identifier on
one installation is not a reset of device-local history. No cross-device
state leakage is demonstrated by this test. Previous namespace/discovery
entries may persist on the broker after renaming; clean up only confirmed
obsolete retained entries, not an active device's topics. Do not reset
device history or alter the persistence model for this observation.
Separate simultaneous-device isolation and stale discovery cleanup are
not qualified by this rename test.

B12 native MQTT is provisionally accepted for the exercised canary scope:
plain-text SAY from standby, button cancellation, song priority, namespace,
telemetry, remote Listen/song, anonymous connection and broker recovery.
Authenticated MQTT retest on the updated candidate remains pending.
D-B12-002 remains open (active-conversation interruption not demonstrated);
D-B12-003 mitigated and OI-B12-004 open with owner-accepted canary
configuration workaround. Retained native-command replay protection remains
a separate open risk. No new runtime changes, production release or
managed deployment approval. B13.2 direct HA API integration remains
to be tested separately from MQTT discovery/control; B11 remains pending.

## B11.8 — Wi-Fi provisioning and network recovery (original test plan; see DEP-01 checkpoint)

Owner identified Wi-Fi provisioning as a major field deployment blocker.
B13.2 direct HA API qualification is deferred by owner; proceed with B11.
Reuse and qualify existing upstream functionality before adding a second
provisioning stack. Existing paths include setup/wifi_check.sh,
setup/wifi_setup.py, application/core/wifi_setup.py, webconfig system routes,
and billy-wifi-check/setup service templates. Current code supports legacy
and unified modes (legacy fallback in config), a ten-second physical button
hold, an AP and browser-based setup. The unified path uses NetworkManager
shared IPv4 (10.42.0.1); legacy uses hostapd/dnsmasq (192.168.4.1).
At the time this plan was written neither mode had been physically qualified; see DEP-01 for later unified-mode results.

Proposed acceptance matrix; refine supported network types and security
design before implementation. Perform physical tests with an operator and
a recovery path, not over the sole remote SSH connection.

| Case | Required evidence |
|---|---|
| B11.8.1 | First boot without saved Wi-Fi: local setup AP and browser accessible from phone, no Internet/SSH/display required |
| B11.8.2 | Select/enter target SSID, security and country; join supported personal Wi-Fi, get IP, access web UI and verify startup |
| B11.8.3 | Invalid credentials, unavailable SSID or DHCP failure: bounded attempt, truthful failure status, recover AP or prior working profile |
| B11.8.4 | Move to another network using deliberate local setup gesture; preserve previous usable profiles and device settings |
| B11.8.5 | Reboot/power loss during provisioning and after success: recover automatically, persist credentials securely, avoid reboot loops |
| B11.8.6 | Router interruption and recovery; healthy local Wi-Fi without WAN remains connected and locally manageable |
| B11.8.7 | Secure onboarding access, unique device identity, temporary AP lifetime, no credential disclosure or unauthorized reconfiguration |
| B11.8.8 | Managed install/update/rollback preserves network profiles, setup service availability and correct install-root paths |
| B11.8.9 | Restore local AI/audio/GPIO/MQTT operation after network change, without stale audio or motor activation |

Source-review concerns to resolve before field acceptance:
- Startup check currently uses an external ICMP probe as an Internet signal;
  unified mode can enter AP mode even when a usable WLAN exists. Separate
  association and LAN health from WAN/provider reachability.
- Unified AP profile explicitly removes wireless security; legacy template
  has a shared default passphrase. Review local authorization and credential
  handling (including command arguments/errors), protect the setup window
  and avoid exposing general administration unnecessarily.
- Existing save/reboot path documents a client-to-AP-to-client driver
  limitation; validate actual Trixie hardware, status reporting, bounded
  recovery and previous profile retention, including failed same-SSID changes.
- Verify hard-coded wlan0/service templates against actual installation,
  runtime permissions, supervisor and recovery UI. Confirm manual gesture
  safely arbitrates active sessions and remains available when AI is offline.
- Define supported personal WPA2/WPA3, hidden/open network and enterprise
  scope explicitly; do not claim enterprise or captive-portal client support
  without separate design and qualification.

B11.8 is a field-release gate, not evidence of existing acceptance. No runtime
or device changes made by this planning update. B11.1–7 remain as recorded.

## DEP-01 — supervised pilot V&V checkpoint (December 12, 2026)

This checkpoint supersedes earlier status statements where they conflict.
Physical runtime candidate: 4a51cd229daaaa257d7a5825dc59d33bc90721bf,
on Hardware B, Trixie ARM64, Python 3.13 locked environment. Evidence is
owner-reported physical acceptance and sanitized command/journal observations,
not a new CI run or approval of an unattended release.

| Case | Disposition |
|---|---|
| B11.1 | PASS for observed duplicate-key configuration recovery |
| B11.2 | PASS for tested device configuration across normal reboot |
| B11.3 | PASS: automatic boot of core and webconfig, correct service user/root and candidate environment references, no restart loop, health OK, owner 10/10 functional checks, controlled stop/start |
| B11.4 | PASS 8/8: SIGKILL recovery of each service while idle, no uncontrolled motion observed, health/config/AI/MQTT/HA restored; active-motion crash not qualified |
| B11.5 | Known-good configuration restoration to be verified with deployment script |
| B11.6 | Managed software update and rollback to be verified with deployment script |
| B11.7 | PASS for post-reboot button, audio, motor, AI, local song and MQTT/HA checks |
| B11.8.0 | PASS preflight for tested unified mode; NM AP capability, dependencies and regulatory setup |
| B11.8.1 | PASS forced AP and manual phone browser access; true no-profile first boot and automatic captive portal detection not qualified |
| B11.8.2 | PASS guest association and local UI; router client isolation initially prevented peer access; external rollback restored original network |
| B11.8.3 | PASS wrong password (owner report), unavailable SSID (31 s including recovery), valid retry (23 s); DHCP failure and invalid credentials on staged reboot path not separately qualified |
| B11.8.4 | PASS functional 8/8: physical 10 s hold, AP/UI, save, reboot, guest association/UI, external rollback and no uncontrolled motor activity; unintended AI session noted below |
| B11.8.5a | PASS normal provisioning reboot |
| B11.8.5b | Initial partial PASS: guest profile survived, original Netplan profiles lost; R1 normal reboot rollback PASS, R2 abrupt power loss after successful provisioning PASS 6/6 with two native persistent NM profiles |
| B11.8.5c | Interrupted provisioning deferred |
| B11.8.5d/e | Native profiles preserved and no reboot loop in tested retests only |
| B11.8.6 | Router/WAN outage deferred |
| B11.8.7 | Security findings open, owner accepts limited supervised pilot risk; no security qualification |
| B11.8.8 | Managed install/update/rollback qualification moved to DEP |
| B11.8.9 | Partial: AI after guest join, clean shutdown, post-reboot functional checks passed; comprehensive network-transition regression pending |

Persistent journald verified across reboots (nominal SystemMaxUse=50M,
SystemMaxFileSize=8M, SyncIntervalSec=30s). The Pi vendor default was volatile.
Do not publish raw logs or network identifiers/credentials. The external
canary recovery service/timer is not a product feature: 15 minutes from
activation, resets on reboot, preserves profiles but changes autoconnect,
disables itself before reboot. It cannot reconstruct missing profiles.
After R2 it was disabled, original network active and guest retained with
autoconnect disabled. Core and webconfig now enabled; automatic Wi-Fi
startup check remains disabled.

### Wi-Fi and deployment defects / open items

| ID | Finding and disposition |
|---|---|
| D-WIFI-001 | Plaintext PSK in sudo journal/process arguments on direct join and staged reboot paths. High priority separate fix and upstream PR; owner accepts temporary supervised-pilot risk, not a security pass. Avoid real credentials through affected flow; rotate exposed test credentials, keep logs private, test failures and legacy paths too. |
| D-WIFI-002 | Physical long hold starts normal AI/microphone before provisioning. Observed session timed out before AP activation; mutually exclusive gesture handling and safe teardown remain open. |
| D-WIFI-003 | Staged reboot path logs saved/joined before actual association. Separate durable save from verified network join. |
| D-WIFI-004 | Original Wi-Fi and Ethernet Netplan YAML files became zero bytes during reboot/power-loss sequence; NM 1.52.1-1+rpt4, netplan 1.1.2-7+rpt1. Consistent with reported upstream Raspberry Pi OS Netplan persistence issue, exact writer not proven locally. Native root-owned mode-0600 NM profiles restored; normal and abrupt-power retests passed. Automated migration/repair not implemented. |
| D-VV-001 | Recovery timer fired but missing original profile UUID caused exit 10. UUID corrected after native profile restoration; R1/R2 passed; independent backup restoration remains open. |
| OI-WIFI-001/002 | Automatic captive portal detection and phone manual URL/no-Internet guidance remain open. |
| OI-WIFI-003 | Open AP/HTTP and authorization/lifetime risks; owner accepts current open-hotspot strategy for controlled supervised provisioning, not general security acceptance. |
| OI-WIFI-004 | Internet probe may trigger AP despite healthy LAN; automatic check disabled on canary, fix/qualification deferred. |

Owner decision: prioritize supervised pilot on stable operator-controlled
power/network, not unattended deployment. Defer B11.8.5c, B11.8.6 and
remaining resilience/security qualification; D-WIFI-001 remains a high
priority fix, not an owner-designated pilot release blocker. Do not expose
main network credentials via known affected native provisioning. Keep
full field-release gates for unattended operation. Bluetooth music/call,
external handoff and Sendspin unqualified; exclude from pilot unless
separately accepted. Direct HA API deferred; native MQTT/HA conditional
scope remains as recorded. No full security sign-off or production release.

### DEP execution sequence (owner approved)

DEP-01 record this checkpoint; DEP-02 audit existing install/update
interfaces; DEP-03 architecture; DEP-04 implementation and mocked CI;
DEP-05 back up working canary and prepare clean installation; DEP-06 clean
install; DEP-07 idempotence, configuration restore, managed update/rollback;
DEP-08 Hardware A; DEP-09 supervised release decision. Keep the current
working installation until a reviewed script and independently recoverable
backup exist. No device changes, tag, merge or release from this checkpoint.

