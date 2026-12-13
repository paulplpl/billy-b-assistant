# UTR — upstream traceability and divergence review

Status: inventory and initial source review completed; minimization, owner
acceptance and CI enforcement qualification remain open. No application behavior,
hardware settings, upstream history or release tags changed in this review.
DEP-04.5 is paused for UTR. DEP-04.4 regression run 49056969234 (all four jobs)
and Pi installation run 49056969225 passed on 559e9f8.

## Immutable comparison baselines (UTR-01)

- Upstream repository: Thokoop/billy-b-assistant.
- Integrated upstream v2.9.0: 47a30169a542b4c8795c81ce7d588a5af4239d85.
- Historical main: 26ca76f3c4b627ce3b4311c3de72481d86b66af9.
- Historical common ancestor: db140808114e92fdb8481d481130a008f0f6da0c.
- INT-02 merge: 71e738b4ea8b25c5713b44aa82d930d2825da37c.
- Last physically tested candidate: 4a51cd229daaaa257d7a5825dc59d33bc90721bf.
- UTR snapshot: 559e9f80779a0972dc4871b758d8742393940292.

GitHub compare identifies the exact upstream SHA as merge base (64 ahead,
0 behind). INT-02 records the two-parent merge and the upstream path-level
resolution. The connector's commit metadata does not expose parent IDs;
the ancestry comparison independently verifies reachability, not parent order.
PR #1 against historical main reports 414 files, 182 commits, +96117/-12027.
Against the upstream snapshot GitHub compare reports 72 paths (46 additions,
26 modifications), +6325/-292. Against the physically tested candidate it
reports 16 paths (13 additions, 3 documentation modifications), +3049/-0.
These are API-reported snapshot counts; the CI checker recomputes actual Git
tree differences locally. The 300-file cap affects the historical-main
compare, not the 72-path inventory. Do not compare against moving upstream
main to infer intentional fork divergence. No current upstream release
discovery or complete new-upstream merge has been done here.

Review links:
- https://github.com/paulplpl/billy-b-assistant/compare/47a30169a542b4c8795c81ce7d588a5af4239d85...559e9f80779a0972dc4871b758d8742393940292
- https://github.com/paulplpl/billy-b-assistant/compare/4a51cd229daaaa257d7a5825dc59d33bc90721bf...559e9f80779a0972dc4871b758d8742393940292

## UTR-02/03 — registry

docs/upstream-traceability.json lists every reported divergent path with
its requirement group(s), exact reviewed commit and expected change status.
Group records contain known origin commits, evidence paths and disposition.
All 72 paths are classified, including tests and documentation; five new
UTR governance files are explicitly registered. Known commits are anchors,
not an exhaustive per-hunk history. Empty origin lists and the test-only
SAY anchor are intentional gaps to resolve; do not invent originating SHAs.
A group reference and matching tree entry do not establish owner approval,
correctness or physical acceptance.

## UTR-04 — high-divergence review

| Area | Reviewed functions / interfaces | Disposition and retirement criterion |
|---|---|---|
| GPIO | resolve_gpio; core config and movement pin initialization | Keep early collision validation and existing profiles. Submit general override support upstream; retire equivalent patch after both hardware profile tests pass. |
| Audio | render_external_pcm; playback worker mixed_song/external_pcm/announcement branches; MotionSession; _load_song_playback_metadata | Mixed feature hooks and several independent fixes share audio.py. Keep tested local playback. Separate metadata fix from UAME and announcement ownership in future scoped patches; do not refactor merely to reduce line count. |
| Metadata | former nested load_metadata, now _load_song_playback_metadata; default BPM and validation | General upstream fix candidate. D-B05-002 recognition still monitored. Compare malformed metadata, valid stems, missing metadata and mixed files. |
| Peer ownership | bluetooth/mode.py claim and request_peer_playback; SharedEndpoints; PlaybackPermit; discard_external | Native claim extended, not replaced. Real BT/Sendspin play-event adapters not wired. Review whether premature peer-specific changes can be deferred; do not remove working teardown protection. |
| SAY | say.py literal/interactive dispatch; button begin/finish_literal_announcement and request_session_start; MQTT admission | High-risk review. D-B12-002 open; D-B12-003 mitigated; D-B12-004 open. Preserve known tested behavior; investigate simpler native session ownership and independently test late cleanup, calls, cancellation and song interruption. |
| MQTT | configuration readiness, username_pw_set, invalid password-only guard | Small upstream bug fix candidate; anonymous broker test passed, authenticated retest open. |
| Release | release_repository, updates queue/fetch, web discovery | Preserve native archive, selection, health and rollback. Keep fork identity, consider generic upstream configuration; retire overlapping code only after tag/cache and actual rollback tests. |
| Runtime | environments.lock_profile, system-packages manifest, CI | Keep approved Python 3.13 and optional FFmpeg policy; reconsider only with owner decision. |
| Deployment | tools/deploy*; native package ensure, environments.prepare, recovery, updates.healthy | New standalone orchestration, no post-canary native runtime edits. Review duplication of backup/shared-path classification, configuration validation, locking, health and service registration before DEP-04.5. Native APIs remain authoritative. |

Source checks: supervisor.py and setup/system/install.sh blobs identical
to integrated upstream. Ordered matching lines (not semantic equivalence):
audio.py 1191/1341, button.py 1081/1084, say.py 73/138 (split on newline,
including trailing empty line). The largest audio change moves and modifies
the metadata loader (old nested function to module-level helper). SAY is
the largest proportional rewrite among these reviewed files. No code
refactor authorized by UTR inventory. Full per-function/hunk attribution,
minimal alternative design, upstream current-version comparison and
equivalence testing remain open. Record any refactor as a new candidate
and repeat affected physical V&V; never rewrite validated history.

## UTR-05/06 — ongoing review gate

Run from a full Git checkout:
```sh
python3 tools/check_upstream_traceability.py
python3 -m unittest discover -s tests/deployment -p test_upstream_traceability.py
```

The checker uses the committed registry and HEAD, verifies full immutable
ancestor SHAs, computes exact path differences with rename detection off,
checks coverage and status, and compares each path's Git tree entry (mode,
type, object ID, path) to its reviewed commit. This catches same-size edits
and changes to already registered files, not just new paths. Stale entries
also fail: investigate upstream adoption, deletion or reversion. Exact
current line statistics are printed for review, not treated as arbitrary
line-count budgets. Five fixed UTR governance paths are self-reference
exceptions; only added paths with group UTR may use a null review_ref.
Changes to the checker, workflow, register and baseline require independent
owner review; this is not a tamper-proof enforcement mechanism.

For a new patch: implement in a scoped branch; test; commit; review the
actual diff against upstream and prior candidate; update affected registry
rows to the reviewed full commit (which must be an ancestor), groups,
origin and evidence; commit registry and rerun CI. Do not simply repin
every row to HEAD to make the gate green. A new upstream integration first
requires explicit baseline decision, conflict review, rerun of complete
inventory and retirement analysis. Preserve upstream ancestry with real
merge commits. Never force push or squash integration. No new automatic
upstream-sync workflow is implemented here. Separate daily upstream
monitoring/merge rehearsal and branch protection are still required.

The read-only workflow runs on push, pull_request and manual dispatch with
full history, no persisted checkout credentials, no device or deployment
access. Existing regression/installation jobs are unchanged. Required
status protection must be configured by owner after testing; PR authors can
edit the workflow/register, so independent review is mandatory. No claim
of branch protection or semantic compatibility from a green check.

## UTR-07 — PR and upstream candidates

Update draft PR #1 scope while retaining historical description and evidence.
No base change, merge, squash, release or external upstream submission.
Candidates in order: anonymous MQTT support, song metadata validation,
GPIO overrides; review smaller SAY fix separately. D-WIFI-001 plaintext
PSK exposure remains a high-priority separate security defect, not an
implemented fix. Coordinate disclosure responsibly before submitting.
UAME/mixed-only songs are optional enhancement candidates, peer play is
unfinished, Sendspin receive-only. Keep per-device configuration private.
No upstream issue or PR created.

## Gate status and next steps

UTR-01 baseline confirmed; UTR-02 inventory classified; UTR-03 group mapping
initial, exact per-hunk provenance gaps open; UTR-04 focused findings recorded,
minimization/equivalence review open; UTR-05 register implemented; UTR-06
checker/workflow/tests implemented pending actual CI; UTR-07 PR metadata
update separate. DEP-04.5 remains deferred pending owner review of UTR
findings. No change to Alice, main, or release tags. CI pass does not close
physical acceptance, full secret audit, release/rollback or host audit.

## UTR-04.1 — deployment minimization and contract review (December 12, 2026)

Reviewed immutable candidate 92dc3515bd9b84530fc8e4dcff769284c96c274d.
Traceability run 49058380709 and regression run 49058380583 passed.
Read DEP-03, deploy CLI/backup/prepare/host/activate modules and native
configuration/schema, paths, storage, updates, environments, system_packages,
canary preflight, Bluetooth helper, service templates and gitignore.
Five deployment modules contain 1306 lines (newline-count convention);
do not set an arbitrary LOC reduction target. No application or deployment
code changed in this review. Findings below are source-level, not observed
Pi failures; reproducing them with native fixtures is required.

### Reuse decisions

- Keep native system_packages.ensure/check, environments.prepare, storage.atomic_write,
  updates.healthy, supervisor and Recovery. No second APT, pip, release selector,
  recovery database or update/rollback implementation. Native updates.queue
  remains the DEP-04.6 boundary.
- Keep independent verified private backup: native shared release linking and
  recovery .env copies do not constitute an independent application/host backup.
  Keep exclusive creation, integrity and privacy checks. Do not weaken them
  solely for shorter code.
- Keep non-activating native unit template registration: legacy install.sh
  enables/starts units and changes host/network configuration. Keep exact
  ownership, no overwrite and explicit activation. Retain legacy upstream file
  for ancestry but retire its operator instructions after replacement is tested.
- Keep bootstrap directory link/prefix validation. Native updates.resolve
  validates candidate release layout, not the initial baseline bootstrap;
  do not fake a release record to reuse it. Reuse native lock/profile format.
- Keep deployment-specific receipt for initial installation and recovery;
  native software job state is authoritative for managed updates only.

### Findings and required disposition

| ID | Severity | Finding / exact interface | Proposed action |
|---|---|---|---|
| UTR-D01 | High | deploy_prepare.private_config uses literal unquoted assignments. Native configuration.patch_env writes single-quoted values. Native system_packages.onboarding_mode accepts quotes. Valid native configuration can therefore be rejected by prepare, activate and verify. | Separate file identity/privacy/hash checks from policy validation. Use native configuration.validate in locked interpreter, native package mode/device helpers before package setup. Establish a minimal trusted pre-bootstrap validation path; do not add a second dotenv grammar or unconstrained pip install. Test native save/patch roundtrip including quotes and duplicate keys. |
| UTR-D02 | High | deploy_backup.DATA stages state/last_song.json; first prepare rejects any state directory and private_config rejects any private directory, although private is in the backup allowlist. Native updates.SHARED includes all state; copying it wholesale would import stale selection, jobs, recovery and env paths. | Keep backup external; classify import separately. Import validated .env and approved data at defined phase; defer allowed state entries until fresh runtime metadata exists. Preserve unsupported private extensions in backup without importing them into stock-fish pilot. Derive shared path coverage from native SHARED plus explicit exceptions; handle tracked wakeword/default files without overwriting source. |
| UTR-D03 | Medium | Native configuration_schema.validate_values already calls resolve_gpio; deploy_activate.native_configuration calls it again. validate_prepared also launches native validation through validate_candidate, then validates in current interpreter. | One native full validation per phase, plus explicit pilot policy (four pins, non-mock, stock fish) and operator physical approval. Keep validation before activation and check exact config digest after. No duplicate GPIO parser. |
| UTR-D04 | High | deploy.py.collect uses first-install gates for prepare, activate and verify, including 3 GiB free-space threshold, absent units and venv. Callers exempt some BLOCK checks by name; verify still inherits install-only space requirements. ready_for_preparation is hard-coded false even when preliminary checks pass. | Separate common immutable identity checks from phase-specific plan/prepare/activate/verify gates. Use native MINIMUM_FREE_BYTES for environment creation, add backup/package headroom as applicable. Do not treat low remaining space alone as proof workers are unhealthy. Distinguish blocked, not assessed, ready and runtime-health results. |
| UTR-D05 | High | activate/verify validate_prepared bind the current config hash and native host fingerprints permanently to prepare.json; baseline_only rejects any selection/job file; activate rejects preexisting recovery dir and receipt. Normal settings saves, managed update jobs or failure recovery cannot pass current verifier. | Preserve immutable install evidence; separate current runtime status from receipt equality. Use native selection/generation/job/health for current software and config, report drift separately. Explicit reviewed repair/resume for interrupted initial install; no blanket recovery approval, no deleting native records. |
| UTR-D06 | Medium | deploy_prepare.operation_lock duplicates acquisition of native updates.execute's state/software/operation.lock. storage.transaction(path) instead appends .lock and is a different contract. | Keep one small adapter using updates.directory(root)/operation.lock with identical flock semantics; do not use storage.transaction on operation.lock. Prefer a shared upstream helper if accepted separately; no native runtime edit just for style. Test real contention with native execute boundary and job queue races. |
| UTR-D07 | Medium | deploy_activate.wait_health delegates to updates.healthy but duplicates 180-second timeout and baseline identity string, reads native recovery/report files and calls health twice. Native wait_healthy lacks install-specific early abort checks. | Use native VALIDATION_TIMEOUT/generation and HEALTH_WINDOW. Keep short installer-specific predicate for freshness after current start, recovery approval, unit state and config stability. Do not replace native health with HTTP-only check. Test normal runtime, recovery UI, stale report and partial service failure. |
| UTR-D08 | Medium | deploy.py and deploy_host duplicate unit constants, host paths and ownership categories. Bluetooth helper owns its own installation effects, while native_host_receipt records its resulting files. | One unit list and explicit host artifact manifest in deployment layer; use it for plan, registration and receipt. Keep native package/BT setup as mutator. Separate shared OS config drift from Billy-owned file drift; review actual user-service enablement, package ownership, readable modes and native helper effects on Trixie. |
| UTR-D09 | High | Current tests mock boundaries individually, without proving prepare -> activate -> verify or backup -> import -> prepare against actual upstream interfaces. No first-install privilege/port/audio/storage qualification. Root Wi-Fi unit runs a service-user checkout script; disabled is not privilege hardening. | Add synthetic end-to-end contract tests using real native parser, storage, health and template files, mock privileged effects. Test minimal Python 3.13 bootstrap dependencies, actual service rendering and native dispatch. Complete explicit privilege/host review before physical use; do not enable root Wi-Fi unit or widen sudo policy to pass. |
| UTR-D10 | High | Activation starts and then enables two units, with interrupted receipt on caught failure. SIGKILL/power loss during enable can leave partial startup state; current receipt blocks blind retry but does not reconcile. | DEP-04.5 must provide read-only phase inspection and explicit safe resume/stop/disable reconciliation, preserving known-good backup. No automatic destructive rollback of host/APT changes. Test interruption at each persistent boundary; physical motor safety remains separate. |

Severity refers to deployment readiness/maintainability, not proof of
a currently exploitable defect or a failure of Alice. UTR-D02 is a future
import-order conflict, not evidence that current isolated staging loses
data. UTR-D05 is a documented baseline-only limitation that must not be
promoted into a general verifier.

### Proposed sequence

DEP-04.4a: targeted contract correction before adding install orchestration:
D01, D03, D04, D06, D07, D08; prioritize correctness and keep narrow
changes to tools/deploy* and tests. Review D09's privilege and real
interface test gaps in parallel. No application behavior changes.
DEP-04.5: implement staged config/data import (D02), phase-specific
current-runtime verification (D05), supervised one-stop install and
interruption reconciliation (D10), with D09 contract coverage.
DEP-04.6: delegate update/rollback to native queue/job/state/health.
DEP-04.7: final review, mock CI and installation contract acceptance,
then DEP-05 host cleanup only after independent recovery backup.

Do not merge a refactor or change the accepted canary baseline merely
to reduce line count. Every changed non-governance file needs updated
UTR registry row and new CI evidence; do not repin unrelated entries.
No physical test, external upstream PR, new upstream release comparison,
branch protection or runtime correction performed in UTR-04.1.
Proposed implementation sequence awaits owner disposition; DEP-04.5
remains paused. This review is appended to the existing governance
document (one of the five explicitly registered UTR self-reference paths).
