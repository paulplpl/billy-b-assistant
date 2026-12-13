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
