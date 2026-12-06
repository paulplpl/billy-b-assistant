# INT-01 — Initial upstream integration review

Status: source/history review completed; merge execution, conflict resolution, tests and owner acceptance pending. This review implements the planning step in ARCHITECTURE.md and CI_CD.md, not the upstream merge itself.

## Pinned evidence

- Fork main: `26ca76f3c4b627ce3b4311c3de72481d86b66af9`; integration documentation baseline: `1554ab0be2d6ca653608d1ada01772148a4aea1c`.
- Upstream: [v2.9.0](https://github.com/Thokoop/billy-b-assistant/tree/47a30169a542b4c8795c81ce7d588a5af4239d85), tag verified to resolve directly to `47a30169a542b4c8795c81ce7d588a5af4239d85`.
- Common ancestor: `db140808114e92fdb8481d481130a008f0f6da0c`.
- [Forward comparison](https://github.com/paulplpl/billy-b-assistant/compare/26ca76f3c4b627ce3b4311c3de72481d86b66af9...Thokoop:47a30169a542b4c8795c81ce7d588a5af4239d85): 120 upstream-only and 2 historical fork-only commits.
- [Fork-specific changes](https://github.com/paulplpl/billy-b-assistant/compare/db140808114e92fdb8481d481130a008f0f6da0c...26ca76f3c4b627ce3b4311c3de72481d86b66af9): eight changed files; both fork commits are included. Commit b0e4165af16a94b0cee2e5c5ee090bc4179e397e added flapping and music commands; 26ca76f added web search and adjusted the visualizer.
- Complete recursive Git trees (not truncated): 179 fork and 423 upstream entries (including directories). GitHub forward compare file listing is capped; use trees and the reverse comparison rather than interpreting the capped listing as a complete patch.
- dev and docs-fix are 9 and 48 commits behind historical main respectively, with no commits ahead; do not merge them separately.
- Scope: inspect all eight fork-specific patches and selected upstream implementation files. No local three-way merge or executable tests performed. No historical secret audit performed; no real device configuration accessed.

## Historical fork-specific disposition (complete)

| Old path | Change | Disposition | Destination / follow-up |
|---|---|---|---|
| core/base_tools.py | +28 lines; web_lookup and music_command schemas | Selective | Native application/core/base_tools.py and session/tool_manager.py; C04 only if native HA fails |
| core/config.py | 2 changed lines; OPENAI_ONLINE_MODEL | Retire local change | Native WEB_SEARCH_ENABLED, WEB_SEARCH_MODEL, context and timeout; C01-C03 new additions separately |
| core/movements.py | 4 changed lines; new-profile HEAD=17/MOUTH=22 swap | Reimplement | Keep upstream defaults and legacy mates; resolve per-device overrides via C01-C03 |
| core/music_visualizer.py | New 460-line FFT/ALSA loopback visualizer | Conditional port | C05 preserve DSP concept/history, separate motion requests from capture; opt-in only |
| core/providers/openai_provider.py | 24 changed lines; HTTP OpenAI Responses web_lookup | Retire local change | Native application/core/web_search.py, no duplicate HTTP client or obsolete tool |
| core/session.py | 41 changed lines; search handler and MQTT music command | Selective | Native session/function_handler.py and tool_manager.py; conditional C04 only |
| core/viz.py | New 40-line global visualizer wrapper | Conditional redesign | C05 managed worker lifecycle; no import-time capture or automatic start |
| main.py | 5 changed lines; visualizer startup and cleanup | Selective | Retain upstream main.py/bootstrap; C05 lifecycle belongs in application/core/application.py, not supervisor |

"Retire" means obsolete active implementation, not removal of Git history. Retain custom experimental behavior as historical source until C05 port is tested. Do not carry obsolete root core/ or root webconfig application modules into the active runtime. Retain upstream root entrypoint shims.

## Target interfaces and requirements

All references below are relative to the pinned upstream tree linked above. Source observations are distinct from proposed implementation.

| Work item | Upstream source evidence | Proposed disposition / acceptance |
|---|---|---|
| C01 | application/core/movements.py:77-108 opens chip then assigns profile pins; new HEAD=22/MOUTH=17/TAIL=27. Legacy HEAD=13/MOUTH=12/TAIL=6, GND_1=5; third motor changes tail to 19, mates 6 and 26. | Central pure pin resolver; retain legacy two/three motor behavior and new defaults. Individual explicit overrides; no global swap. Proposed names MOTOR_HEAD_PIN, MOTOR_MOUTH_PIN, MOTOR_TAIL_PIN; names and mate overrides are design proposals, not existing variables. |
| C02 | application/core/config.py:338-353 derives BUTTON_PIN from BILLY_PINS (legacy 27, new 24); application/core/button.py:134 constructs Button at import. | Proposed BUTTON_PIN env override; validate before importing any hardware-claiming module. |
| C03 | billy_runtime/configuration_schema.py:85 validates application settings without loading core; billy_runtime/configuration.py:83-88 loads schema lazily; status LED defaults to pin 18 and is enabled conditionally; movements opens chip at import. | Extend pure schema/resolver; validate numeric BCM values, active resources, duplicates, mates, UART and LED, device/motor-disabled profiles. Fail before any GPIO claim/open; no silent fallback for invalid explicit override. Do not break recovery/bootstrap if application schema fails. UI paths application/webconfig/app/routes/system.py, static/js/pin-profile.js, settings-form.js, templates/components/settings-form.html require inspection. |
| C04 | application/core/session/function_handler.py:434-485 calls HA Conversation API and handles response; application/core/ha.py native availability; application/core/mqtt.py:202 mqtt_publish defaults retain=True, 228 register_topic; config.py:364-383 MQTT_DEVICE_ID. | Try native smart_home_command with actual HA automations and all historical actions play, stop, pause, resume, next, prev, vol_up, vol_down, volume_set. Old code used billy/music/cmd and default retained publish; potential replay and multi-device collisions. If needed, isolated opt-in structured command with validated action/ranges, non-retained commands, device-scoped topic, explicit success/failure, no HA dependency for core. No claim of HA equivalence yet. |
| C05 | application/core/audio.py persistent playback worker and song epoch; movements.py scheduler at 387, move_mouth/head/tail at 542/556/589, stop_all_motors at 813, watchdog at 867; application/core/application.py handles shutdown; Bluetooth subsystem exists. | Use existing arbitration/ownership, no parallel GPIO writes; capture/DSP only as optional component, stop on takeover and shutdown, release arecord resources, bound motor duty and latency. Historical 48kHz stereo/FFT2048 and loop_capture are starting points, not validated settings. Defer until core stable. |
| C06 | application/webconfig/app/state.py:205 hardcodes upstream tags, 229 hardcodes upstream release notes. routes/system.py:1400-1406 serves notes; static/js/version-release.js fetches local endpoint. billy_runtime/updates.py:419-459 fetches origin tags, resolves tag to commit, archives candidate. release_policy.py:9,35-46 implements stable/rc/beta eligibility. | One authoritative fork repository for discovery, notes, download and resolved SHA; proposed UPDATE_REPOSITORY setting with validated owner/repo or equivalent, explicit origin identity verification, ensure stale local/foreign tags cannot select unintended commit. Preserve channel policy, native updates and recovery. Audit other repository URLs including install, docs and release tooling. |
| C07 | persona_presets/ contains old named presets and two additional upstream presets (billy-berserk, billy-blitzkopf); historical fork-only diff contains no persona changes. billy_runtime/updates.py:39-49 shares personas and profiles across releases. | Keep upstream reusable presets; inventory private additional personas separately; sanitize reusable contributions, preserve device-local selection and data; no copying private files to public Git. |

### Native features retained without custom implementation

- Internet search: application/core/web_search.py uses native Responses search; session/tool_manager.py gates availability, function_handler.py handles web_search. Model/provider compatibility requires live acceptance; no forced enabling.
- News, vision, speech, song, Bluetooth, HA satellite: retain upstream implementation and configuration; functional equivalence on actual devices still unverified.
- Deployment: root main.py and webconfig/server.py shims, billy_runtime/entrypoints.py and supervisor/recovery/updates/configuration modules, dependencies/deployment.json (supervisor_protocol 1, shared_data_schema 1), lock files, systemd and installer. entrypoints.py:24-39 loads only selected application; refuses missing startup files rather than loading leftover root code. Do not resurrect old bootstrap.
- Wi-Fi, dependency and build files: no fork-only committed changes relative to ancestor in these areas; retain upstream changes. Any uncommitted field-device changes require private inventory before migration.
- Preserve upstream workflows: .github/workflows/regression.yml (Python pytest and Node 22 JS checks), install-check.yml, build-aec-arm64-wheels.yml. Review permissions, triggers and publish behavior before merging. Do not turn on release/deploy automation during initial integration.

## GPIO acceptance fixtures (ADR-003/004)

BCM numbering; actual buttons still provisional.

| Resource | A | B | Upstream new |
|---|---:|---:|---:|
| Head | 18 | 17 | 22 |
| Mouth | 14 | 22 | 17 |
| Tail | 15 | 27 | 27 |
| Button | 27 | 24 | 24 |

A conflicts with active status LED at 18 and UART usage at 14/15 if enabled. Require verified device configuration/OS pin ownership, not automatic disabling of peripherals or guessed rewiring. Also exercise legacy two/three motor layouts, active mate conflicts, motors-disabled/extension devices, absent/malformed/out-of-range values, partial overrides and mock no-hardware start. Explicit overrides must persist across save/update/rollback. Never energize real pins in CI.

## Merge execution plan (not executed)

1. Verify integration branch head and main; privately audit source/history for secrets before further publication. Preserve recoverable refs and device backups.
2. In an isolated checkout of the fork, add fetch-only upstream and fetch exact commit without tags. Verify SHA and merge base. Use a genuine three-way merge with upstream ancestry; inspect rename/delete/modify conflicts and automatic resolutions, especially eight listed files. Do not run fetched code with write credentials.
3. Resolve conflicts using upstream structure, keeping governance documents and this review; retire old active modules where replaced. If a custom feature is deferred, explicitly record the temporary loss and preserve historical source. Do not claim parity or release readiness at this stage. Audit final tree and merge parents.
4. On integration branch, make separate scoped C01-C03 and C06 commits with tests; C07 review before release candidate; C04 decision and C05 experimental work separately. P0 priority/order proposed in prior planning.
5. Run upstream regression, JS, install compatibility and custom tests; verify no accidental action publication, credentials or device access. Open draft PR only after merge succeeds; record unresolved requirements and evidence. Protect main and require owner approval, do not squash upstream ancestry.
6. Bootstrap and validate canary, second hardware variant and rollback before approved stable release. No release tags or device updates from review/merge alone.

## Review gate and open items

- [x] Verify target tag, ancestry and both fork-only commits.
- [x] Map every historical fork-specific file to disposition and target subsystem.
- [x] Identify native replacements and migration hazards.
- [ ] Audit historical secrets and privately inventory device-local modifications.
- [ ] Execute real merge and record actual conflicts/automatic resolutions and final tree.
- [ ] Implement and verify C01-C03/C06; assess C07; decide C04; preserve C05 as experimental.
- [ ] Verify upstream workflow permissions and main branch protection (previous inspection showed unprotected main).
- [ ] Run CI and physical acceptance; establish managed bootstrap compatibility and rollback.
- [ ] Owner approves integration/release readiness.

No application changes, workflow activation, tests, merge, releases, or device deployments are implied by this review. Proposed env names, exact module factoring, conditional MQTT command protocol and visualizer implementation remain to be finalized. No claim of line-by-line review of every upstream file.
