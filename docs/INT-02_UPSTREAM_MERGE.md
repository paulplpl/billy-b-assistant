# INT-02 — Initial upstream merge

Owner dispositions are recorded in ARCHITECTURE.md. This is a source integration baseline only, not a release or hardware acceptance.

## Merge method and evidence
- First parent: ffcac07c7dd8a50ead0c6c40354d8e35b059e9d3 (integration branch before merge); second parent: 47a30169a542b4c8795c81ce7d588a5af4239d85 (verified v2.9.0).
- Common ancestor: db140808114e92fdb8481d481130a008f0f6da0c.
- Local Git clone/fetch is unavailable (DNS failure in execution environment). Instead, all three complete recursive Git trees were compared by path, object SHA and mode using GitHub Git data APIs. Non-directory entry counts: base 142, fork 148, upstream 369. Union classification: 45 identical, 392 upstream-only changes, 6 fork-only changes, 6 diverged paths. This is a path-level three-way resolution, not output of git merge/rename detection.
- Five modify/delete paths (core/base_tools.py, core/config.py, core/movements.py, core/providers/openai_provider.py, core/session.py) resolve to upstream removal/relocation, with new upstream equivalents retained. main.py modify/modify resolves to upstream managed entrypoint. Preserve all history with two parents, no squash.
- Six fork-only paths: retain AGENTS.md, docs/ARCHITECTURE.md (append owner disposition), docs/CI_CD.md, docs/INT-01_UPSTREAM_INTEGRATION_REVIEW.md. Omit obsolete root core/music_visualizer.py and core/viz.py from active tree, per approved C05 deferral; recover them from historical fork parent for later port. No wholesale restore of obsolete core/.
- Construct result from exact upstream tree plus these governance documents and this report; compare non-directory entries to confirm no upstream application, assets, dependencies or workflows modified. No upstream tags imported, no changes to main.
- Limited secret review: examined added lines in both historical fork-only commit patches and net patch for common token/private-key/password assignment signatures; no matches, and no obvious .env/private-key/credential paths in fork tree. This is not a full historical secret audit (shared history, binaries, deleted content and all refs not scanned); perform full local audit before release/main approval. No private device data added.
- Workflow review: regression and install-check run on push/PR with contents:read and checkout persist-credentials:false; AEC wheel workflow is manual dispatch only, publish_release defaults false, contents:write and explicit publication step. No manual publication dispatched. Workflow results must be checked separately.

## Follow-on gates
1. C01-C03: pure GPIO resolver and early validation, upstream profiles preserved, explicit overrides; preferred 1x7 even row with BCM23 button; validate all relevant active pin resources and physical wiring.
2. C06: central repository setting, discovery/notes/download consistency, channel and tag/commit integrity; preserve native updater and rollback.
3. C04: evaluate native HA conversation/MQTT music capabilities before adding custom code.
4. C05: opt-in visualization for songs without decomposed streams; preserve historical DSP idea, integrate with native playback ownership.
5. C07: retain upstream presets; no additional private personas committed.
6. Verify CI, complete secret audit and branch protection, confirm canary/second hardware variant and rollback. No deployment or merge to main authorized by this baseline.
