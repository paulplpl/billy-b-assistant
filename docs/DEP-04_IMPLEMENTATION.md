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
