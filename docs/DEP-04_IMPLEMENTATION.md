# DEP-04.1 — read-only deployment planning

Implementation increment, not DEP-04 completion. Based on DEP-03 at b686310.
The operator-facing entry point is tools/deploy.py. Only the plan subcommand
is implemented. It deliberately cannot prepare, activate, restore, update,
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
