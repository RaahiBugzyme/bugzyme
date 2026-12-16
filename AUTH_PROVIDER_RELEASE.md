# MaiBee authentication provider release ? 16 December 2026

## Changes

- `bugzyme-backend/app/services/email_service.py`: Brevo transactional HTTPS API at `https://api.brevo.com/v3/smtp/email`; no SMTP transport, credentials or fallback. Recovery OTP, recovery links, email verification and sign-in OTP share this adapter. Requests time out after ten seconds and are never automatically retried. Provider payloads, API keys, codes and recipient addresses are not logged on failure. Recovery responses remain generic even if provider delivery fails.
- `sms_service.py`: Twilio Verify start and check APIs. Twilio generates and checks SMS codes. No application-generated SMS OTP, Messages API, sender number, voice fallback or `TWILIO_PHONE_NUMBER` dependency. Approval requires Twilio `approved` and `valid=true`.
- `phone_verification.py` and `auth_delivery_guard.py`: persistent reservations and PostgreSQL advisory locks protect concurrent workers and restarts. Provider challenge SIDs are stored in the existing verification table, separately from local email-code hashes. Successful checks consume the challenge before account creation/login.
- Phone send/check API payloads accept `intent=login|register`. Login cannot create an account when registration is disabled. Existing Google/password auth is preserved.
- `/api/v1/auth/capabilities` publishes availability and cooldown, never secrets or recipient lists. Phone UI supports international E.164 numbers and strips formatting spaces/parentheses/hyphens; unavailable SMS and resend controls are disabled.
- New `/api/v1/auth/email/login/send-otp` and `/verify-otp` endpoints support existing-account email-code login. New authenticated `/api/v1/auth/email/send-otp` and `/verify-otp` verify the current user's email. UI offers email-code login and verification in account settings.
- Password reset invalidates other outstanding recovery and email-login challenges. Existing password rules remain enforced.
- Migration `d7a91f23b456` adds nullable `users.email_verified_at`; existing rows remain unchanged and no account must verify to continue using existing login. The additive migration was subsequently applied during the authorized deployment; see the deployment validation below.
- Safe environment templates and Render blueprint retain Free, manual deployment, one worker and the existing AI pause.

## Required backend environment

```dotenv
EMAIL_PROVIDER=brevo
EMAIL_ENABLED=true
BREVO_API_KEY=<Brevo API key, not an SMTP key>
BREVO_FROM_EMAIL=<verified sender>
BREVO_FROM_NAME=MaiBee
EMAIL_DAILY_LIMIT=100

SMS_PROVIDER=twilio_verify
TWILIO_ACCOUNT_SID=<existing active trial account SID>
TWILIO_AUTH_TOKEN=<existing trial auth token>
TWILIO_VERIFY_SERVICE_SID=<VA-prefixed Verify Service SID>
SMS_ENABLED=false
SMS_REGISTRATION_ENABLED=false
SMS_LOGIN_ENABLED=false
SMS_TRIAL_CONFIRMED=false
SMS_ALLOWED_RECIPIENTS=<comma-separated authorized trial-verified E.164 numbers>
SMS_DAILY_LIMIT=10
SMS_RESEND_COOLDOWN_SECONDS=60

AI_ENABLED=false
AI_INFERENCE_MODE=disabled
ENABLE_HEAVY_AI=false
```

Keep `DATABASE_URL`, `SECRET_KEY`, Google OAuth variables, verification encryption settings and the frontend API base unchanged. Do not copy the whole template over existing configuration. Secrets belong in Render backend environment variables, never source code or frontend `VITE_*` variables. `SMTP_*` and `TWILIO_PHONE_NUMBER` are unused by this release.

## Sending and abuse controls

SMS is off by default, including registration and login independently. Only after confirming an active Twilio Trial account and authorizing the exact recipients, set `SMS_TRIAL_CONFIRMED=true` and the required SMS flags to true. The exact recipient allowlist remains mandatory even after enabling; there is no public-send mode. Verify each recipient in the Twilio trial console as well. Configure a Verify Service with six-digit SMS codes, only the expected destination countries, and Fraud Guard enabled. Do not upgrade the account, buy a sender number, purchase credits, or enable automatic recharge.

For both email and SMS: minimum 60-second recipient cooldown, at most three send reservations per recipient per ten minutes, and ten per source IP per ten minutes. SMS has a rolling 24-hour global default of ten reservations and a hard configuration ceiling of twenty. Email defaults to 100, capped in configuration at 250. Set either daily limit to zero for an additional kill switch. Failures and uncertain network outcomes consume the reservation; no automatic retry or refund can multiply paid attempts. Five check attempts per SMS challenge, ten-minute expiry and one-time approval protect verification. Twilio may enforce stricter limits. Application reservations are request caps, not a monetary balance guarantee; trial status and provider controls remain required.

Client IP uses the ASGI client address; the app does not trust arbitrary `X-Forwarded-For` input. If Render presents a shared proxy address, the IP cap may conservatively throttle several test recipients together; the recipient/global caps still apply. Confirm trusted proxy forwarding before any broader rollout. No broad rollout is included here.

## Provider/readiness checks before deployment (historical)

Authenticated Render inspection: backend remains on Free; `AI_ENABLED=false`, `AI_INFERENCE_MODE=disabled`, `ENABLE_HEAVY_AI=false`. No environment values were changed.

Brevo API key and sender address exist in Render. Read-only `/v3/account` and `/v3/senders` requests made from this workstation returned HTTP 403. This does not prove the sending endpoint will fail from Render: review key permissions, account activation and API IP restrictions, then verify the configured sender in Brevo. Live sending remains unverified; no emails were sent.

Twilio credentials authenticated successfully; the account is active and type Trial. The Verify Service SID and application allowlist are absent. SMS feature flags are unset and therefore default off in this release. Google credentials are still absent in Render; Google implementation is unchanged, but live Google login remains blocked on its existing setup.

Neon plan and records were not changed. No services, subscriptions, sender numbers or credits were purchased; no live SMS or email was sent.

## Deployment sequence

1. Review this branch and tests. Keep all SMS flags false and AI disabled.
2. Resolve Brevo readiness and configure the Verify SID/authorized test recipients without buying or upgrading anything.
3. In an operator process, supply the existing dedicated production Alembic target and exact Neon host/database/user/role allowlist; set `RAAHI_PRODUCTION_MIGRATIONS=enabled` only in that process. Validate the current revision is `b6d1e4f7a9c2`, then run guarded `alembic upgrade head` to `d7a91f23b456`. This additive change must precede the backend deployment. Never enable automatic production migrations in the running Render service.
4. Manually deploy the approved commit to MaiBeeWE and maibee-web with the existing lightweight commands and the existing correct frontend API URL. Do not apply the legacy multi-service blueprint as a new project.
5. Test password signup/login, email verification/login, both recovery methods and logout with synthetic accounts. For SMS, authorize one trial-verified recipient and enable only the needed flags, then check send/check/resend limits with that person's consent. Do not route a real send to an unverified or unapproved phone.
6. Roll back by disabling SMS/email flags and redeploying the prior approved application commit. Leave the additive timestamp column in place; do not downgrade/drop it in production or delete database records.

The release was subsequently deployed with user approval. See the deployment validation below for live results and remaining limitations. Mocked auth tests alone do not establish carrier or inbox delivery.

## References

- Brevo HTTPS API: https://developers.brevo.com/docs/send-a-transactional-email
- Twilio Verify start: https://www.twilio.com/docs/verify/api/verification
- Twilio Verify check: https://www.twilio.com/docs/verify/api/verification-check
- Twilio rate limits: https://www.twilio.com/docs/verify/api/rate-limits-and-timeouts

## Validation

- Focused PostgreSQL auth/provider/security/migration tests: **62 passed, 1 optional full-chain integration skipped**, plus 44 subtests. Includes provider contracts, network failures, one-time use, concurrent sends/checks, expiry, limits, flags, authorized recipients, recovery invalidation and migration row preservation. All provider sends are mocked.
- Frontend: **156 passed**, zero failures/skips; TypeScript and Vite production build passed.
- Offline security smoke passed. Five AI-pause tests passed.
- Broad application suite (`pytest -q --ignore=scripts` with the original application identity preserved for the database guard): **633 passed, 58 failed, 26 setup errors, 2 skipped**. Many legacy fixtures submit passwords that violate the already-existing strong-password policy and receive HTTP 422 instead of 201. Other failures include the older database-name assertion and model-package manifest check. None of the new provider tests failed in this run. This suite is not green and remains an additional release blocker; unrelated failures were not hidden or counted as passing.
- Raw `pytest -q` also collects standalone diagnostic scripts which deliberately replace database methods with fail-closed stubs at import time. Run those scripts separately; including them prevents application fixture setup. A first broad run without the original application URL also stopped correctly at the database safety guard; subsequent broad testing supplied that original identity without exposing credentials and used only local PostgreSQL.
- Local browser checks: three passed (SMS disabled, international phone login with resend cooldown, and email-code login). Provider network calls: zero. The login handoff race fix is included.

The test logs are local at `.tmp-render-cli/auth-provider-tests-final.log`, `auth-frontend-tests-final.log`, and `auth-release-full-suite.log` outside this worktree. No production database records were changed by this implementation/test pass.

A browser-discovered login handoff race is fixed in `LoginPage`: fetch the profile using the newly saved token instead of a React context callback still holding the pre-login user. This applies consistently to password, phone, email-code and Google login destinations.


## Authorized deployment validation ? 17 December 2026 (Asia/Calcutta)

- Both existing Render Free services deployed commit `060393c2f77cd2fd88823582b0e3e9dd8f9f4c4e`. Frontend deploy `dep-dchctjg473hc738vrtog`; backend was subsequently reloaded at the same commit (`dep-dchediivcj2c73c0d4tg`) to load newly configured Google credentials. No merge or subscription upgrade was performed.
- Guarded Neon migration completed from `b6d1e4f7a9c2` to `d7a91f23b456`. Existing user count and `neon_auth` table inventory were verified unchanged; 19 public tables remain. No existing application records were deleted.
- A MaiBee six-digit Twilio Verify service was created on the authenticated active Trial account and its SID saved directly in Render. No sender number, credits or subscription were purchased. No SMS was sent. The authorized phone was not listed as a verified trial recipient; the user subsequently requested that mobile verification remain deferred until budget permits. `SMS_ENABLED=false`, `SMS_REGISTRATION_ENABLED=false`, `SMS_LOGIN_ENABLED=false` remain in production. The rolling SMS daily cap is three reservations, and no recipient allowlist is configured.
- Brevo send permissions were tested separately from read-only account/sender permissions. An authorized transactional test send returned HTTP 201, despite `/account` and `/senders` returning 403. Those read-only failures do not block transactional sending with this key. Inbox receipt was not independently observed.
- Real browser test on the deployed app: visible password instructions, manual form registration/session establishment, profile creation, password login, and Discover/Matches/Conversations/Profile/Settings/Privacy/Help all passed. Signup took approximately 5.8 seconds and password login 2.2 seconds; page checks took approximately 1.5 seconds each. Browser/server error lists were empty. Only the newly created synthetic test account was deleted afterward.
- The user-authorized email address was confirmed absent before a temporary test account was created. Live account creation returned 201, password login 200, authenticated email-verification send 200 via Brevo (approximately 1.08 seconds), and immediate resend 429 with Retry-After. Only that newly created test account was deleted afterward. No password or OTP was printed or saved in the report.
- A first health request after startup took approximately 33.6 seconds; subsequent capabilities and Google checks were around 0.1 seconds. This is consistent with cold-start behavior, not a throughput/load test. The first Google check still saw pre-update credentials, so the backend was reloaded after the user added OAuth credentials.
- AI remains disabled: `AI_ENABLED=false`, `AI_INFERENCE_MODE=disabled`, `ENABLE_HEAVY_AI=false`. No Neon plan or Render plan changes were made. Broader-suite legacy failures documented above have not been represented as resolved.

After reload, Google authorization returned HTTP 200 with `openid email profile` scopes and the correct frontend callback. Clicking Continue with Google reached the real Google sign-in prompt, with no invalid-client, redirect-mismatch or access-blocked error. No Google password was requested or handled by the agent. The user then completed Google sign-in and explicitly confirmed that it returned successfully to MaiBee, validating the consent/callback journey. Evidence is stored locally in `.tmp-render-cli/auth-deployment-live-journey-results.json` (browser subdirectory), `live-authorized-email-flow.json`, `authorized-email-delivery-test.json`, `auth-provider-deploys.json`, and `live-auth-post-deploy.json`. No recipient addresses, phone numbers, access tokens, API secrets or OTP values are included in this repository report.

The deployments explicitly pin the approved integration commit. The repository PR remains unmerged and Render auto-deploy remains off; do not deploy an older `main` tip by accident.

Final live backend health after configuration reload: HTTP 200 in approximately 0.33 seconds. Google completion is user-confirmed evidence; the other manual-account/browser checks above were executed by the agent. Mobile verification stays disabled at the user's explicit request.


## Google callback cancellation fix ? 17 December 2026

The user later clarified that returning from Google still did not let them enter. The earlier return-to-MaiBee confirmation did not establish that post-login navigation completed. A browser reproduction against the deployed frontend with mocked backend responses confirmed that both existing and new accounts stayed on `/auth/google/callback` with the Google loader active.

Cause: the callback effect depended on `user`. `loginWithToken` publishes the authenticated user, which ran the effect cleanup before profile lookup/navigation finished; the next effect then skipped because a user existed. The fix keeps the callback effect tied to its URL and stable handlers, so publishing the user cannot cancel the same callback. Session validation, provider code exchange, onboarding and safe destination checks remain in place.

Added `tests/googleCallback.browser.cjs` and `npm run test:google-callback`. The browser test mocks every backend request and validates existing-user Discover navigation, new-user onboarding navigation, and expired-state recovery, with exactly one token exchange in each case. It requires an installed `playwright-core` package (or `PLAYWRIGHT_CORE_PATH`) and Microsoft Edge by default (`AUTH_TEST_BROWSER` can select another installed channel). `AUTH_TEST_BASE_URL` can point to a local preview or the deployed static frontend. It never submits the synthetic code to the real backend.

Before deployment: production build passed, all 156 frontend unit tests passed, and all three callback browser cases passed on the local production build. The defect was reproduced in the old live build before making the change. No backend or database change is part of this fix. SMS remains disabled and AI remains disabled.
