# Supervised pilot deployment runbook (DEP-04.7)

Status: implementation candidate; CI and owner review required before DEP-05.
This is the fork's deployment interface, not a field-release approval.
Do not execute mutating examples on Alice until the independent recovery
copy, host ownership audit, reviewed cleanup plan and explicit owner
authorization are complete. Hardware A follows successful DEP-06/07 on B.

## 1. Scope and operator inputs

- Raspberry Pi OS Trixie ARM64, Python 3.13; non-root service account.
- Reviewed full bootstrap commit from paulplpl/billy-b-assistant, exact
  HTTPS origin, clean checkout at the final canonical path.
- Explicit local GPIO assignments, pinmux, USB audio, port and network
  review. Use the native configuration editor or a verified private backup.
  Hardware A (BCM 18/14/15/23) remains provisional physically; B
  (17/22/27/24) was tested with the prior physical candidate only.
- Independent recoverable SD/host backup AND a verified private
  application snapshot when migrating an installation.
- Review exact sudo capabilities, native package and Bluetooth side
  effects, user services and effective systemd overrides. Do not grant
  blanket NOPASSWD, enable the root Wi-Fi startup unit, change networking,
  upgrade the OS or reboot implicitly.
- The native legacy setup/system/install.sh and upstream README setup
  commands are not the supported fork pilot installer.

All examples are templates; variables must be set locally to reviewed
values. Never paste real credentials, configuration, backups or raw logs
into Git or CI. Use a private mode-0700 backup parent outside any Git
checkout. Do not run the deployment tool as root.

## 2. Before replacing an existing installation (DEP-05)

Preserve the working device first. Read-only audit and independent
recovery-copy verification precede any stop, cleanup or move-aside.
See DEP-03's host inventory and DEP-01 in CANARY_TEST_PLAN.md.

Use a separately reviewed copy of the tool, identified by TOOL, if the
old installation does not contain it. ROOT is the existing installation's
canonical path, SERVICE_USER its non-root owner, OLD_SHA its actual
full Git HEAD, and SNAPSHOT a new private application snapshot path.
Only after approved quiescence (all Billy services/timers and other writers
stopped) may the operator create the snapshot:

```sh
python3 -B "$TOOL" backup --root "$ROOT" --user "$SERVICE_USER" \
  --revision "$OLD_SHA" --backup "$SNAPSHOT" --confirm-quiescent
python3 -B "$TOOL" verify-backup --root "$ROOT" --user "$SERVICE_USER" \
  --revision "$OLD_SHA" --backup "$SNAPSHOT"
python3 -B "$TOOL" restore --root "$ROOT" --user "$SERVICE_USER" \
  --revision "$OLD_SHA" --backup "$SNAPSHOT" --destination "$NEW_STAGE"
```

Restore only creates and checks a new private staging tree. It never applies
data or settings to live services. It is not an SD/host recovery test.
Keep the original installation, old native state, all unclassified data,
private extensions, network profiles and calibration recoverable separately.
The application snapshot allowlist is deliberately narrower than full
host or installation backup. Do not delete or reuse incomplete snapshots.
Review actual systemd, sudoers, D-Bus, package ownership, Bluetooth,
NetworkManager/netplan, journaling, audio, boot/pinmux and rollback artifacts.
No blanket cleanup; unresolved ownership requires a manual disposition.

## 3. Clean application installation (DEP-06)

After separate authorization and reversible old-root/host reconciliation,
obtain the exact reviewed bootstrap commit in the final root. Do not
checkout over the working root. The example assumes an absent ROOT and
an existing writable parent owned by the service user.

```sh
umask 022
git clone --no-checkout https://github.com/paulplpl/billy-b-assistant.git "$ROOT"
git -C "$ROOT" checkout --detach "$BOOTSTRAP_SHA"
git -C "$ROOT" rev-parse HEAD
git -C "$ROOT" remote get-url origin
git -C "$ROOT" status --porcelain --untracked-files=normal
cd "$ROOT"
python3 -B tools/deploy.py plan --root "$ROOT" --user "$SERVICE_USER" \
  --revision "$BOOTSTRAP_SHA"
```

Verify exact HEAD and clean source before running any preparation. The root,
tracked files and their parent directories must be owned by the service user
and not group/other-writable. An existing checkout made with umask 002 may
have mode 0775 directories and 0664 files even with clean Git status. Review
and correct only the identified unsafe paths (remove group/other write bits,
not execute bits); do not recursively chmod private data or the environment.
A green
plan is only preliminary; it is not authorization for host mutation.
Do not inherit an old venv, state/software, recovery database or private
device extension. Do not retarget the bootstrap symlink on later updates.

For same-root migration from a verified application snapshot, first run:

```sh
python3 -B tools/deploy.py install --root "$ROOT" --user "$SERVICE_USER" \
  --revision "$BOOTSTRAP_SHA" --backup "$SNAPSHOT" \
  --backup-revision "$OLD_SHA" --confirm-host-reviewed --confirm-quiescent
```

For a genuinely new installation, provide an independently reviewed private
mode-0600 .env at ROOT (never use an unknown default GPIO profile), then use
the same command without snapshot options and with --fresh-install.

Both modes return ready only after preparation (and import for migration).
At this boundary core and web must still be disabled/inactive; the Wi-Fi
startup check remains disabled. Review the actual prepared configuration,
audio, GPIO assignments, pinmux, safe physical clearance, boot/recovery
conditions and host receipt. Only after owner approval repeat the same
install command with the same identity/options plus
--confirm-hardware-reviewed. The first invocation must not include this flag.
The second invocation starts and verifies the native services and records
completion only after strict initial probation. Native Bluetooth prerequisite
configuration is retained; transport and calls are not qualified by this.

Use the original locked bootstrap for subsequent runtime verification:

```sh
venv/bin/python -B tools/deploy.py verify --root "$ROOT" --user "$SERVICE_USER" \
  --revision "$BOOTSTRAP_SHA"
```

Add --initial-baseline only to check initial activation evidence before
normal configuration changes or managed software jobs. A completed install
rerun uses current-runtime verification and must not restart or rebuild;
backup-mode rerun needs the original verified migration snapshot.

## 4. Interrupted installation

Inspect the durable install receipt and actual service/lock states:

```sh
python3 -B tools/deploy.py inspect-install --root "$ROOT" --user "$SERVICE_USER" \
  --revision "$BOOTSTRAP_SHA"
```

The coordinator reports fixed sanitized phase/reason codes; unknown native
errors still require local receipt inspection. Preparation progress is sent
to stderr and JSON results to stdout. Treat direct native progress logs as
private; never paste raw logs containing credentials.
Do not delete receipts or edit native state to force progress. Reconcile
only after operator review and quiescence. Use reconcile-install with
--recovery-action resume-preparation, finalize, or stop and both
--confirm-host-reviewed and --confirm-quiescent. Supply the original
--backup and --backup-revision only for backup-mode preparation resume.
Finalize is permitted only with completed activation evidence and strict
verification; it does not start hardware. Stop disables owned workers,
core first; actual shutdown must be confirmed physically. Partial native
package/host effects, foreign units, or interrupted file copies may require
manual reconciliation. Do not use resume to restart a stopped or failed
activation. A failed cleanup or unobservable service is not safe shutdown.

## 5. Managed update and rollback (DEP-07)

After clean install and physical checks, stop all writers under owner
approval and create a new verified application snapshot bound to the
unchanged bootstrap SHA, then return to the healthy runtime. Independently
review current host/SD recovery, data freshness and physical idle state.
No competing operator, settings save or web update during the operation.
Use exact approved fork tag and 40-character commit, eligible under the
configured native release channel. No latest, branch-tip or unapproved tag.

```sh
venv/bin/python -B tools/deploy.py update --root "$ROOT" --user "$SERVICE_USER" \
  --revision "$BOOTSTRAP_SHA" --backup "$CURRENT_SNAPSHOT" \
  --release "$APPROVED_TAG" --target-commit "$APPROVED_SHA" \
  --confirm-host-reviewed --confirm-idle
venv/bin/python -B tools/deploy.py update-status --root "$ROOT" --user "$SERVICE_USER" \
  --revision "$BOOTSTRAP_SHA" --job-id "$JOB_ID"
```

Record the returned native job ID and inspect that exact job. Submission
exit 0 is not completion. Status exit 2 means pending, 1 means failed,
rolled back, unavailable or blocked, 0 means native complete plus matching
candidate/selected commit, current two-worker health and approved
configuration digest. A healthy fallback after automatic rollback is not
update success. Native retains the latest job only; retain sanitized job
evidence externally before another submission. Do not blindly resubmit
after dispatch timeout or uncertainty.

For deliberate rollback, confirm the exact previous native release SHA
from reviewed deployment evidence (the bootstrap SHA if the previous
record is baseline), verify a current snapshot and repeat the idle and
host review:

```sh
venv/bin/python -B tools/deploy.py rollback --root "$ROOT" --user "$SERVICE_USER" \
  --revision "$BOOTSTRAP_SHA" --backup "$CURRENT_SNAPSHOT" \
  --target-commit "$PREVIOUS_SHA" --confirm-host-reviewed --confirm-idle
```

Use update-status with the new job ID. Rollback does not reverse APT,
shared-data or settings changes; incompatible prior settings can prevent a
rollback. Never hand-edit selection.json or retarget the bootstrap.
Current health and recorded release identity are not source attestation,
backup completeness, physical qualification or release approval.

## 6. Acceptance and remaining gates

DEP-04.7 exercises actual cross-phase receipts, native parser, selection,
health predicates and backup integrity in disposable synthetic roots;
host registration, privileged services, interpreter execution, source
archive preparation, system packages and physical workers are simulated.
Native archive and real process handoff are tested separately in existing
regressions. See DEP-04_IMPLEMENTATION.md for exact coverage and limitations.
No CI invocation may touch a real device.

Before DEP-06 require DEP-05 independently recoverable backup and explicit
host cleanup approval. After clean installation require supervised boot,
physical I/O, voice, audio and local playback checks, device-local settings,
MQTT/HA where configured, repeat execution, known-good configuration
restoration and native managed update/rollback. Then Hardware A and separate
DEP-09 supervised release decision. Field Wi-Fi resilience/security and
Bluetooth/Sendspin acceptance remain separate. No stable or unattended
release implied by green CI.
