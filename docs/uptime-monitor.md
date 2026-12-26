# MaiBee free-hosting availability monitor

The user requested retaining free hosting and using GitHub code for keep-awake automation. The public repository uses the standard `ubuntu-latest` GitHub runner, with no checkout, secrets or repository write permission. No paid hosting change is included.

The `MaiBee uptime` workflow requests backend health every five minutes (UTC minutes 2, 7, 12, and so on), supports manual dispatch, and runs immediately when its workflow changes on `main`. Cold-start health retries stop after two minutes. Once ready, it checks frontend application HTML, the email authentication configuration flag, login/recovery CORS and anonymous authentication gates for chats, profile setup and connections.

All site probes use GET or OPTIONS. They do not send emails, log in, upload files, read private members' data, mutate accounts, or change hosting plans. An enabled email configuration flag does not verify inbox delivery. These checks are availability signals, not end-to-end certification of every feature. New released features should add suitable safe availability checks and separate meaningful functional tests.

GitHub scheduling is best-effort and may be delayed or dropped. Render Free sleep, restarts, quotas and upstream dependency failures remain possible; this does not guarantee uninterrupted availability. Keep bounded startup recovery in the application as well. The recovery startup fix and subsequent registration, branding and verification changes are deployed; Render deployment access is working.

On 2026-12-26 the existing GitHub workflow was confirmed active, its enablement variable explicitly set to `true`, and manual run `51924844664` passed. Scheduled runs were still observed hours apart despite the five-minute expression, so the schedule alone cannot maintain continuous wakefulness.

An independent Cloudflare Cron Worker is prepared in [ops/cloudflare-keepalive](../ops/cloudflare-keepalive/README.md). It uses a separate five-minute schedule and bounded, anonymous health/authentication-gate checks. Its nine offline tests and direct live probes passed. Cloudflare account authorization is still required before deployment; the new Cloudflare schedule must not be reported as active until it is deployed and a scheduled invocation is observed. GitHub remains enabled as a backup.

Local tests: `python scripts/test_maibee_uptime.py` (requires PyYAML in the test environment). They execute the exact inline Python from the workflow and check cold-start retry, immediate configuration failure, public read-only probes, recovery CORS failure and authentication-gate failure. The deployed workflow itself uses Python standard-library modules only.

References:

- https://docs.github.com/en/actions/reference/runners/github-hosted-runners
- https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows
- https://render.com/docs/free
