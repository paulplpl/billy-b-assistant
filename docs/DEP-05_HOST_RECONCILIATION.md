# DEP-05 — preserve and reconcile the working canary

Status: OPEN; read-only collection tooling candidate, not a cleanup approval.
DEP-04.7 candidate 0b4e580fe3a45999c39b3576ab863bd12442a847
passed push regression 49068445272, traceability 49068445222, PR
regression 49068455430, traceability 49068455376 and Pi installation
49068455398 (11 jobs); PR #8 merged as
805b8cc99282402b53c4014c068727c6fbfa8d3c with zero tree differences.
DEP-04 implementation is accepted in CI only. Main, release tags and
physical devices are unchanged.

## DEP-05a — read-only inventory, while Alice remains operational

Use the reviewed tools/dep05_host_audit.py from a separate checkout of
the fork at an explicitly verified full SHA. Do not change the live
checkout to obtain the tool. Run as the existing service user, never
sudo. Use a new private evidence directory outside all Git checkouts.
Example for Alice, after this tooling candidate passes CI and review:

```sh
ROOT=/home/pi/billy-canary
TOOL=/path/to/separate-reviewed-checkout/tools/dep05_host_audit.py
umask 077
EVIDENCE=$(mktemp -d "$HOME/dep05-audit.XXXXXXXX")
python3 -B "$TOOL" --root "$ROOT" --user pi > "$EVIDENCE/host-inventory.json"
```

Check command status and review the private JSON locally. Exit zero
means collection succeeded, not that the host is safe, complete or
clean. Record missing observations and resolve them locally. The
collector uses bounded metadata walks, does not intentionally follow
symlinks, and does not dump .env, systemd Environment/ExecStart,
credentials, logs, network names or raw sudo policy. It does not provide
atomic filesystem snapshots or defend against concurrent malicious path
replacement. Names, paths, mounts, software versions and device data are
still private. Keep the entire report out of Git and public CI. Share
only sanitized findings.

It records candidate native/legacy/shared paths from deploy.host_manifest,
system/user service files and timers, effective nonsecret properties,
linger, installed/manual package lists, block-device layout, source
identity (no raw remote URL or dirty filenames), top-level application
metadata and explicit enumeration gaps. Non-root permission limits,
unsupported commands and entry limits remain review items. It neither
checks effective sudo privileges nor proves package ownership, contents,
network recovery, data completeness, or hardware calibration.

### Required local follow-up

For each discovered nonstandard artifact, inspect its actual contents
privately and compare with exact reviewed native templates, matching OS
package defaults and prior test evidence. Use read-only commands as
appropriate (systemctl show/cat, systemctl --user, dpkg-query -S,
dpkg -V for identified packages, apt-cache policy, sudo -l, getcap).
Do not send raw output if it contains environment values, command-line
credentials, network identifiers, MAC addresses, paths or personal data.
A privileged inspection must be separately approved and read-only.
Do not run package repair, daemon reload, enable/disable, network changes
or delete commands during this audit.

Review these domains explicitly:
- System and user units, drop-ins, enablement links, scheduled jobs,
  lingering sessions, prior root paths, actual worker launchers.
- Sudoers, D-Bus and BlueZ policy, PipeWire/WirePlumber, native Bluetooth
  helper (including root-owned operations on a user-writable checkout).
- NM profiles, netplan, hotspot/DNS and rollback artifacts, SSH access,
  independent console/recovery access, D-WIFI-001 credential exposure.
- Audio/ALSA state, USB audio device calibration, udev, modules, boot
  overlays/pinmux and executable capabilities.
- APT sources/pins, package ownership, conffile changes, manual packages,
  journald configuration and prior diagnostics.
- All application data, private extensions, unclassified state,
  old environment/release/recovery metadata and previous roots.

Use one disposition row per nonstandard item (not merely directory):
| Path/item | Purpose and provenance | Owner/mode, prior service state | Package/default comparison | Classification | Backup/rollback evidence | Proposed disposition | Verification |
|---|---|---|---|---|---|---|---|
| TBD locally | | | | unknown | | hold | |

Classes: installer-managed, test-only, obsolete legacy, device/OS
prerequisite, unknown. These are provisional until proven locally.
Preserve working NM profiles, SSH access, actual GPIO/audio calibration,
private data and native Bluetooth prerequisites. Do not remove unrelated
packages, privileges or configuration merely because nondefault.
Do not purge journal evidence.

## DEP-05b — independently recoverable host/SD backup

Before authorizing any cleanup, identify the actual boot and root devices,
capacity and independent destination. Do not infer an mmcblk device name.
Prefer an offline full SD image or verified bootable spare made with
the original system safely shut down, using operator-approved imaging
tools. Do not image a changing mounted filesystem as if consistent.
Do not supply or execute a destructive write command until source and
destination have been identified and separately confirmed. Keep original
media intact. Verify image size/readability and SHA-256 on independent
storage; preserve partition layout and boot files. Protect credentials
and private data at rest. A digest alone is not a recovery test.

For boot verification, use a spare copy with original media safely
retained. Obtain specific approval for downtime, ensure safe physical
motor conditions and avoid duplicate device identities on the network.
Confirm boot, local access, SSH/network recovery, data availability,
and prior working configuration; record observations. Alternatively
document a proven independent restoration procedure and explicitly
review any untested recovery steps. No new image, reboot or restore is
performed by the audit collector.

Record privately: source device and partitions, backup location/media,
creation time, method, image size/hash, verification, recovery test
outcome, limitations, operator approval. A backup on the same SD card
is not independent. Preserve the working system until recovery evidence
is accepted.

## DEP-05c — quiescent application snapshot and staging check

Only after approved independent recovery and local audit: arrange
supervised idle, stop/disable only identified writers under a separately
reviewed plan, including relevant user services/timers and foreground
processes. Confirm actual stopped state and no competing writers.
Use the accepted DEP-04 tool from the separately reviewed checkout.
Follow DEPLOYMENT_RUNBOOK section 2 with the actual original HEAD,
canonical original root, fresh private snapshot and staging paths.
Verify backup manifest and stage round trip. Preserve unclassified
data and native metadata independently; do not import old state/software,
recovery, venv or private device code blindly. Never paste raw snapshot
or journal files into chat/Git. No live restore is implied.

## DEP-05d — owner-reviewed reconciliation and handoff

Review the completed per-artifact disposition table and recovery proof.
Obtain explicit approval of exact stop/disable, quarantine and reversible
move-aside steps, including rollback procedure. Do not delete the working
root or automatically overwrite existing unit files. Preserve device
prerequisites and unrelated host artifacts. Resolve unknown ownership
before mutation. Verify the existing application is quiescent, conflicting
unit namespace is clear, native prerequisites are understood and the
original root/recovery copy remains recoverable. Only then request
DEP-06 clean application installation authorization.

Gate record (initial state):
| Gate | Status |
|---|---|
| Accepted DEP-04 implementation | PASS (CI only) |
| DEP-05a inventory collector CI | pending |
| Actual Alice inventory and ownership review | not collected |
| Independent host/SD recovery verification | not established |
| Quiescent application backup and staged restore | not performed |
| Exact cleanup/rollback plan and owner approval | pending |
| DEP-06 authorization | BLOCKED |

No physical action or cleanup authorized by this document. Review
DEP-03, DEPLOYMENT_RUNBOOK and CANARY_TEST_PLAN for pilot limitations.
