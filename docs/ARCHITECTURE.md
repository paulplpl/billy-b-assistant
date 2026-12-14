# Architecture baseline and integration scope

Status: agreed direction; implementation and device acceptance pending. Initial upstream target: v2.9.0 family, `47a30169a542b4c8795c81ce7d588a5af4239d85`. The historical fork starts at `26ca76f3c4b627ce3b4311c3de72481d86b66af9`. Retain the original histories and private recovery backups.

## Decisions

| ID | Decision |
|---|---|
| ADR-001 | Maintain a single common software baseline across devices. |
| ADR-002 | Prefer robust upstream functionality; keep custom changes minimal and isolated. |
| ADR-003 | Preserve optional individual motor and button GPIO overrides in `.env`; keep upstream default profiles. |
| ADR-004 | Validate active GPIO assignments before hardware initialization. |
| ADR-005 | Keep external MQTT music control only if native Home Assistant integration cannot provide equivalent behavior. |
| ADR-006 | Retain the external mixed-audio visualizer as an optional experimental capability; use upstream speech, song and Bluetooth motion paths. |
| ADR-007 | Maintain a common reusable persona library, with device-specific selection and private local customization. |
| ADR-008 | Keep configuration, credentials and persistent user data outside release code. |
| ADR-009 | Reuse upstream managed updater, supervisor, health checks and rollback. |
| ADR-010 | Make release discovery and download refer to the same authoritative fork. |
| ADR-011 | Pull-based delivery, release candidates on a canary and stable releases on field devices. |
| ADR-012 | Home Assistant is optional; only the canary is expected to use the owner's custom integration. No custom fleet dashboard is required. |
| ADR-013 | Monitor upstream continuously; integrate reviewed stable releases and selected critical fixes through PRs. |

## Functionality disposition

| Feature | Target implementation |
|---|---|
| Internet search | Upstream `application/core/web_search.py` and tool integration; enable through native configuration if desired. Retire local `web_lookup`. |
| News digest / camera vision | Retain upstream code, no custom changes or mandatory configuration. |
| Speech mouth animation / prepared song motion / Bluetooth playback | Upstream audio and movement engine; do not restore obsolete local motor code. |
| Individual GPIO overrides | Custom extension, preserving legacy/new wiring semantics and motor mates. |
| External music commands | Evaluate native `smart_home_command` with owner automations first; retain compatible structured MQTT interface only where needed. |
| External audio visualization | Preserve capability from historical custom source; integrate with upstream arbitration rather than competing motor threads. Disabled by default until validated. |
| Release discovery | Upstream UI currently queries Thokoop tags and notes while updater fetches `origin` tags; resolve mismatch. Proposed setting `UPDATE_REPOSITORY`, not an existing upstream variable. |
| Personas | Merge reusable definitions; do not publish personal device data. |
| Incidental Wi-Fi/dependency changes | Review individually against upstream; do not blindly copy old files. |

## Custom extension registry

| ID | Extension | Review interfaces |
|---|---|---|
| C01-C03 | GPIO overrides and validation | config, button, movements, hardware settings, configuration schema, LED/UART conflicts |
| C04 | External music integration, conditional | AI tools, Home Assistant, MQTT routing and permissions |
| C05 | Experimental visualizer | audio capture, PCM path, motor scheduler and lifecycle |
| C06 | Configurable release repository | Web UI release discovery, updater, Git origin, tag policy, recovery bootstrap |
| C07 | Reusable personas | persona storage, import/export, profile selection |

## Device configuration and test fixtures

Use the verified motor assignments as test cases. All numbers are BCM, not physical header numbers. Device names and complete settings belong in private operational records. Hardware B button and swapped head/mouth mapping were owner-confirmed and
physically tested in CP-01B; Hardware A remains provisional.

| Signal | Hardware A | Hardware B | Upstream new profile |
|---|---:|---:|---:|
| Head | 18 | 17 | 22 |
| Mouth | 14 | 22 | 17 |
| Tail | 15 | 27 | 27 |
| Button (Hardware A provisional) | 27 | 24 | 24 |

Hardware A requires review of UART on GPIO 14/15 and status LED on GPIO 18. Preserve actual wiring. Check active peripherals and bridge mates as well as duplicate drive pins. Do not apply overrides until verified on the device. Keep microphone, speaker, hostname, port, wake word, API settings and persona selection device-local. Existing `.env` values must be migrated, not replaced with generic defaults.

## Implementation gates

1. Integrate upstream while retaining ancestry; keep original fork recoverable.
2. Implement and test C01-C03 and C06, then evaluate remaining extensions.
3. Preserve reusable personas and reconcile configuration schema and dependencies.
4. Run mock regression tests and installation tests.
5. Back up and bootstrap the canary into the managed runtime. Verify physical I/O, voice, audio and update/rollback.
6. Validate the second hardware variant before stable field deployment.

Open items: other hardware button pin verification, OS and disk-space inventory, initial bootstrap from older installations, live provider compatibility, external HA music equivalence and optional visualizer performance. No hardware or application acceptance is claimed by this document.

## Owner disposition after INT-01

- C01-C03: approved per-device GPIO overrides and validation. Preferred compact wiring uses only physical header pins 4, 6, 8, 10, 12, 14, 16 on one even-numbered row. Physical pin 4 = 5 V, 6 = ground for motor driver, 8 = BCM14 mouth, 10 = BCM15 tail, 12 = BCM18 head, 14 = ground for normally open button, 16 = BCM23 button contact. Pin 5 is GPIO3, not ground; the earlier mention of 4/5 is interpreted as 4/6 based on the specified contiguous row. Reference: https://www.raspberrypi.com/documentation/computers/raspberry-pi.html . Existing Hardware A button BCM27 in the earlier table is a historical provisional value, not equivalent to physical pin 16; confirm the installed wiring before switching. Preferred new configuration: MOTOR_HEAD_PIN=18, MOTOR_MOUTH_PIN=14, MOTOR_TAIL_PIN=15, BUTTON_PIN=23 (BCM). Do not change upstream default or existing explicit settings. Check UART, audio/I2S and status LED ownership before using these pins. GPIO signals are 3.3 V; verify driver supply/current and shared ground; never connect 5 V to a GPIO.
- C04: explicitly defer the historical custom MQTT code and test native upstream capabilities first.
- C05: retain as a planned opt-in feature for songs that lack decomposed streams, including applicable external audio. Upstream normal decomposed-track playback remains unchanged. Default off; historical FFT code is recoverable from the fork parent; do not start it in the integrated baseline.
- C06: approved UPDATE_REPOSITORY configuration; authoritative fork for releases and update identity.
- C07: retain upstream presets now; additional personas will be committed separately.

## ADR-014 — Universal Audio Motion Engine (accepted)
Analyze decoded PCM in Billy's owned playback path, independent of source. Use native stem/speech/call policies when applicable; opt-in mixed music adds spectral animation. Retain scheduler/watchdog and source ownership. No ALSA loopback in the new architecture. Remove legacy OS loopback only after migration verification.

## ADR-015 — Optional Music Assistant / Sendspin (accepted)
Music Assistant manages music-service providers, queue and player control. Billy implements an optional Sendspin endpoint using the existing player library/protocol, not a custom HA integration. Existing HA integration remains unchanged. One application environment targeting Python 3.13; Python 3.11 support no longer required by owner. Verify deployment locks, installer and CI before enforcing the runtime floor. Network streaming is not yet accepted; pairing, timestamp scheduling, buffer limits, source arbitration and hardware tests are required.

Owner clarification: Python 3.11 backward compatibility is not required. Python 3.13 is the supported managed runtime (Raspberry Pi OS Trixie 64-bit baseline). The 3.11 historical lock/constraints remain for upstream ancestry and recovery reference, not supported deployment. No separate Sendspin interpreter. Bootstrap/migrate the original installation to 3.13 before relying on managed upgrades.

## ADR-016 — Audio source arbitration (accepted)
Preserve upstream AI, telephone, local-song, wake-word, AEC, button and recovery lifecycles. Extend existing external-audio ownership only as needed for standalone Sendspin. BT media and Sendspin have equal priority: latest valid new playback request wins, not connection, reconnection or PCM arrival. Preserve native telephone priority and BT gestures; Sendspin mirrors single-press pause/resume (350 ms double-tap window) and double-press exit to AI standby. Local songs retain native single-press stop. No automatic AI activation on external media exit or new generic recovery stack. One renderer, generation-safe handoff and native motor scheduler. Multiroom and OI-C05-001 deferred; no additional HA integration. See docs/ADR-016_AUDIO_ARBITRATION.md.

## Deployment refinement — optional FFmpeg (owner approved)
For now prepare/normalize audio on the server and upload native playback-ready
WAV files or song ZIP bundles. FFmpeg is not required on Billy devices; retain
upstream optional local conversion and USB webcam code. No mandatory server
RPC or camera dependency. Upstream issue #72 remains open: stereo averaging
can cancel out-of-phase content. See docs/FFMPEG_OFFLOAD.md. Do not automatically
purge existing device packages. Revisit optional local conversion if needed.

## Local acceptance refinement (December 6, 2026)
Hardware B overrides preserved and passed local motor tests. UAME accepted
for opt-in mixed local playback (B08/B09 PASS); native decomposed playback
and local AI/music transitions retained (B10.1 PASS). Keep current DSP and
motor-control timing. Native Bluetooth transport blocked; B07 and B10.2
external qualification deferred, no architectural replacement. See
CANARY_TEST_PLAN.md for scope. Separate proposed UI requirement: explicit
device play/stop distinct from browser preview, without mandatory MQTT/HA.

## Field Wi-Fi provisioning (owner requirement, B11.8)

Headless Wi-Fi provisioning and network recovery are mandatory for field
deployment. Reuse upstream Wi-Fi onboarding, physical setup gesture and
web UI with native NetworkManager on the supported Trixie baseline where
practical; qualify before selecting or changing defaults. A phone or
laptop must be able to provision a new network without SSH, Ethernet,
keyboard/display, Internet access or Home Assistant. Preserve device
identity, configuration and existing usable network profiles. Distinguish
Wi-Fi association, local IP reachability, Internet and provider availability;
an Internet-only outage must not unnecessarily displace a healthy LAN.
Provide a deliberate local recovery trigger even after a bad credential
or network change. Security, bounded transitions, persistence and recovery
are field-release gates. Detailed acceptance in CANARY_TEST_PLAN.md.
No new provisioning implementation or global default change approved yet.

## Supervised pilot deployment refinement (December 12, 2026)

Owner approved prioritizing reproducible device-side deployment automation
over additional network/power fault injection. The pilot assumes supervised
operation and a stable operator-controlled network/power supply. B11.3 and
B11.4 passed on Hardware B for managed boot/stop/start and idle crash
recovery. Hardware A follows a successful clean application installation
and managed update/rollback on Hardware B. Native persistent NM profiles
are preferred after observed Netplan configuration loss; retain private
backups and require explicit approval before any network migration.
Automatic Wi-Fi startup check stays disabled in pilot pending LAN/WAN
separation. Owner accepts open hotspot strategy and temporary risk of the
known Wi-Fi credential logging defect for supervised pilot only; fix and
upstream PR remain high priority. Do not interpret this as a security pass.
Preserve full B11.8 resilience/security requirements for unattended release.
Do not enable unqualified optional Bluetooth/Sendspin paths in pilot.
See CANARY_TEST_PLAN.md and CI_CD.md for DEP sequence and scoped gates.

