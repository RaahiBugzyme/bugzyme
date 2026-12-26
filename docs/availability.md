# Continuous availability

On 2026-12-23 the user required current and future released MaiBee functionality to remain continuously available. This is a standing engineering requirement, not a claim that production currently meets it or a guarantee of zero outages.

## Hosting decision

The user explicitly declined the paid-hosting proposal and requested GitHub code instead. Retain Free compute for **MaibeeWE** (`srv-dcgdtgrl550s73epjgrg`) and existing static frontend hosting. Use a five-minute best-effort GitHub availability monitor, safe cold-start retries and clear recovery behavior. Do not claim that this removes provider sleep or guarantees uninterrupted availability.

No paid change has been applied or authorized. Render deployment access was restored, and the recovery readiness fix and subsequent application changes have been deployed. The independent Cloudflare keep-alive code is prepared and tested, but Cloudflare account authorization is still required to activate its schedule. See [the Worker setup](../ops/cloudflare-keepalive/README.md).

## Required dependency coverage

| Component | Current evidence / next requirement |
|---|---|
| Frontend | Static hosting; retain real production bundle and mobile smoke checks. |
| Backend | Retain Free at the user's instruction; monitor public reachability and handle startup/reconnection. Health alone does not certify all routes. |
| Database | Neon PostgreSQL; audit compute suspension, capacity, backups and connection recovery before claiming continuous availability. No database plan or suspension change has been made. |
| Photos and private verification | Durable database-backed assets implemented; retain owner/reviewer permissions and retention behavior through restarts. |
| Email/recovery | Render sender changed to `connect@bugzyme.com` and backend redeployed. Fresh authorized delivery confirmation is still required; historical sender rejection is not proof that the replacement sender works. |
| Chat/voice and notifications | Preserve message state, single-send semantics and reconnection. Test delivery/index updates and recovery after interruption. |
| Background jobs | Daily reminders currently run inside the backend process. Durable scheduling/worker execution and deduplication must be assessed; a process timer is not an availability guarantee. |
| Games, community, discovery and future features | Include their actual dependencies and user flows in release verification; do not substitute a homepage check. |
| Explicitly paused features | V3.3 and intentionally disabled providers remain paused; do not activate or bill for them under this availability requirement. |

## Monitoring

The `MaiBee uptime` GitHub workflow is active on `main`, configured every five minutes, but recent recorded scheduled runs were hours apart. Its enablement variable is explicitly `true`, and manual run `51924844664` passed on 2026-12-26. Preserve it as a backup health/CORS monitor; do not treat its cadence as an always-on guarantee. The independent five-minute Cloudflare Worker remains pending account authorization and deployment. No external messaging is part of either monitor.

Future releases should include a dependency inventory, meaningful regression coverage, protected/public route checks, storage and connection recovery checks, rollback information and explicit operational limitations. Production email or other external-message tests need an authorized recipient. Measure actual availability rather than promising 100% uptime.

Sources checked on 2026-12-23:

- https://render.com/docs/free
- https://render.com/pricing
- https://render.com/articles/do-render-apps-sleep-or-have-cold-starts
- https://docs.github.com/en/actions/how-tos/troubleshoot-workflows
