# DEP-03 — Device-side deployment architecture

Status: owner approved direction (December 12, 2026); detailed CLI and
transaction design below proposed for DEP-04 implementation and verification.
Based on DEP-02 audit at 6309bfc268188783c34b01f1b2a1026b0a7b91f7. No implementation, installation, tag or
physical acceptance implied by this document.

## Decisions

- One operator-facing Python entry point, provisionally tools/deploy.py,
  for fresh application install, recovery, verification and native updates.
  Reuse upstream runtime, system package transaction, configuration/recovery,
  release selection and updater. No parallel release state machine.
- Deprecate setup/system/install.sh as the supported fork installer; retain
  historical/upstream code unless a separately reviewed change is required.
  Replace operator instructions after tested replacement exists. Do not run
  legacy installer on a working pilot network.
- Owner explicitly retains Bluetooth packages. Preserve native Bluetooth
  prerequisite configuration and receipts with disclosed host changes and
  explicit preparation approval. Register correct disabled billy.service
  before calling system_packages.ensure. Keep automatic Bluetooth takeover
  off; B06/B07 transport/call acceptance remains open. Do not remove or
  redesign the Bluetooth stack as part of deployment.
- Pilot baseline Trixie ARM64 / Python 3.13, unified NetworkManager, existing
  network connection, USB audio, explicit per-device GPIO settings. No
  mandatory FFmpeg, MPD, custom ALSA loopback or I2S. No OS upgrade, reboot
  or network migration implicit in app install. Automatic Wi-Fi check stays
  disabled in pilot; security and resilience backlog remains as in DEP-01.
- Clean application installation on existing OS first; fresh OS bootstrap
  separately qualified. Hardware A follows Hardware B automation acceptance.

## Stable bootstrap and releases

At install root, build the pinned baseline environment with
billy_runtime.environments.prepare in its final directory, verify hash,
manifest, completion marker, probes and interpreter sys.prefix, then
publish root/venv as a directory symlink to that validated environment.
Never symlink just bin/python, relocate a built venv, retarget bootstrap
during ordinary release updates or overwrite an unknown existing venv.
Service templates use root/venv/bin/python and stable root/main.py and
root/webconfig/server.py, preserving real-time limits and service user.
Baseline and recovery run from that independent bootstrap; dispatch uses
the same stable interpreter. Validate these contracts in DEP-04 tests and
on the Pi; the directory-link implementation is a design, not yet proven.

Native updates fetch and verify fork tag/commit, extract into a release
directory, prepare an independent environment, and link approved shared
data. Native selection.json (not a hand-edited symlink) is authoritative;
current-source is a best-effort navigation link. Native activation uses
both worker reports, config revision/effective match and 30-second health
window; physical acceptance remains separate. Failed health restores
previous selection. On successful update native prune retains current and
previous release directories only; baseline bootstrap stays outside that
pruning scope. Do not delete previous working environment after success.
Application rollback does not reverse OS packages or shared data changes.
Use native rollback and independently verified backup/restore.

## Proposed operator interface

Common explicit installation root, service user and source identity.
Use validated local checkout of authoritative fork and exact reviewed SHA
for bootstrap; approved immutable tags for normal update. Document how
operator obtains/verifies bootstrap checkout before invoking tool.
Never execute an unverified download as root or infer latest branch as
approved source. CLI names/flags are provisional, not runnable today.

| Command | Contract |
|---|---|
| plan | Strictly read-only; report OS, identity, dependencies, conflicts, permissions, storage, config and intended actions without secrets. |
| backup | Create versioned private backup outside target root; manifest and verify recoverability, no overwriting previous backup. |
| prepare | Apply explicitly approved package/service plan, build locked env, import or stage config, no core activation. |
| activate | Explicit operator authorization, validated wiring/config and idle hardware; enable/start approved core/web services. |
| verify | Read-only exact effective units, interpreter, runtime reports, config revision, readiness and sanitized status; operator physical checklist. |
| install | Guided one-stop orchestration of plan, backup as applicable, prepare, activate, verify with separate confirmation before hardware activation; no silent destructive reset. |
| restore | Explicit known-good configuration/data restore using validated backup; preserve current copy and native recovery semantics. |
| update | Delegate approved version to native updates.queue, surface native job and health status; operator confirms idle. |
| rollback | Delegate to native rollback; preserve shared config/data and report result. |

No GUI replacement. Existing Settings software management and recovery UI
remain supported. Status reports must distinguish preparation, service
readiness, physical acceptance, and native update completion.

## Transaction and boundaries

1. Validate non-root execution identity, allowed root path, source commit
   and origin, OS/architecture/Python, disk headroom (including backup and
   native environment requirements), effective sudo capabilities, service
   ownership, port/audio/GPIO conflicts and current network state.
   Do not print credentials or read unnecessary private data for plan.
2. Require validated external recovery copy before replacing a working
   installation. Inventory units/drop-ins, enabled/active state, .env,
   profiles/personas/knowledge/songs/models/wakewords/custom sounds/history,
   application-owned state, persona.ini and additional local private data;
   classify old job/selection/runtime and environment absolute paths
   separately. Back up native network profiles, ALSA calibration and
   relevant host configuration as private artifacts, no automatic network
   restoration over active SSH. Verify manifest, ownership, mode, checksums,
   free space and operator recovery path (prefer bootable spare SD or
   independent backup). Do not delete current root as routine installation.
3. Prepare reviewed clean checkout at final path. Reject unexplained
   collisions or unowned units. For existing canary, operator-approved
   stop/disable and reversible move-aside after backup; do not copy old
   venv, software selection, job, or runtime metadata into new root.
   Preserve private data and validate candidate configuration via native
   validation/recovery. Fresh setup without valid hardware settings must
   remain safe, not silently authorize motors.
4. Render approved root/user systemd units and validate before atomic
   installation and daemon-reload. Install core unit disabled before
   native Bluetooth prerequisite setup; do not let legacy installer enable
   all services. Reuse system_packages.ensure under native operation lock,
   explicit privilege approval and receipt. Preparation ordering must
   bootstrap enough standard Python/dependencies to invoke native package
   APIs; verify this on genuinely fresh application root and test minimal
   OS prerequisites separately. No blanket sudo grant automatically.
   Privileged calls, including native sudo -n systemd-run, need documented
   policy review; no claim that current native permission model is hardened.
5. Prepare locked environment at final path, validate and publish bootstrap
   directory link once. No unapproved service activation. Keep durable
   nonsecret transaction receipt and serialize concurrent operations; use
   known validated phase outputs on repeat execution, not blind rebuild.
   On failure preserve known-good source, data, profiles and backup; undo
   only owned unit/link changes where safe. APT side effects are not
   automatically rolled back. Report manual recovery when needed.
6. After explicit configuration and physical I/O approval, enable/start
   managed web/core, verify native readiness and healthy revision, record
   sanitized evidence. Keep automatic Wi-Fi check and canary rollback
   timer disabled unless deliberately requested for separate tests.
   No automatic reboot; supervised reboot is an acceptance test.
7. For updates/reinstall/rollback use native job and operation lock; no
   hand-editing of selection.json. Verify previous release remains usable,
   native status and health, config/data preservation and independent
   backup restore. No destructive release cleanup outside native policy.

## DEP-04 tests and acceptance gates

| ID | Acceptance |
|---|---|
| DEP-T01 | Plan causes zero mutations; reject unsupported OS/root/user/SHA, wrong origin, conflicting units, insufficient storage/privileges. |
| DEP-T02 | Synthetic backup integrity/private modes; restore rejects traversal, unexpected links, corrupt manifest; preserve existing data; no secret output. |
| DEP-T03 | Render service templates with correct user/root, bootstrap path and RT limits; preserve unrelated units/drop-ins; disabled during preparation. |
| DEP-T04 | Locked environment completion, directory link and sys.prefix; no stale venv adoption or relocation; native baseline, candidate and recovery dispatch work. |
| DEP-T05 | Reuse package plan and Bluetooth prerequisites; fail safely on package errors; no implicit networking/OS upgrade/reboot; mocked host changes only. |
| DEP-T06 | Explicit activation, safe config/GPIO validation, recovery UI distinguished from healthy normal workers, no repeated restart loop. |
| DEP-T07 | Idempotent rerun and phase failure/retry; preserve backup/current selection; reject concurrent operation; sanitized reports. |
| DEP-T08 | Native update and failed health rollback preserve previous env, shared data and immutable bootstrap; verify tagged identity and cleanup scope. |
| DEP-T09 | Physical clean application install Hardware B, reboot, AI/audio/GPIO/local songs and MQTT/HA where configured; B11.5/B11.6 restore and update/rollback. |
| DEP-T10 | Hardware A independent wiring/audio/config verification, same reviewed script; no inherited per-device assumptions. |

Extend existing deployment tests and CI using synthetic configs, mocked
commands, disposable test roots and native test fixtures; no real device
mutation or hardware from CI. Review exact candidate CI before device
installation. No field release until owner approves supervised gate.
Remaining full field security/resilience and Bluetooth transport tests
are not closed by DEP-03.

## DEP-05 host cleanup and ownership audit (owner-approved refinement)

A clean application root alone is insufficient. Before DEP-06, inventory
and classify nonstandard host and service-user configuration, including
manual test artifacts and prior installer side effects. DEP-04 must define
the installer-owned file/service manifest and safe replacement rules;
DEP-05 must reconcile actual host inventory against that manifest before
cleanup. No automatic blanket deletion of /etc or package-owned files.

Inventory at least:
- /etc/systemd/system and user systemd units, drop-ins, enablement links,
  legacy services, timers, /usr/local/{bin,sbin}, scheduled jobs and linger.
- /etc/sudoers.d, /etc/dbus-1/system.d, /etc/bluetooth,
  /etc/pipewire, /etc/wireplumber, service-user .config and local audio rules.
- /etc/systemd/journald.conf.d, /etc/NetworkManager and /etc/netplan;
  temporary hotspot/DNS artifacts, test rollback/diagnostic scripts and logs.
- /etc/asound.conf, service-user .asoundrc, ALSA state, /etc/udev/rules.d,
  /etc/modules-load.d, /etc/modprobe.d, /boot/firmware and package-owned
  changes, including executable capabilities.
- Installed/manual packages, APT sources/pins and previous installation
  paths, device data and independent recovery copies.

Use read-only metadata, package ownership/conffile verification, unit
properties and local content comparison; filenames alone do not establish
ownership. Keep raw config, credentials, journals and backups private.
Compare against a matching Trixie package/OS baseline where available;
record uncertainty when original state cannot be established.

Classify every discovered nonstandard item: installer-managed
(remove/recreate), test-only (remove after backup), obsolete legacy
(restore package/default only when safe), device/OS prerequisite
(preserve or explicitly migrate), or unknown (investigate before mutation).
Record path, purpose, owner, prior enabled state, backup and rollback,
disposition and verification. Keep native working NM profiles, SSH access,
verified hardware calibration/pinmux, private data and independent recovery
backup; do not remove network, Bluetooth packages, user privileges or
unrelated system settings merely because they differ from defaults.
Bluetooth integration remains in scope for native regeneration. Bounded
persistent logging is an intended installer-managed setting, but do not
purge existing evidence as a cleanup side effect.

Only after reviewed DEP-04 implementation, verified recovery copy and
owner approval: stop/disable old Billy services; quarantine old root,
units and confirmed artifacts; restore reviewed OS defaults where safe;
verify no stale Billy services/units or venv are usable by the new install.
Do not start competing instances or alter the active network implicitly.
Native package inventory is not proof of a fresh OS install; do not
purge/reinstall packages indiscriminately. Record retained prerequisites
and host differences. New tool must recreate every required Billy-owned
host artifact from source, with receipt; compare post-install manifest
and effective configuration against pre-install inventory. Unknown
artifacts and independent network/privilege recovery remain explicit gates.
No cleanup executed by this design update.
