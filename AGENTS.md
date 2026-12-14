# Repository working instructions

## Scope
- Fork: `paulplpl/billy-b-assistant`; upstream: `Thokoop/billy-b-assistant`.
- One common codebase for all devices. Prefer upstream functionality over equivalent custom code.
- Initial integration target: upstream commit `47a30169a542b4c8795c81ce7d588a5af4239d85` (v2.9.0 family).
- Read `docs/ARCHITECTURE.md` and `docs/CI_CD.md` before modifying code or deployment workflows.

## Git rules
- Develop on dedicated feature, fix or integration branches. Do not push directly to main, force-push published history or rewrite release tags.
- Preserve upstream ancestry with actual merge commits; never squash an upstream integration PR. Use explicit merges rather than an automatic pull that merges unrelated changes.
- Fetch upstream without importing its release tags. Push only to the fork.
- Do not blindly choose either side of a conflict. Prefer the verified upstream implementation, port only remaining approved behavior, and record the disposition.
- Keep changes small, separable and testable. Report changed files, conflicts, assumptions, tests performed and tests not performed.
- Do not merge to main or publish deployable releases without owner approval.

## Configuration and security
- Keep real `.env` files, credentials, personal data, conversation history, device backups, local media and private configuration outside Git. Inspect staged content and history for secrets before publishing. Examples and synthetic test fixtures must contain no secrets.
- Preserve device-specific settings and persistent data through updates. Never silently substitute GPIO defaults for explicit device settings.
- Home Assistant is optional; no core feature or software update may depend on it. Use existing upstream integration first.
- Do not actuate real hardware or deploy a release from CI. Use mocks and synthetic configuration. Physical tests require a controlled device acceptance step.

## Engineering gates
- Run upstream regression and installation checks plus tests for affected custom extensions. Include both hardware mapping fixtures and default upstream profiles.
- Check configuration validation before claiming GPIO resources; preserve the upstream motor scheduler, watchdog and stop behavior.
- Preserve the upstream update supervisor and recovery mechanisms. Test upgrade, rollback, interruption and preservation of configuration/data.
- A successful build or merge is not evidence of physical acceptance. Label unverified behavior and keep experimental features opt-in.
