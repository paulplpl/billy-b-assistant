# C06 — Authoritative release repository initial implementation

UPDATE_REPOSITORY defaults to paulplpl/billy-b-assistant and accepts a validated
GitHub owner/repository. Web tag discovery and release notes share this setting.
The detached updater reads the persistent installation .env (not a web worker's
environment), records the repository at queue time, rejects a repository change
while queued, and verifies the Git origin identity. It checks the remote's
advertised tag commit (peeled for annotated tags), fetches only that ref without
importing tags, resolves FETCH_HEAD and rejects any changed commit. Existing
local tags cannot select the candidate. The upstream archive, environment,
supervisor, health check, rollback and channel policy remain in place.

The stable installation-root updater is not replaced by a managed release
update. Bootstrap/installation migration must put this updater in the original
installation before relying on C06. Existing origin must point at the fork;
migration must be deliberate, not an automatic remote rewrite.

Pending acceptance: run CI including existing deployment tests, test real
lightweight/annotated remote tags and deleted/moved tags, verify root updater
bootstrap, and verify actual update and rollback on canary. The UI's persisted
offline version cache is inherited from upstream and not yet repository-keyed;
repository changes require a fresh successful metadata lookup before using
the UI. The commit is verified at fetch time, not yet pinned from the UI's
earlier discovery snapshot. These are open hardening items before stable release.
No releases published or device updated by this commit.
