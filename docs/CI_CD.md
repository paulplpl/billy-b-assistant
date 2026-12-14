# Continuous upstream integration and release delivery

Status: architecture accepted; workflows, protection rules and deployment automation not yet implemented.

## Repository model

- `origin`: `https://github.com/paulplpl/billy-b-assistant.git` (authoritative fork).
- `upstream`: `https://github.com/Thokoop/billy-b-assistant.git` (fetch-only).
- `main`: reviewed integrated source; field devices install approved tags, not arbitrary main commits.
- `integration/upstream-*`: temporary branches; preserve upstream ancestry with merge commits.
- `feature/*`, `fix/*`: scoped changes. Retain historical backups outside active development.
- Fetch upstream with `--no-tags`; protect the fork's release-tag namespace. Never move published release tags.

## Continuous upstream integration

Proposed workflow: `.github/workflows/upstream-sync.yml`. Run daily and on manual dispatch. Monitor upstream main and releases; evaluate prereleases as appropriate, automatically attempt integration of a new stable release, and allow explicit integration of important fixes. Do not deploy automatically from detection.

1. Resolve the selected upstream release to an exact commit and identify the last integrated upstream ancestor. Skip already integrated commits. Record upstream tag and SHA.
2. Compare changed paths, interfaces, dependencies and deployment contracts against the custom extension registry in `ARCHITECTURE.md`. Identify upstream replacements for custom functions.
3. Create or reuse a dedicated integration branch based on the current reviewed fork main. Merge the selected upstream commit without importing upstream release tags. Preserve both parents. Do not silently resolve conflicts.
4. If conflicts arise, report paths and context in a tracking issue or workflow summary; leave main untouched. A coding agent or developer resolves them deliberately. Do not treat conflict markers as deliverable code.
5. If the merge succeeds, publish the integration branch and create or update a draft PR. Include selected SHA, base SHA, changed custom interfaces, known risks and test status. Avoid duplicate branches/PRs and overlapping sync runs.
6. Execute CI and require successful applicable checks plus owner review before merging. Recheck against current main before final integration. Do not squash the upstream ancestry.

The workflow's write-capable job must not execute newly fetched upstream code with write credentials. Run untrusted code tests in a separate least-privilege job/workflow without secrets or device access. Account for GitHub's restrictions on workflow-triggered events from `GITHUB_TOKEN`; explicitly trigger or authorize the required CI checks. Verify the actual repository permission and branch-protection settings before enabling automation. Use an appropriate scoped GitHub App or workflow credential only as needed.

## CI gates

Retain upstream regression, JavaScript, installation compatibility and ARM64 wheel workflows. Add tests for GPIO defaults/overrides, collision detection, configuration persistence, release origin/tag identity, optional music integration, visualizer lifecycle and update/rollback. Use MOCKFISH and synthetic configurations. Scan for secrets. Use required checks and review gates on main; verify protection settings with the owner. No real device credentials or hardware actions in CI.

## Continuous delivery

Use native managed update UI, release environments, health checks and previous-release rollback. Every field device must work without Home Assistant. No inbound SSH access or GitHub credentials are needed for public repository downloads.

- Proposed independent fork version sequence: `v3.0.0-beta.1`, `v3.0.0-rc.1`, `v3.0.0`, then monotonic patch/minor releases. Exact numbers remain to be confirmed; upstream parser accepts numeric versions and RC/beta suffixes, not arbitrary custom suffixes. Record upstream source SHA, fork commit, release notes and test evidence for every release.
- Ensure version discovery, release notes, Git origin and selected tag/commit agree with the fork. Verify tag integrity and release eligibility. Limit the stable channel to approved releases. Do not assume a GitHub draft release hides a pushed Git tag.
- RC channel on the selected canary; stable on other devices. Initially install manually with owner approval. Promote the same validated source commit where possible; rerun checks if it changes.
- Back up existing configuration/data and verify free space and OS/dependencies before installing. Older installations may need one-time bootstrap/service migration; confirm deployment protocol and system-component compatibility before relying on the updater.
- Update only when idle, stop motors safely, preserve hardware settings and private data, and validate startup. Use native automatic rollback when health checks fail, plus a verified recovery path for shared configuration/data changes. Retain the previous known-good release.
- Canary acceptance: verify both relevant hardware configurations before stable deployment; exercise button, motors, audio, voice, optional integrations, interrupted update and rollback. A healthy process alone is not physical acceptance.
- Scheduled unattended installation is deferred until reliable manual update cycles have been demonstrated. Custom Home Assistant fleet management is deferred; prefer native upstream MQTT and UI functionality.

## Acceptance checklist

- [ ] Initial upstream integration preserves history and approved custom functions.
- [ ] Branch protection and test permissions verified.
- [ ] Daily upstream monitoring and merge/PR workflow tested, including conflict and already-integrated cases.
- [ ] Fork-only release discovery and tag identity verified.
- [ ] RC installation and rollback demonstrated on canary.
- [ ] Second hardware variant validated with its own persistent configuration.
- [ ] Stable release approved and field update confirmed.

No workflow or release has been created merely by adding this specification.

## Runtime baseline (owner approved)
Python 3.13 only for required application CI (x86-64/ARM64) and managed Raspberry Pi ARM64 installation checks (Trixie). Retain legacy lock artifacts and historical constraint tests to avoid unrelated upstream churn; they do not confer supported runtime status. The upstream AEC wheel publishing workflow is unchanged. Existing root installations must be migrated to a 3.13 bootstrap/venv before managed update. Sendspin dependencies must be locked and validated in the same 3.13 environment before production activation.

## Device-side deployment script (owner requirement)
After validating the manual canary procedure, consolidate it into one
operator-run deployment entry point on each Billy. Reuse upstream
provisioning, system-package transaction, locked environment preparation,
configuration validation, supervisor and managed release/rollback mechanisms;
do not create a competing updater. First-time provisioning and updates are
separate modes. Require an explicit reviewed source identity, dry-run plan,
preflight, backups, device-specific settings, staged preparation, validation,
explicit activation and rollback. Be idempotent and safe to retry; retain
private data outside Git and report failures without printing secrets.
Default to the minimal USB audio baseline (no FFmpeg, MPD, custom ALSA tee
or I2S unless the hardware requires it). Preserve device-specific mixer
calibration; offer operator-run ALSA and native PortAudio acceptance steps.
Do not automatically reboot, claim motor pins or deploy from CI. Test on
both hardware variants and validate interrupted provisioning/recovery.
The actual entry point remains deferred until canary steps are validated.

### Configuration transaction and recovery lessons (canary)
Use the native configuration.patch_env() for intentional updates of existing
valid settings; validate full candidate content before any write/restart,
reject duplicate assignments, preserve comments and unknown keys, and avoid
appending active duplicates. Use native recovery save/approval mechanisms
for repaired files rather than manually editing state.json or deleting
quarantine/backups. Check critical device and credential settings locally
without exposing values; syntactically valid defaults are not proof of a
restored device configuration. Approval must be explicit, never automatic
just because validation passes. Do not approve a configuration with unsafe
motor settings. Restart foreground or installed services as appropriate.
Handle an absent state/recovery/runtime-error as normal; inspect state.json
reason, mode and needs_setup, and distinguish recovery /health from normal
/__runtime_health. HTTP connectivity alone is insufficient. Verify both
workers and the applied revision, allow probation to complete, and preserve
private recovery evidence. Add mocked CI regression and device acceptance
coverage for this sequence; a physical duplicate-key recovery on the canary
passed, but deployment script implementation and full rollback are pending.

### Bluetooth provisioning and local acceptance lessons
The native Bluetooth installer requires a registered billy.service with
correct non-root service user and installation identity; a foreground-only
canary must satisfy that prerequisite without enabling or starting the core
service. Verify the exact locked interpreter and working directory, do not
overwrite unrelated units, and do not bypass provisioning markers. Distinguish
package presence, provisioning, pairing, active transport, PCM transfer and
audible playback. B06 remains blocked despite pairing; no required RTKit,
D-Bus policy broadening or stack-version change approved by this test.
Retain minimal native ALSA/PipeWire ownership. Local UAME and teardown
passed B08/B09/B10.1; preserve hardware-specific GPIO overrides, calibration
and explicit opt-in settings. Native MQTT and HA remain unqualified and
optional. B11 managed activation, configuration persistence, restart and
rollback must still be verified. See CANARY_TEST_PLAN.md.

### Mandatory field Wi-Fi provisioning gate (B11.8)

Include upstream Wi-Fi startup checks, onboarding UI, required system units,
NetworkManager dependencies and permissions in the eventual device-side
deployment entry point. Validate installation paths and persistent state for
the managed runtime, and test first install, update, rollback and interrupted
provisioning without losing a known-good network. Keep network profiles and
credentials outside Git, CI artifacts and diagnostic output. CI must use
synthetic credentials and simulated networking; no live network reconfiguration
or reboot from CI. Physical Wi-Fi validation on the Trixie canary is required
before field release; no unattended network changes during software updates.

### Supervised pilot gate and deployment priority (December 12, 2026)

Owner prioritizes the operator-run deployment entry point now that B11.2,
B11.3, B11.4 (idle crash) and B11.7 passed on Hardware B. Clean installation
on the current canary is required after implementation and backup, then
repeat execution, known-good configuration restoration (B11.5), native
managed update/rollback (B11.6), and Hardware A qualification. Preserve
validated device configuration, private data, network profiles, system
units, mixer calibration and a bootable recovery path outside Git.
A clean application installation must not rely on an inherited venv or
Billy service units; distinguish clean application install on existing OS
from fresh OS bootstrap, which needs separate qualification.

Generate service definitions from a verified install root, service user
and exact locked interpreter (not direct main.py execution). Preserve
real-time limits and correct supervisor entrypoints. Verify effective
ExecStart, enabled/active state, worker readiness, zero restart loops,
health revision and hardware acceptance. Keep automatic Wi-Fi checking
disabled in the initial supervised pilot until LAN/WAN separation is fixed.
Prefer persistent native NetworkManager profiles; backup/verify profiles
without printing credentials; do not migrate or change active networking
implicitly. Bounded persistent journaling is desirable; known credential
logging defect D-WIFI-001 remains open and prioritized for separate fix/PR.
Owner accepts temporary supervised risk and open hotspot strategy, not
security qualification. Rotate exposed test credentials and avoid entering
primary credentials into affected flow. Limit onboarding to controlled
operator use. Full network fault-injection and unattended release gates
remain in force for the later release. No automatic upgrades or activation
from CI. No competing updater. See CANARY_TEST_PLAN.md DEP-01 checkpoint.

