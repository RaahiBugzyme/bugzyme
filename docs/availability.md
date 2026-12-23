# Continuous availability

On 2026-12-23 the user required current and future released MaiBee functionality to remain continuously available. This is a standing engineering requirement, not a claim that production currently meets it or a guarantee of zero outages.

## Hosting proposal ready for approval

Move the existing **MaibeeWE** backend (`srv-dcgdtgrl550s73epjgrg`) from Free compute to the smallest suitable paid always-on instance. Render currently lists 0.5 CPU / 512 MB at **US$7 per month**; usage, taxes and other services can add charges. This removes idle spin-down but does not add redundant instances or guarantee uninterrupted operation during failures. Verify actual resource usage before sizing further. Keep `maibee-web` on its existing static hosting.

No paid change has been applied. The saved Render API credential currently returns HTTP 401, so deployment/hosting access must be restored. The user must approve the specific recurring charge before it is incurred. The recovery readiness fix is pushed as `abedc90` but has not been deployed.

## Required dependency coverage

| Component | Current evidence / next requirement |
|---|---|
| Frontend | Static hosting; retain real production bundle and mobile smoke checks. |
| Backend | Last verified plan Free; replace idle sleep with an approved always-on plan. Health alone does not certify all routes. |
| Database | Neon PostgreSQL; audit compute suspension, capacity, backups and connection recovery before claiming continuous availability. No database plan or suspension change has been made. |
| Photos and private verification | Durable database-backed assets implemented; retain owner/reviewer permissions and retention behavior through restarts. |
| Email/recovery | Render sender changed to `connect@bugzyme.com` and backend redeployed. Fresh authorized delivery confirmation is still required; historical sender rejection is not proof that the replacement sender works. |
| Chat/voice and notifications | Preserve message state, single-send semantics and reconnection. Test delivery/index updates and recovery after interruption. |
| Background jobs | Daily reminders currently run inside the backend process. Durable scheduling/worker execution and deduplication must be assessed; a process timer is not an availability guarantee. |
| Games, community, discovery and future features | Include their actual dependencies and user flows in release verification; do not substitute a homepage check. |
| Explicitly paused features | V3.3 and intentionally disabled providers remain paused; do not activate or bill for them under this availability requirement. |

## Monitoring

The `MaiBee uptime` GitHub workflow is active on `main`, configured every ten minutes, but recent recorded scheduled runs were hours apart. Preserve it as a health/CORS monitor; do not treat its cadence as an always-on guarantee. No new schedule or external messaging has been created by this availability review.

Future releases should include a dependency inventory, meaningful regression coverage, protected/public route checks, storage and connection recovery checks, rollback information and explicit operational limitations. Production email or other external-message tests need an authorized recipient. Measure actual availability rather than promising 100% uptime.

Sources checked on 2026-12-23:

- https://render.com/docs/free
- https://render.com/pricing
- https://render.com/articles/do-render-apps-sleep-or-have-cold-starts
- https://docs.github.com/en/actions/how-tos/troubleshoot-workflows
