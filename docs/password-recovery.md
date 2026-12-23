# Password recovery delivery investigation

On 2026-12-23 (Asia/Kolkata), Brevo transactional events showed that a MaiBee reset request was accepted by the send API, then rejected with an invalid-sender error. This explains a success response without an arriving email. API acceptance does not establish inbox delivery. Reading account details returned 403 because the scoped key is not authorized for that resource; it was not evidence that the send key was invalid.

The configured sender must be verified in Brevo, or its domain authenticated. This requires access to the sender inbox/domain and Brevo sender-management permissions; the connected key cannot manage senders. No credentials, recipients or reset tokens are recorded here. Do not mark email delivery restored until the sender is validated and a fresh recovery email is delivered.

The recovery screen now uses conditional inbox instructions instead of claiming delivery, offers a support link, and submits the email form with Enter. Existing account-enumeration protections, code expiry and single-use verification remain unchanged.

Validation: 40 backend auth/provider/password tests and 24 subtests passed; 206 frontend tests and the production build passed. `npm run test:recovery:e2e` covers Enter submission, unavailable-service retry, code reset, reset-link request/confirmation and three viewport widths. Browser email requests are intercepted; it sends no external messages. Actual email delivery remains dependent on the sender verification above.

Brevo instructions: https://help.brevo.com/hc/en-us/articles/208836149-Create-a-new-sender-From-name-and-From-email

## Recovery connection startup

The sender was subsequently changed to `connect@bugzyme.com` in Render and the existing backend code redeployed to apply it. A later browser report showed a network failure before recovery submission. Live probes found a healthy backend, successful CORS preflight for the production frontend, and a validation-only POST returning 422 with the correct allowed origin; no email was sent by these probes.

Password recovery now waits for the same bounded backend readiness check as login. Only health GETs are retried; send-code, verify-code, send-link and confirm-link POSTs are sent once. Startup errors use recovery-appropriate wording. Validation passed: 210 frontend tests, production build and browser coverage of a simulated 503 cold start, no duplicated recovery POST, error retry, both recovery methods and three widths. This follow-up requires a frontend deployment before it changes the live site; inbox delivery still needs a fresh authorized test.
