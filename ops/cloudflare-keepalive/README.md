# MaiBee independent Render keep-alive

Cloudflare runs this small Worker every five minutes (UTC minutes 4, 9, 14, and so on). It is independent of the existing GitHub uptime schedule, which remains enabled as a backup. Source and configuration are ready; a Cloudflare account must authorize deployment before this schedule exists in production.

The Worker sends anonymous GET requests only to the fixed MaiBee backend. It retries transient health failures within a 110-second startup budget and at most six attempts, then checks that profile setup, connections and verification still require authentication. Each request times out after 15 seconds. Redirects are rejected. HTTP requests to the Worker do not trigger probes, and public Worker routes/previews are disabled.

No Render credential, member login, private data, database binding, storage resource, email or paid upgrade is needed. Results are written to Cloudflare invocation logs. These are availability checks, not an end-to-end certification of all features or a guarantee that free providers will never sleep, exhaust quotas or fail.

## Test

From this directory:

```powershell
node --test worker.test.mjs
node check-live.mjs
```

The first command is offline. The second makes read-only requests to production; it does not deploy anything.

## Deploy once with account authorization

This project pins **Wrangler 4.160.0**, whose launcher requires **Node 22.12.0 or newer**. The existing Node 22.17.0 is supported. Wrangler 4.177.0 raised its minimum to Node 22.19.0 and produced the earlier version error; do not upgrade the CLI independently without checking its Node requirement. No system Node or Render configuration change is needed.

From this directory:

```powershell
npm ci
npm run check:deploy
npm run login
npm run deploy
```

If the old CLI is already installed, run `npm ci` once to replace it with the pinned compatible version before retrying. `npm test` runs the Worker probe checks.

The login command opens Cloudflare's authorization page. Complete it in your own browser. Do not paste API tokens or login credentials into chat. If more than one account is available, select the intended account when Wrangler asks; do not deploy to an unrelated account. Keep the Workers Free plan. No domain or DNS change is required.

Alternatively, set `CLOUDFLARE_ACCOUNT_ID` and a scoped `CLOUDFLARE_API_TOKEN` in the local process through your normal secret-management mechanism, with Workers Scripts edit permission on only the intended account. No credentials belong in this repository. Wrangler uses those variables instead of browser login.

Before uploading, inspect `wrangler.json`: the Worker is named `maibee-render-keepalive`, has no public routes, and configures the single five-minute Cron Trigger. Deploying only this directory does not redeploy or change the Render application.

## Confirm activation

1. Check that Wrangler reports the Worker and the `4-59/5 * * * *` schedule.
2. Open Workers & Pages → `maibee-render-keepalive` → Settings → Triggers, and confirm the Cron Trigger is present.
3. Use `npm run logs` or Cloudflare invocation logs and wait for an actual scheduled invocation with `status: ok`. A deployment acknowledgement or local probe alone is not proof that the scheduler ran.

Cron changes may take up to 15 minutes to propagate. Keep the GitHub backup enabled throughout. Logging contains statuses and fixed route names, never authentication tokens or response bodies.

To pause probes, change `vars.ENABLED` to `false` and deploy. To remove the scheduler, set `triggers.crons` to `[]` and deploy. Do not remove the GitHub backup as part of either change.

Official references: [Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/), [Workers Free limits](https://developers.cloudflare.com/workers/platform/limits/), [Wrangler configuration](https://developers.cloudflare.com/workers/wrangler/configuration/).
