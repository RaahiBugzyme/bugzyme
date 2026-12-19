# MaiBee uptime monitoring

The **MaiBee uptime** GitHub Actions workflow checks the production backend and
login CORS every ten minutes (minutes 3, 13, 23, 33, 43 and 53 of each UTC hour).
It also supports **Run workflow** for an immediate check.

An inbound health request can wake a sleeping Render Free service and normally
prevents its 15-minute idle threshold when schedules run on time. Startup failures
are retried within a bounded window. Failed checks appear in Actions; delivery of
notifications depends on each user's GitHub notification settings.

The workflow uses a standard hosted Linux runner, which is free for this public
repository. It has no repository token permissions, checkout, provider secrets,
database access, deployments, restarts or authentication POSTs. It does not change
AI settings or service plans. Keep the repository public to retain this runner
billing assumption; pause and review costs before changing visibility.

## Limits

- This is best-effort monitoring and wake-up, not an always-on guarantee. GitHub
  scheduled jobs can be delayed or dropped. Inactive public repositories can have
  scheduled workflows disabled automatically after 60 days without activity.
- Render Free can restart or suspend services and shares 750 monthly instance
  hours across the workspace. One continuously running service uses about 720
  hours in a 30-day month or 744 in a 31-day month. Other services consume the same
  allowance. Monitoring cannot bypass these limits or repair a broken deployment.
- Neon can still scale to zero independently; health does not query the database.
- Render Free local files remain ephemeral. Keep durable data outside that
  filesystem; monitoring is not a backup mechanism.

## Pause or stop

Open **Actions → MaiBee uptime → … → Disable workflow**. Re-enable from the same
page when wanted. Alternatively, set the repository Actions variable
`MAIBEE_UPTIME_ENABLED` to `false`; set it to `true` to resume job execution.

## Provider references

- https://render.com/docs/free
- https://docs.github.com/en/actions/concepts/billing-and-usage
- https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
