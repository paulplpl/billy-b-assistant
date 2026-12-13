# DEP-02 — Device-side deployment reuse audit

Status: source audit complete for the listed interfaces; design and implementation
pending. Reviewed integration source at 4324e0ccc47d810b4e2393b3a94d6662a7656d4c (runtime unchanged
from tested candidate 4a51cd229daaaa257d7a5825dc59d33bc90721bf).
No device commands or runtime tests performed by this audit.

## Reuse matrix

| Component | Existing interface | Disposition |
|---|---|---|
| Preflight | tools/canary_preflight.py | Reuse read-only assess; extend for install ownership, conflicting units, backup capacity, exact interpreter and permission checks. |
| System packages | dependencies/system-packages.json; billy_runtime/system_packages.py check/ensure | Reuse manifest and guarded APT transaction, receipt and operation lock; establish explicit Bluetooth integration disposition. |
| Python | billy_runtime/environments.py prepare | Reuse hash-locked Python 3.13 preparation, probes, inventory and completion marker. Prepare at final path, never relocate a built venv. |
| Services | setup/system/billy.service, billy-webconfig.service; main.py, webconfig/server.py | Render templates for reviewed root/user; maintain stable launcher contract and real-time limits. Install disabled before explicit activation. |
| Config | billy_runtime/configuration.py validate/save_env/patch_env; recovery.py | Reuse transactional configuration and recovery/probation; no silent approval or copying live recovery state over new deployment metadata. |
| Update | billy_runtime/updates.py queue/dispatch/execute | Reuse native job and archive/selection/health/rollback mechanisms. No second updater. |
| Release identity | billy_runtime/release_repository.py, release_policy.py | Reuse fork origin verification, remote tag resolution and channel policy; qualify actual release discovery and tag/commit matching. |
| Wi-Fi | setup/wifi_check.sh and service templates, native NetworkManager | Preserve existing persistent profiles; register appropriate unified service, keep automatic check disabled in pilot. Explicit controlled onboarding only. |
| CI | tests/deployment/; tests/deployment/install-container.sh | Extend existing tests with mocked root/command boundaries, no live service, network or hardware changes. Container helper is not a device installer. |

## Findings requiring DEP-03 decisions

1. **Stable bootstrap interpreter is mandatory.** In updates.py resolve
   (lines 73–112), baseline uses root/venv/bin/python; dispatch (230–264)
   launches the native update job with that same path. supervisor.py launch
   (55–115) uses its own interpreter for baseline/recovery and candidate
   interpreter for selected releases. Direct locked service references on
   the tested canary do not by themselves prove this compatibility path
   exists. Propose a stable root/venv directory link to a validated immutable
   bootstrap environment built at its final path; do not link only the Python
   binary or retarget bootstrap on each update. Verify sys.prefix, lock
   manifest, complete marker, baseline, candidate switch and recovery. Do not
   replace an unknown pre-existing venv. Keep root launchers independent of
   selected release; no manual edits to selection.json.
2. **Legacy installer unsuitable as-is.** setup/system/install.sh copies and
   enables/restarts all service templates, installs hostapd/dnsmasq/NM/iw and
   writes hostapd settings. README still includes upstream clone, unconstrained
   pip and legacy system/ALSA examples. Neither is the deployment entry point
   for this fork. Do not execute these on the active network. Render and
   validate only approved units; inspect conflicting prior units/drop-ins.
3. **Package transaction currently couples Bluetooth setup to baseline.**
   system_packages.requirements (350–363) includes all four groups; check
   reports Bluetooth setup required; ensure (706–864) calls configure_bluetooth
   even with no missing packages if configuration needed. The helper requires
   registered billy.service for service user and sudo -n, changes BlueZ,
   WirePlumber, D-Bus policy, linger and real-time drop-in; deletes obsolete
   Bluetooth unit/grant. Excluding Bluetooth user functionality does not mean
   the installer is side-effect free. DEP-03 must explicitly decide whether to
   preserve native prerequisite setup with operator approval or implement a
   consistently tested opt-out in check/ensure/manifest, not silently skip it
   in a wrapper. No Bluetooth transport qualification claimed.
4. **Permissions and host prerequisites.** Native updater uses sudo -n
   systemd-run and service operations; package installer and network paths
   also require privileges. Run application and preparation as non-root
   service user, check exact privileged commands and document least-privilege
   policy; do not grant blanket NOPASSWD automatically. Validate OS Trixie
   ARM64, Python 3.13, disk/boot backup, audio/GPIO access, port and current
   networking. Existing manifest permits historical Bookworm; pilot must
   enforce narrower approved baseline.
5. **Clean install is not an OS reset.** Preserve recoverable existing
   installation and private data before moving it aside. Need fresh root,
   new locked environment, new service definitions and explicit validated
   configuration import. Native shared paths include profiles, personas,
   knowledge, custom_songs, models, wakewords, state and custom/history
   sounds (updates.py SHARED). Inventory additional local private data and
   persona.ini; classify state: application data vs old absolute environment,
   selection, job and runtime metadata. Do not blindly copy all state or
   lose user content. Preserve OS/network profiles and mixer calibration.
6. **Health and rollback.** Native updater verifies fork origin and remote
   tag commit, archives source, checks deployment protocol and Bluetooth
   asset compatibility, runs package transaction and builds isolated env.
   It switches software selection and waits for both fresh worker reports,
   identical applied/effective config revision and 30-second health window
   (180-second timeout); rollback selects prior record or bootstrap.
   Application rollback does not reverse OS package or shared-data changes.
   Keep private backup and separate tested config/data restore; user approves
   activation while idle. Actual managed update/rollback still untested on Pi.
7. **Release gating.** Repository/channel helpers exist; do not equate that
   with a qualified release. Use exact reviewed SHA for clean canary bootstrap,
   then approved immutable tag(s) for native update test. No tags or releases
   published by this audit. Detached-SHA version display warning remains
   to be handled; branch protection and secret-history audit pending.

## Next: DEP-03

Proposed operator entry point (name/interface not approved yet): plan,
prepare, activate and verify clean application bootstrap; backup/restore
workflow; update/rollback delegated to native mechanisms. Plan must be
read-only, no privilege expansion or implicit networking changes; require
explicit operator confirmation before mutation or motor enable.
Define transaction ordering, resumability, ownership/conflicts, backup
manifest and test matrix. Test repeated execution and failure before/after
activation using synthetic fixtures, then clean-install Hardware B and
exercise native update/rollback before Hardware A. No deletion of current
working canary authorized until reviewed implementation and recovery copy.
