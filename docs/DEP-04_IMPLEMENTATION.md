# DEP-04.1 — read-only deployment planning

Implementation increment, not DEP-04 completion. Based on DEP-03 at b686310.
The operator-facing entry point is tools/deploy.py. At this initial checkpoint only the plan subcommand
was implemented. See DEP-04.2 below for additional snapshot commands. It deliberately cannot prepare, activate, restore, update,
rollback, delete, install packages or mutate network configuration.

Run as the intended service user from the reviewed checkout:
```sh
python3 -B tools/deploy.py plan --root /home/pi/billy-canary --user pi --revision FULL_REVIEWED_SHA
```
Replace FULL_REVIEWED_SHA with an actual reviewed 40-character commit.
This is an inspection, not an instruction to clean or activate the working Pi.
Exit 0 means preliminary checks pass, never authorization to prepare.
Exit 1 means preliminary checks are blocked; exit 2 invalid input.
The existing canary is expected to report blockers for existing units and venv.

The manifest distinguishes expected managed/native Bluetooth files from
legacy/test candidates and shared OS/device configuration. Presence and
filenames are not evidence of ownership. The inventory does not read file
contents or credentials, recurse through directories, inspect sudo policy,
or establish package ownership. DEP-05 needs a separate reviewed local
inventory and independently verified backup before any cleanup.
The native Bluetooth helper also enables linger and changes shared BlueZ
configuration and user units; review XDG_CONFIG_HOME, enabled links and
package-owned files locally. Do not remove profiles, privileges or audio
settings merely because they are nonstandard.

The existing pytest regression matrix discovers tests/deployment.
DEP-T01 and T03 coverage is partial: tests check read-only plan boundaries,
identity, template rendering, inventory metadata and conflicting units.
Remaining DEP-T01 checks (permissions, full storage, effective unit
ownership, config/audio/GPIO/port/network checks) remain open. T02, T04–T08
remain implementation work; T09/T10 are physical acceptance.
No script or service on Alice has been modified. No legacy installer
retirement or release authorization is implied by this increment.

## DEP-04.2 — private application snapshots and restoration staging

DEP-04.1 regression run 49054034127 completed successfully at 10e99ae.
The new increment adds backup, verify-backup and restore (stage only).
All commands run as the existing non-root service user. The backup command
checks the source checkout's full SHA and fork origin, requires explicit
quiescence confirmation and refuses active or unobservable Billy services
and timers. Stop foreground writers separately; no services are stopped
by the tool. Do not exercise these commands on Alice until the reviewed
DEP-05 backup procedure is approved.

Example syntax, using an existing operator-owned private backup parent
(mode 0700) outside the installation and any Git checkout:

```sh
python3 -B tools/deploy.py backup --root /home/pi/billy-canary --user pi \
  --revision FULL_SOURCE_SHA --backup /home/pi/private-backups/billy-001 \
  --confirm-quiescent
python3 -B tools/deploy.py verify-backup --root /home/pi/billy-canary --user pi \
  --revision FULL_SOURCE_SHA --backup /home/pi/private-backups/billy-001
python3 -B tools/deploy.py restore --root /home/pi/billy-canary --user pi \
  --revision FULL_SOURCE_SHA --backup /home/pi/private-backups/billy-001 \
  --destination /home/pi/private-backups/stage-001
```

Use the original installation's exact source SHA (not automatically the
tool's current checkout SHA). The root argument identifies the original
installation in the manifest, not a destination for live restoration.
No target path may already exist. Restore creates a separate new private
directory and verifies it against the backup. It does not write into the
installation, validate/approve a repaired .env, switch software selection,
or activate any services. Subsequent DEP increments must use native
configuration validation and recovery/approval before applying staged data.

Snapshot scope: .env, persona.ini, profiles, personas, knowledge, custom_songs,
models, wakewords, private, custom wake-up sounds and response history,
and state/last_song.json if present. .env is required. This is a deliberately
restricted allowlist; other application-owned state and local files must
be identified before cleanup. Old software selection, update jobs,
recovery evidence, runtime state, venv and release environments are NOT
imported. Retain old installation and independent recovery copy in DEP-05.
No automatic migration of unclassified data is authorized.

Each snapshot uses an exclusively created directory with directories 0700
and regular files 0600. SHA-256 and sizes cover every payload file; the
manifest records original mode/owner/group for reviewed recovery, and a
completion marker binds the manifest bytes. Verification reconstructs
the entire tree and rejects unexpected entries, traversal records, links
(including hardlinks), special files, changed content and unsafe modes.
Original metadata is evidence, not blindly applied permissions. The
manifest is an integrity check, not a signature or encryption. Keep
snapshots and raw evidence private. An interrupted backup/stage can leave
an incomplete private directory; never adopt it or reuse its path.
No automatic deletion. No adversarial same-user filesystem concurrency
guarantee; operator quiescence is mandatory. No automatic free-space
reservation or transactional filesystem snapshot is implemented.

DEP-T02 synthetic tests cover roundtrip, private modes, no overwrite,
corruption, traversal, link/special file rejection, Git/destination
boundaries and active-service rejection. Actual CI results pending at
commit. Host configuration, package/privilege inventory, native NM
profiles, ALSA state, bootable recovery image, independent media backup,
full state classification and native live restoration remain separate
gates. A local backup alone does not authorize DEP-05 cleanup or satisfy
B11.5. No physical-device operations were performed.

## DEP-04.3a — guarded native package and bootstrap preparation

DEP-04.2 regression run 49054552603 completed successfully at d887e9f.
This increment introduces tools/deploy_prepare.py and the prepare command.
It implements the native package/environment transaction, not the complete
one-stop installer. No physical invocation or activation is authorized.

### Preconditions and deliberate limitations

- Execute from the exact reviewed, clean target checkout as its non-root
  service user on Trixie ARM64/Python 3.13. The plan must pass all applicable
  checks; existing core/web units and a receipt-owned bootstrap are verified
  separately. The preliminary plan's ready_for_preparation field remains
  false until the remaining preflight work is implemented.
- DEP-05 independent backup, operator recovery path, host inventory and
  ownership audit must already be reconciled. Explicit confirmations
  attest to this and to quiescence; they do not prove these facts.
- A private regular .env (0600) is required, with literal
  WIFI_ONBOARDING_MODE=unified and BLUETOOTH_AUTO_SWITCH=false. Stock fish
  only; non-stock private extensions require separate review.
  This pre-package structural check is not full configuration validation.
  Native full validation runs in the locked environment before publishing
  the bootstrap. Data import and configuration restoration are separate
  work; no old state directory may be copied into a clean root.
- An administrator must register the exact rendered core and webconfig
  units, both inactive and disabled, before prepare. No automatic
  system-file replacement or unit installation is implemented in this
  increment. The helper checks root ownership, contents, effective user,
  working directory, fragment and drop-ins. The native Bluetooth realtime
  drop-in is allowed only if its exact contents match.
- Legacy/test units and the automatic Wi-Fi check must be absent in this
  increment. Automatic registration of the disabled units and reviewed
  Wi-Fi service/privilege integration remain separate DEP-04 work.
  A sudo -n true check is only a minimal prerequisite, not a least-privilege
  review. Do not grant broad privileges just to satisfy it.
- Native package preparation changes the host (APT transaction, BlueZ,
  D-Bus, WirePlumber, user services and linger); it does not merely build a
  venv. Its own guarded APT policy and receipts remain authoritative.
  No implicit OS upgrade, network migration, optional component install or
  reboot is requested. Native Bluetooth setup may restart Bluetooth and
  WirePlumber; Billy core and webconfig must remain inactive.

### Transaction

The prepare subcommand requires both --confirm-quiescent and
--confirm-host-reviewed, plus the common --root, --user and --revision
arguments. It is not a runnable instruction for the current Alice root.
The wrapper takes the exact state/software/operation.lock used by native
updates.execute (not storage.transaction's different lock filename).
It refuses an inherited venv or state directory on a first attempt.
The private receipt is state/deployment/prepare.json. Existing interrupted
or foreign receipts block retries rather than guessing which host effects
are safe to undo; no APT rollback is attempted. A completed receipt permits
a verified no-op rerun only with unchanged source/config/lock, native
packages ready and the same directory symlink.

Native system_packages.ensure and check precede environments.prepare.
The locked candidate is built at its final state/environments path.
Manifest, lock hash, completion marker, Python 3.13, resolved sys.prefix
and native configuration validation must pass. Only then create root/venv
as an exclusive directory symlink. Check prefix again through the stable
launcher path; remove only the newly created link if this check fails.
Never relocate the environment, replace a pre-existing venv, edit
selection.json, activate Billy services or delete the previous release.
A failure after host changes needs manual reconciliation; a prepared
receipt is not runtime health or physical acceptance.

Mocked tests exercise native call ordering, repeat execution, inherited
state, unsafe configuration, package and interpreter failures, link
rollback, lock mismatch, shared-operation exclusion and unknown drop-ins.
DEP-T04/T05/T07 are partially implemented. Automatic unit installation,
host artifact reconciliation, full preflight and configuration import,
interrupted phase recovery, actual supervisor baseline/candidate/recovery
dispatch, activation and update/rollback remain open. Do not move to
DEP-05 cleanup until these implementation and CI gates are reviewed.

## DEP-04.3b — ownership-aware systemd registration

DEP-04.3a regression run 49055082059 passed at 20281da. This section
supersedes its manual-unit-registration prerequisite and missing Wi-Fi
check unit restriction. The automatic Wi-Fi check is now registered but
remains disabled/inactive throughout preparation and the supervised pilot.
Legacy Wi-Fi setup, separate Bluetooth and temporary V&V rollback units
remain excluded. Existing host artifacts must be reconciled during DEP-05.

Prepare now writes the intended unit hashes to its private receipt under
the native operation lock before any privileged registration. The host
module checks unit names, systemd state, destination paths, drop-ins and
stale enablement links. It renders the three native units, copies them into
a root-owned staging directory, verifies exact bytes and mode, and uses
exclusive hard-link publication (ln -T without -f), not an overwrite.
Only its own staging files are cleaned up. No start, enable, network
migration, privilege grant, reboot or removal of existing unit files.
Reload systemd and verify effective paths, users, launchers, disabled/
inactive state and allowed realtime drop-in before package setup. A
partial registration or failed reload retains installed files and an
interrupted receipt for manual reconciliation; no automatic retry/cleanup.
Do not run prepare against the current working Alice installation.

Before native package setup, reject stale Billy-specific WirePlumber,
D-Bus, realtime and obsolete sudoers artifacts. Review shared BlueZ config
and linger state before allowing native changes. Require conventional HOME
and XDG config locations. After preparation, record actual native artifact
ownership, mode and SHA-256 in the private receipt. An exact prepared
receipt is required to reuse the registered units; native artifact drift
blocks reuse. These local hashes are not a cryptographic authorization
boundary. Native helper still restarts Bluetooth/WirePlumber, enables user
linger and modifies shared BlueZ settings, as previously approved.
A native host artifact can be root-only on some hosts; an unreadable
artifact is a preparation failure, not silently accepted.

Host inventory now also identifies native/legacy captive-portal fragments
and user linger. The inventory does not establish ownership of arbitrary
host files; independent backup, package conffile comparison, actual host
inventory and reviewed cleanup remain DEP-05 requirements. Native user
service enablement and shared configuration effects need physical
verification. Journald standardization and full privilege policy are still
open; no sudoers entry is generated. The root Wi-Fi unit points to the
native checkout script; its upstream privilege model requires explicit
review before enabling or invoking it. Do not equate inactive registration
with security qualification.

Mocked tests cover exclusive publication, existing files/links/drop-ins,
stale enablement, partial registration, competing destination creation,
reload failure, unknown unit state and native artifact drift. Preparation
tests now check registration precedes native packages, interruption
preserves intent and successful reuse does not register again.
CI pending at this checkpoint. No physical operation, main merge, tag or
release. Full preflight, config import, interrupted phase reconciliation,
native supervisor dispatch, activation/health and native update/rollback
remain open DEP-04 work.

## DEP-04.4 — supervised initial activation and baseline verification

DEP-04.3b regression run 49055630345 passed at bbe9d71, including the
x86-64 and ARM64 Python matrix, UI and regression gate.

The activate and verify commands use the prepared root/venv/bin/python,
as the non-root service user. Activate additionally requires both
--confirm-quiescent and --confirm-hardware-reviewed. These attest that
the operator has verified wiring, pinmux/reserved pins, audio devices,
physical clearance, idle hardware and a local stop/recovery path.
Static native configuration validation does not establish these facts.
All four physical BCM overrides must be present; do not silently select
upstream defaults. The native validator checks collisions, duplicate
keys, schema and GPIO layout. MOCKFISH=true is not accepted for this
physical pilot command. No GPIO resources are claimed by the validator.

Activation requires the same reviewed clean source, unchanged exact
configuration bytes and prepared receipt, native package readiness,
bootstrap manifest/link, and registered disabled unit definitions.
Existing software selection/jobs or recovery directory block this
initial-baseline-only operation. No manual editing or approval of
native recovery state. Native recovery/configuration migration is
still separate implementation work.

Under the native operation lock, write activation.json before starting
either worker. Start web and core while both remain disabled. Wait
for native updates.healthy(root, "baseline:baseline") to establish
two fresh worker reports, matching config/effective revision and
30-second probation. Require the reports' healthy periods to begin
after the current activation began, recovery mode healthy with the
matching last-known-good digest, no runtime-error, both services
active/running and zero systemd restarts. The nominal health deadline
is 180 seconds; individual systemctl/inspection calls have their
own bounded timeouts. Enable only the two workers after probation;
recheck effective unit definitions, runtime health and configuration.
Wi-Fi remains inactive and disabled.

Caught startup/enablement failures trigger stop (core first) and
disable of the two previously verified units; verify inactive and
disabled state and record the result. A failed cleanup is explicitly
reported as shutdown not confirmed; use local manual stop/recovery.
Preserve native recovery evidence. SIGTERM is handled, but SIGKILL,
power loss or failure to persist the receipt can leave services or
enablement partially changed. No automatic reconciliation is claimed;
a prior activation receipt blocks blind reactivation. Physical motor
safety during a failure is not established by systemd state alone.

Verify is a read-only check of the activated initial baseline, not
general release/update status: receipt, source, native prerequisites,
unit state and fresh native worker health must still match. A normal
configuration change or managed update requires a later verification
path. Both successful commands explicitly report physical_acceptance
false; reboot, actual GPIO/audio/AI/music and MQTT/HA tests are DEP-09
acceptance evidence (see DEP-T09 / DEP-06 and DEP-07), not simulated
by this command. No device command is authorized at this checkpoint.

Tests cover mocked start-before-enable ordering, read-only verification,
partial start/enable failures, stop failure reporting, stale reports,
recovery, restart detection, changed configuration, native GPIO
validation, actual native health predicate with synthetic reports and
explicit confirmation. CI pending at commit. No changes to Alice or main.
Remaining: full host/privilege/preflight review, configuration import,
safe interrupted transaction reconciliation, one-stop install, native
update/rollback, actual baseline/candidate/recovery dispatch on Pi.

## DEP-04.4a — native contract consolidation (UTR-04.1 corrective increment)

Reviewed baseline 746a88c; traceability 49061118355 and regression 49061118316
passed. Corrective work is isolated on fix/dep-04-4a-native-contracts. No
changes to application/core, billy_runtime, native service templates or
the physically tested source checkpoint.

- UTR-D01/D03: separate private .env identity/hash from policy. Before
  package preparation reuse native system_packages.onboarding_mode and
  configured_device (stdlib-only); reject private extension paths.
  In the locked candidate call native configuration.validate once and
  require the same unified/stock-fish policy plus explicit
  BLUETOOTH_AUTO_SWITCH=false. Accept native patch_env's quoted values.
  During activation use the same policy function with explicit four GPIO
  overrides and non-mock requirement. Native schema owns GPIO resolution;
  the redundant second resolve_gpio call is removed. Activation's
  candidate check still verifies the interpreter/manifest but does not
  parse the same configuration twice.
  **Boundary:** full native validation depends on dotenv in the locked
  environment, so before the first package transaction only the native
  package mode/device and private file checks run. Invalid full settings
  may leave approved package/disabled-unit preparation effects, but cannot
  publish the bootstrap or start workers. No alternate dotenv parser or
  unpinned bootstrap package installation. A separately reviewed earlier
  native validation path remains an option, not a prerequisite bypass.
- UTR-D04: phase-specific preflight. Plan retains clean-root conflict and
  minimum storage checks; prepare owns fresh/receipt-based unit and venv
  verification. Activate/verify require a prepared link and existing .env,
  and do not require installation headroom; insufficient environment-build
  space is reported as a warning (never hidden). Reuse native
  environments.MINIMUM_FREE_BYTES in canary preflight. Preliminary pass
  is not full approval; ready_for_preparation is null when unassessed and
  false when blocked. Legacy unit conflicts still block all phases.
- UTR-D06: keep the small stdlib acquisition adapter on the exact native
  operation.lock inode. Native updates.execute has no standalone lock API
  and imports dotenv; importing it before bootstrap would introduce a
  dependency. The test now holds the deployment lock and calls actual
  native execute, asserting it cannot proceed to the job. Do not switch
  to storage.transaction (different filename). Job queue race qualification
  and safe initial-install interruption reconciliation remain pending.
- UTR-D07: native updates.generation, VALIDATION_TIMEOUT and read_json
  replace local baseline generation string, timeout and report decoding.
  Keep native healthy predicate and installer-specific freshness, unit
  state, recovery and config-drift checks. Baseline-only verification
  remains intentionally restricted pending DEP-04.5/04.6.
- UTR-D08: unit names, worker order and native Bluetooth artifact path list
  come from deploy_host. Read-only inventory uses the same artifact list,
  with account name rather than home-directory basename for linger.
  Keep native helper as the only Bluetooth mutator; shared OS drift
  classification, actual host ownership and privilege review remain open.
- UTR-D09: added native patch_env roundtrip, native schema publication
  failure, native updater lock contention, phase-specific storage and
  shared inventory checks. Privileged commands, actual candidate interpreter
  execution, GPIO and host effects are still mocked in the preparation
  tests. Full cross-phase integration/native dispatch and actual Pi
  qualification are not claimed.

UTR-D02 staged data import, D05 current-runtime verification after ordinary
settings changes/managed updates, D10 interrupted install reconciliation and
remaining D09 integration/privilege coverage continue in DEP-04.5/04.6/04.7.
No live restore, service activation, upstream runtime edit, device cleanup,
main merge or release. These corrections remove competing semantics, not
necessarily net lines of code. Registry repins only changed paths after
source review; final CI is required before integration acceptance.

## DEP-04.5a — verified initial configuration and data import

DEP-04.4a PR #2 merged as fc8a6b685c823c33c29f41d970179f5852379783.
Source candidate 03f59ba passed regression 49062984804 (all four jobs)
and traceability 49062984824; the merge tree is identical to the tested
candidate. No native runtime changes. Work continues on
feature/dep-04-5-install. This is the first DEP-04.5 increment, not the
complete one-stop installation or a live recovery implementation.

Resolve UTR-D02 import ordering for a same-path clean reinstall:
1. DEP-05 separately verifies independent recovery media, reconciles host
   ownership, stops the old installation and moves it aside without deleting
   it. New checkout at the original absolute root, exact reviewed new SHA.
2. seed-config: verify the original private backup using its original
   SHA, owner and root. Exclusively create mode-0600 .env (or accept an
   identical existing private file), require Git-ignored path, no old
   state/venv/private directory and absent host units. Verify checksum and
   native package mode/device. This is staging, not full validation.
3. prepare: native package setup, full native configuration validation
   in locked candidate, and disabled units/bootstrap publication.
4. import-data: run with the prepared interpreter and both units disabled.
   Verify the exact prepared receipt, native configuration and backup;
   require the prepared .env to equal the backed-up .env. Derive allowable
   ordinary data paths from native updates.SHARED excluding state, plus
   persona.ini and explicitly classified state/last_song.json. Import only
   files that are absent and Git-ignored, or accept identical existing
   files (tracked defaults stay unchanged). Reject differing existing
   assets, links, nonignored new files and unclassified paths. Keep all
   private extension files in backup; stock-fish pilot never imports them.
   No selection, recovery, update job or environment metadata copied.
5. Explicit activation after successful import and physical review.

CLI syntax (illustrative only; not authorization to run on Alice):
```sh
python3 -B tools/deploy.py seed-config --root ROOT --user USER --revision NEW_SHA \
  --backup BACKUP_DIR --backup-revision OLD_SHA --confirm-quiescent
# existing prepare command with its independent host approval
ROOT/venv/bin/python -B tools/deploy.py import-data --root ROOT --user USER \
  --revision NEW_SHA --backup BACKUP_DIR --backup-revision OLD_SHA --confirm-quiescent
```

Import holds native operation.lock and writes private state/deployment/import.json
before checking/copying payload destinations. On failure preserve receipt,
backup and already-copied files. Same verified snapshot may retry only if
existing contents match exactly; a partial/truncated file or differing
default needs manual reconciliation (no automated deletion/overwrite).
A recorded incomplete import blocks activate. A standalone seed does not
require a later import receipt: the future install orchestrator must enforce
that sequencing for a requested backup restore. This phase does not handle
cross-root migration, edits to imported .env, differing tracked default
assets, omitted/unclassified data, general live restore, or native recovery
approval. Existing configuration is never overwritten. No additional parser,
copy engine or release state machine introduced. Backup path and source
identity must be reverified; no private values printed. Operator quiescence
remains mandatory. Actual host, interpreter and GPIO effects are mocked;
tests use real private backup verification and file copies. CI pending.
Remaining DEP-04.5: guided install, persistent phase inspection/reconciliation
and current-runtime verification. DEP-04.6: native update/rollback.

## DEP-04.5b — guided installation orchestration

DEP-04.5a PR #3 passed regression 49063907816 (four jobs) and traceability
49063907821 at 7463d2a. Merged as b8e62195ea2e15a474108183d5ce3b1f487d3353
with the same tree. The DEP-04.5b feature branch introduces the install
command, composing existing CLI phases without duplicating their logic.

The operator first completes independent host recovery backup, host
ownership/privilege review and reversible move-aside of the previous
installation (DEP-05), then obtains the exact reviewed clean checkout at
the final path. No cloning, moving, deleting, resetting or host cleanup
is performed automatically by install. Existing working Alice is not a
valid installation target without those gates.

Two invocations deliberately separate preparation from physical activation:

```sh
# Example only: replace placeholders with reviewed values, not a live instruction.
python3 -B tools/deploy.py install --root ROOT --user USER --revision NEW_SHA \
  --backup BACKUP_DIR --backup-revision OLD_SHA \
  --confirm-quiescent --confirm-host-reviewed
# Independently review wiring/pinmux, audio, idle hardware, clearance and local stop.
python3 -B tools/deploy.py install --root ROOT --user USER --revision NEW_SHA \
  --backup BACKUP_DIR --backup-revision OLD_SHA \
  --confirm-quiescent --confirm-host-reviewed --confirm-hardware-reviewed
```

For a genuinely new installation with a previously reviewed private .env,
substitute --fresh-install for both backup options. Fresh mode explicitly
opts out of application-data import, not the host review/recovery requirement.
First invocation with hardware approval is rejected. Second invocation
without it reports the recorded ready state (not a renewed health check).
Both use exact checkout and service-user identity.

Phase order: plan -> optional seed-config -> prepare -> optional import-data
-> durable ready receipt. After separate approval, reverify the same snapshot
and rerun its idempotent import before activate -> verify -> complete.
Completed invocations verify rather than start again. Post-prepare children
use root/venv/bin/python; the other phases use the invoking interpreter.
Child errors are sanitized; no raw output printed. Each phase independently
checks the same reviewed checkout and uses the existing native contracts.
No new runtime parser, package transaction or updater.

Private Git-ignored .env.deploy-install.json records mode, root, user,
new and backup source revision, snapshot fingerprint, phase and step. It
lives outside state/ to preserve the clean-root preparation invariant.
Reuse native storage.transaction for the orchestration lock
(.env.deploy-install.json.lock); the existing phase functions acquire
native operation.lock separately. This serializes install invocations,
not arbitrary external manual commands. Operator quiescence remains
mandatory. Activation checks that a recorded installation has reached
the authorized activation step, its coordinator holds the lock, and
its requested backup import receipt matches. No security boundary
against a malicious same-user process is claimed.

Caught failure preserves evidence and blocks blind reruns. A crash may
leave a preparing/activating receipt, and a failed final verify may
leave workers already active; the receipt is not proof of safe shutdown.
Inspect actual service state before any recovery. No automatic rollback
of APT, host changes or user data. Interrupted transaction reconciliation
(DEP-04.5c), general verification after normal configuration changes or
managed updates (DEP-04.5d), full cross-phase/native dispatch qualification
and DEP-05 host recovery remain open. The completed-install verify is
still the initial-baseline verifier. Reuse of completed backup-mode
install requires the verified backup to remain accessible. No physical
operation or acceptance performed.

Mock tests cover sequence, separate authorization, fresh/backup modes,
failure boundaries, changed snapshot, repeat execution, active coordinator
and import guard, child interpreter and sanitized errors. Child commands
are mocked in orchestration tests; full end-to-end installation is not
yet qualified. CI pending at commit.

## DEP-04.5c — interrupted installation inspection and reconciliation

DEP-04.5b PR #4 passed regression 49064754367 (four jobs) and traceability
49064754392 at 39bff4f. Merged as 3210d7d4dd7f3ed9f89548d5749a0ce84ba4d659
with the identical tree. Work continues on feature/dep-04-5c-reconcile.
This increment addresses UTR-D10 without modifying native runtime code.

New commands (illustrative only; not authorized for the current Alice):
```sh
python3 -B tools/deploy.py inspect-install --root ROOT --user USER --revision SHA
python3 -B tools/deploy.py reconcile-install --root ROOT --user USER --revision SHA \
  --recovery-action resume-preparation --confirm-quiescent --confirm-host-reviewed
```
Backup-mode preparation resume also requires --backup BACKUP_DIR and
--backup-revision OLD_SHA. Other recovery actions are finalize and stop.
Both commands require the exact clean reviewed checkout and service
account. Reconciliation additionally requires explicit host approval and
quiescence; no hardware approval accepted. Run on the corresponding
initial installation only, not a managed update or existing legacy root.

Inspect reads private receipts, reports recognized phase/step, observable
systemd state of expected and legacy units, lock observations and presence
of managed software state. It does not create missing locks, read or print
configuration values, start/stop services or change receipts. Lock probing
is momentary, not a consistent snapshot or proof no writer can appear.
Unknown service state is reported as unknown. Receipt identity mismatch or
unreadable evidence is a blocker, not treated as absent.

Reconcile uses the existing installation coordinator lock and checks
native operation.lock. It refuses foreign receipts and existing native
selection/job metadata. Three explicit actions:
- resume-preparation: only before activation/recovery evidence. If no
  preparation receipt, require no state/venv/private and absent reviewed
  host artifacts. If preparation completed, verify disabled services and
  reuse prepare's full receipt checks. Revalidate the exact backup and
  rerun import idempotently where requested. Return to ready with separate
  hardware approval required. Partial native host/package preparation,
  damaged files or changed configuration/defaults remain manual gates.
- finalize: only with completed activation evidence and matching import
  receipt (backup mode). Under native operation lock use existing verify
  in prepared interpreter; record complete only if runtime health passes.
  No start, enable or recovery approval. Backup files need not be present
  for this action: previously completed import receipt is the evidence.
- stop: only for an owned interrupted activation, with matching prepared
  unit hashes, verified installed files and effective service identities,
  native operation lock, no managed selection/jobs and Wi-Fi disabled.
  Allow mixed active/enabled worker states for this ownership check only.
  Reuse existing stop_and_disable (core first), require both inactive and
  disabled, verify exact service contract and record terminal stopped.
  No native recovery/activation receipt edits, no restart permitted.
  This action may be blocked by drifted or unobservable units; operator
  must use independently reviewed local manual stop/recovery in that case.

Reconciliation persists reconciling and interrupted states, retaining
existing phase receipts. A failed shutdown is never recorded as stopped.
SIGKILL/power loss can still interrupt recovery; repeat inspection and
explicit action are required. A stopped receipt does not prove physical
motor safety; no automatic restart from stopped or failed activation,
APT rollback, destructive reset, host artifact adoption, or deletion of
old installations. Full automated recovery from partial native package
effects is deliberately excluded. Orchestration/native locks coordinate
supported commands; arbitrary manual external writers and hostile
same-user activity are not covered. Finalize holds native operation lock
while running the read-only baseline verifier; resume delegates locks to
existing child phases rather than recursively acquiring them.

Tests use actual private receipts and locks with mocked host effects:
inspection no writes, resume at clean/completed preparation boundaries,
partial preparation rejection, changed backup, completed import retry,
finalize only completed activation, stop ordering, shutdown failure,
foreign unit identity, native lock contention, managed selection rejection.
Full cross-phase native dispatch and physical qualification still pending.
DEP-04.5d general runtime verification and DEP-04.6 native update/rollback
remain next; DEP-04.7 final contract/implementation acceptance. No device,
main, release or upstream native source changes. CI pending.

## DEP-04.5d — current runtime verification

DEP-04.5c PR #5 passed push regression 49065431428 and traceability
49065431421, PR regression 49065441776, traceability 49065442017 and Pi
dependency installation 49065441788 at 8e0e1cb. Merged as
829599acb7b8f7da60800390e64fb905a21600b6 with the identical tree.
Work continues on feature/dep-04-5d-runtime-verify. Addresses UTR-D05.

The default verify command now checks current runtime rather than requiring
the original configuration digest and absence of native software jobs.
Historical prepare/activate receipts remain unchanged, matched to source,
account, root, original config digest and unit definitions. Validate the
original stable bootstrap link, interpreter and locked manifest separately.
Normal settings edits and native release selection do not change those
historical records.

Read native selection/job metadata, rejecting malformed existing files,
trial selections, busy/unknown job state and busy/missing native operation
lock. Use updates.resolve/selection/generation to check the intended current
release and prevent damaged-release fallback from being misreported as
healthy current software. Verify the current schema with the selected
release's interpreter and source, via the existing isolated interpreter
probe. Native configuration.validate_bootstrap plus shared deployment pilot
policy retains the stock fish, unified onboarding, explicit GPIO overrides,
non-mock mode and disabled Bluetooth auto takeover constraints. This does not
physically requalify changed GPIO or audio settings. Native package readiness
uses the selected source. Exact effective systemd unit ownership, disabled
Wi-Fi, active/running core/web and current fresh matching healthy reports
remain mandatory; previous systemd restarts no longer by themselves fail
general verification. Native recovery must be healthy for the current
configuration revision. Current host artifact digest differences are
reported separately, not automatically repaired or silently accepted as
unchanged. Missing/unsafe artifacts remain blockers.

Recheck native selection/job/lock, current config and worker PIDs and health
before reporting success; this is a read-only observation, not an atomic
snapshot against arbitrary concurrent writers. Output is sanitized:
selected commit, baseline/managed mode, terminal native job state, config
and host artifact change flags, runtime health and physical_acceptance false.
A failed or rolled-back prior job does not prove the currently selected
runtime is unhealthy, nor does current health mean that job succeeded.
Selected commit is native recorded identity, not a fresh authenticated
archive verification. Native resolve validates the release lock marker and
interpreter; DEP-04.6 handles approved version/commit authorization and
managed update/rollback outcomes.

The explicit verify --initial-baseline option preserves the original
strict verification for initial installation completion and reconciliation
finalize. Completed-install reruns use general verification; backup-mode
reruns still require the original verified backup to be accessible.
No change to initial activation checks, no service mutations, no writes to
native recovery, selection or job metadata. General verify requires the
original reviewed bootstrap checkout, supported platform and prior
successful installation receipts, not a way to adopt a foreign install.
No device or physical qualification.

Tests exercise actual native resolve/selection/generation and healthy
predicate with synthetic release directories and reports; privileged service
checks, interpreter execution and native package effects are mocked.
Coverage includes changed configuration, prior restarts, managed release,
rollback, malformed/invalid/trial selection, active jobs, stale reports,
recovery, host drift, contention and changed state during verification.
DEP-04.6 native update/rollback CLI and DEP-04.7 full contract acceptance
remain outstanding. CI pending. No native runtime/application code modified.

## DEP-04.6 — supervised native managed update and rollback

DEP-04.5d corrected head cb93aea37cadecf74e63a6a806f85111b4bd21c4
passed push regression 49066840919, PR regression 49066846187, push/PR
traceability 49066840932/49066846216 and Pi installation 49066846230.
PR #6 merged as 0ec9c88dd27c43d947fb6a8999af24d93e268f21; GitHub
compare reports no tree differences from the tested head. The prior
x86-64 failure was an incomplete HTTP body during worker handoff, in an
upstream-identical test polling helper. A bounded IncompleteRead retry and
focused test corrected the test harness, not the production supervisor.

New commands, executed as the non-root service user from the unchanged
reviewed bootstrap checkout with its original locked interpreter:

```sh
venv/bin/python -m tools.deploy update --root "$ROOT" --user "$USER" \
  --revision "$BOOTSTRAP_SHA" --backup "$SNAPSHOT" \
  --release "$APPROVED_TAG" --target-commit "$APPROVED_SHA" \
  --confirm-host-reviewed --confirm-idle

venv/bin/python -m tools.deploy rollback --root "$ROOT" --user "$USER" \
  --revision "$BOOTSTRAP_SHA" --backup "$SNAPSHOT" \
  --target-commit "$PREVIOUS_SHA" --confirm-host-reviewed --confirm-idle

venv/bin/python -m tools.deploy update-status --root "$ROOT" --user "$USER" \
  --revision "$BOOTSTRAP_SHA" --job-id "$NATIVE_JOB_ID"
```

These are interface examples, not authorized device commands. The operator
must review independent host/SD recovery and a current private application
snapshot made with all writers quiescent, then restart the existing healthy
runtime, verify idle physical conditions, and prevent competing operators or
settings edits during the operation. Snapshot verification binds to the
bootstrap Git SHA and root, not the selected archive; the saved configuration
digest must match current settings. Freshness of all other persistent data
and the independent host/SD backup are operator gates, not established by
the snapshot manifest alone. No automatic snapshot of a running device.

Submission checks the exact original bootstrap and current native health,
supported platform, fork origin and configured repository, native release
channel, tag's peeled SHA or previous release record, backup and unchanged
selection/job/configuration. Rollback resolves the actual previous native
record and probes its schema with its own interpreter. No latest selection,
new release creation, direct selection edits, implicit package repair,
reinstall or competing updater. Submit through updates.queue, native
systemd-run dispatch and native operation lock.

A narrowly scoped native change adds optional approved commit, selection,
prior job and configuration digest constraints to queue. Native web callers
without these options remain compatible. Compare the prior job/selection
under the native queue transaction; retain approved commit/selection/digest
in the job and recheck selection/config before preparation and activation.
For update, reject remote advertised tag mismatch before fetch, retain native
fetch comparison, and recheck candidate identity before selection. For
baseline rollback verify actual bootstrap HEAD and clean tracked tree.
Native rollback and automatic failed probation recovery remain unchanged.
Capture the submitted job ID under the queue transaction rather than returning
another concurrent caller's job. No changes to selection/recovery schema,
archive format, supervisor, package or environment implementation.

Submission exit 0 means only accepted dispatch/queue, not successful
installation. Native dispatch timeout can leave an accepted queued job.
Read update-status with the exact returned job ID; exit 2 means pending,
1 means failed/rolled_back/verification blocked or identity mismatch,
0 means native complete, correct candidate and selected commit, current
healthy runtime and configuration matching approval. Current runtime
health is separate from historical job outcome. Status refuses superseded
job IDs; native only retains the latest job, so retain sanitized output
externally if evidence is required. No alternate job database. A terminal
record with uncertain current health is not accepted. Physical acceptance
is always false in these reports. Native message text is not printed.

The approval checks narrow supported queue races, not an atomic transaction
against arbitrary writers, hostile same-user processes or settings changes
during probation. Native package/shared-data effects before activation are
not rolled back. If state or config changes after preparation, refuse the
switch; prepared/native host effects may remain. Native job status and
archived commit fields are recorded identity, not cryptographic source
attestation. No new host privilege grant, no device mutation from CI.
Actual systemd dispatch, power interruption, data preservation/restore,
motor safety and both hardware variants remain physical V&V. Full
cross-phase integration tests and CLI documentation review remain DEP-04.7.
CI pending for this feature branch.

## DEP-04.7 — lifecycle and interface acceptance candidate

DEP-04.6 PR #7 exact head a7253bde73e63ed7533a3ca813beb51a22868a39
passed push regression 49067921070, PR regression 49067934391, push/PR
traceability 49067921057/49067934397 and Pi installation 49067934377
(all 11 jobs). Merged as 5f0658aa76e09d108378c229a4e2b92f6d57e2f3
with zero tree differences from the tested head.

New test_deploy_lifecycle.py connects the actual install coordinator to
actual preparation, import, activation, strict and general verification,
backup/staging, native managed submission, execute and job verification.
Parameterized fresh and backup-based installs with both explicit GPIO
profiles. Real private filesystem operations, manifests, receipts,
locking, native configuration parser, rendered native templates,
effective service-contract checks, native shared-data linking, selection,
recovery state and health predicates. Simulated clock advances probation
without real delays. Assert separate hardware approval, no service
mutation before ready, no repeated activation on rerun, unchanged
bootstrap symlink and historical receipts, configuration and profile
preservation, successful update/rollback and healthy automatic fallback
reported as failed update. OS/account preflight, subprocess/interpreter
execution, host ownership/registration, system packages, archive/environment
construction, actual worker behavior and physical effects are synthetic.
The existing native archive and real process handoff regressions remain
separate evidence; do not equate simulated integration with real Pi dispatch.
CI results pending.

DEPLOYMENT_RUNBOOK.md consolidates the operator-facing interface and
phase gates, explicitly replaces legacy upstream setup as the pilot path,
and links from README. No change to application or deployment code in
this increment. No automatic cleanup, live restore, unattended release,
host privilege qualification or device actions. DEP-05 independent host
and SD recovery inventory, DEP-06 clean application install, DEP-07 real
configuration restore and update/rollback, DEP-08 second hardware and
DEP-09 owner release decision remain open. DEP-T01/T03 host-dependent
checks, T04/T05 actual Trixie environment/service/privilege effects,
T06/T07 actual restart/interruption, T08 actual managed release/restore,
and T09/T10 physical acceptance are not closed by synthetic tests.


## DEP-06 physical pilot corrective candidate

Alice's original installation was retained and the reviewed bootstrap
e6e4cf94262d52f7042f0b1a0223efe95afd0e66 installed in the canonical
root on 2026-12-13. Owner accepted reduced recovery scope: private
targeted host/application backups and reversible old root, rather than
a full SD image; this is not full-media recovery qualification.

D-DEP-001 (confirmed): plan passed on a mode-0775 checkout; initial
coordinator rejected root, and migration rejected four existing
directories and four tracked files with group-write permission.
Removing only the affected write bits and using native reconciliation
returned ready/activation_required=true/physical_acceptance=false.
Plan now checks root and tracked path ownership/modes before preparation;
runbook specifies umask 022 before cloning. No automatic chmod.

D-DEP-002 (confirmed): generic CLI errors obscured actionable validation
failures. Fixed allowlisted diagnostic codes and phase propagation do not
echo arbitrary child output or exception messages.

D-DEP-003 (probable): native preparation recorded prepared, but parent
recorded interrupted at prepare; native package/venv progress can pollute
the stdout parsed as JSON. Original child output was not captured.
Route preparation Python and inherited subprocess progress to stderr;
keep strict JSON on stdout and explicitly classify invalid responses.
Tests exercise a real Git clone with umask 002, subprocess stdout/stderr,
and diagnostic allowlisting. CI and clean physical retest pending.

Alice remains on its original prepared commit with existing receipts
intact; do not change its bootstrap SHA or edit receipts to adopt this
candidate. Reconciliation reached the activation approval gate; no
activation, physical function, release or full recovery acceptance implied.


## DEP-07 prerequisite: D-DEP-004 configuration activation

DEP-06 observed healthy core and stale/unhealthy Webconfig after an ordinary
settings save and core-only restart. Source audit at installed
`e6e4cf94262d52f7042f0b1a0223efe95afd0e66` and integration
`1efe2527bd470941889d9965b60b4580bb53e522` confirms the mechanism:

- The web supervisor retains immutable configuration bytes for its worker and
  reports the corresponding revision/effective digest. Its HTTP probe requires
  the worker's reported revision to match those launch bytes.
- The settings save route persists validated configuration and reloads the
  Webconfig environment; normal settings-form activation requests
  `/restart-billy`, formerly a core-only restart.
- The restarted core loads the new bytes, while Webconfig's supervisor remains
  on the old snapshot. HTTP 200 alone is not sufficient for native health or
  known-good promotion. Restarting the web service resolved the observed
  mismatch; exact physical retest of the correction is still required.

The release-owned normal Webconfig app now retains the startup revision before
application imports. On an explicit `/restart-billy` request in managed web
mode, compare the exact current .env bytes with that immutable revision.
Changed bytes use the existing two-service restart routine; unchanged bytes
keep the core-only behavior. Unreadable configuration or missing startup
identity returns 503 without queueing either restart. Standalone behavior and
the existing full Restart path are retained. The ordinary settings form
checks the request result and reports the requested scope, not completed
activation.

No automatic restart from a settings write, no new privileged command,
no fabricated health, no change to supervisor/update/recovery predicates,
no modification of the immutable bootstrap and no receipt edit. Native
systemd restart dispatch and its existing duplicate-request behavior are
unchanged. Explicit core-only systemctl operations and external edits that
never request application activation can still leave pending configuration;
use the full Restart action to converge both services when idle. A port
change requires reconnecting to the configured port as before. Concurrent
external writers are not isolated by this change. A restart request is not
a successful health check or proof that either systemd job finished.

Regression coverage: exact byte revision, reload/no reload, unchanged
settings, missing configuration/startup identity, standalone mode, native
two-unit dispatch and lock. After CI review, qualify on a supervised test
installation using the native updater and existing explicit hardware and
recovery gates: record both worker identities, save a reversible validated
setting, request activation, check both actual workers and current revision/
effective digest, wait through native health probation and verify known-good
promotion; revert setting and repeat. Test no-op core-only restart, port
change, invalid settings and failed restart/recovery separately. Do not
expose .env contents. Do not modify Alice's bootstrap to install this fix.
D-DEP-005 and D-B12-002 remain separate. CI and physical qualification pending.

Review refinement: compare saved bytes with both the immutable launch revision
and the worker's current applied revision. A disk-only revert after a hot
reload, or a missing applied revision with a known launch identity, must
also request both services. Regression coverage includes both cases.


## DEP-07 prerequisite: D-DEP-005 persistent news registry

PR #11 merged D-DEP-004 as 2ced78fde60c085a20a67acf10f282e236d64e39
after 10/10 applicable push and PR CI jobs passed at
447ef35c82ec8d5c9bbd26e6f24b7b141f912757. Physical V&V remains open.

DEP-06 observed untracked root news_sources.json after native application
operation. The installer correctly refused a dirty checkout; a local Git
exclude was used on Alice. Source audit confirms core.news_manager writes
the registry under config.ROOT_DIR, which already equals INSTALL_ROOT even
for a selected managed release. It is device data, not release code.

This correction classifies only /news_sources.json in the repository ignore
rules, and the exact regular file news_sources.json in the private snapshot
and initial import allowlists. No other untracked files are exempted. A
missing optional registry is valid; old snapshots remain readable. The
snapshot copies exact bytes with existing integrity/ownership/private-mode
checks. Import never overwrites conflicting data; no blanket state import,
automatic migration, or change to the snapshot format is introduced.

The native managed updater already preserves the installation root. No
change to its shared-directory list, selection, bootstrap, health predicate,
or rollback logic is needed. Tests use actual news_manager load/save and
a disposable Git repository, backup/restore and conflict checks, plus
existing native candidate preparation and rollback fixtures.

Alice's fixed older bootstrap still lacks these repository ignore and
snapshot allowlist changes. Preserve its current local Git exclusion;
do not edit the tracked .gitignore, receipts, or bootstrap SHA on Alice.
A snapshot produced by older deployment tools does not capture this registry.
Preserve any existing custom registry independently in the private backup
before DEP-07; do not paste its contents or feed URLs into Git/logs. A new
snapshot containing this file must be verified/imported with the matching
new tools, not assumed backward compatible with an older verifier. The
existing bootstrapped tool identity must be honored. Future bootstrap
migration and physical recovery are separately authorized.

CI pending. No device mutation, main merge, tag, or release. Physical
acceptance: exercise news registry creation/edit and clean Git status,
confirm known-good data preserved before/after approved managed update and
rollback, and verify the new tool's snapshot/import contract on an
appropriate clean test installation. D-DEP-004 physical acceptance remains
open and may be tested in the same supervised lifecycle.
