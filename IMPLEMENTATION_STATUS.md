# Raahi Backend Implementation Status

Canonical backend: `Onkar/bugzyme-backend`
Git repository root: `Onkar/` (branch `main`)
Deployed backend snapshot: `bugzyme-new` at `4273ca8`
Canonical baseline commit: `821eaf9`

## Safety posture

- No production database connection has been opened.
- No Neon credentials, tokens, keys, or secret values have been read, printed, or committed.
- No migrations have been applied to a production database.
- No Render deployment has been triggered.
- Existing staged frontend changes in `Onkar/raahi-frontend` were pre-existing and are deliberately left untouched.
- Integration testing uses a local disposable PostgreSQL database named `raahi_test` with a non-superuser role.

## Phase status

### Phase 0 — Baseline and repository verification

Status: COMPLETE

Evidence:
- Confirmed canonical repository root is `Onkar/.git`, not `bugzyme-backend/`.
- Confirmed baseline commit `821eaf9` (`Replace raahi-frontend with latest frontend from bugzyme repo`).
- Confirmed deployed tree commit `4273ca8` (`Add render.yaml for Blueprint deployment with backend + frontend services`).
- Confirmed local PostgreSQL 5432 is available and created disposable test database `raahi_test` owned by non-superuser role `raahi_test_user`.
- Confirmed core Python imports are available in the local environment.

Remaining Phase 0 risk:
- Render dashboard Auto Deploy status cannot be verified from the repository alone. The new blueprint will declare manual deployment behavior and the deployment runbook will require an operator check before cutover.

### Phase 1 — Foundation hardening and clean installability

Status: COMPLETE

Files changed:
- `requirements.txt` — added `google-auth`, `google-genai`, `httpx`, `Pillow`; pinned `websockets==16.1.1` to satisfy `google-genai`.
- `app/core/config.py` — removed the hard-coded secret default; added explicit environment, CORS, Gemini, Instagram, SMTP, Twilio, and verification settings.
- `app/verification_storage.py` — removed fail-open reviewer ID and Fernet key fallbacks; the workflow now fails closed in every environment.
- `app/main.py` — production CORS rejects wildcard origins; application startup performs no DDL or data mutation.
- `app/database.py` — normalizes provider-style PostgreSQL URLs to the pinned `psycopg2` driver.
- `app/db_safety.py` — exact-identity production guard now supports Neon as well as Supabase; test isolation preserves the original application URL separately.
- `conftest.py` — creates schema only on the validated disposable PostgreSQL database now that startup no longer performs DDL.
- `.env.example` — documents Neon, explicit CORS, provider keys, and operator-only migration variables without secret values.
- `render.yaml` — manual-deploy blueprint using Render secrets, explicit CORS, health check, no automatic Alembic migration, and both backend and frontend services.
- `test_environment_hardening.py`, `test_render_config.py`, `test_verification_storage.py` — regression coverage for dependency normalization, Neon target drift, fail-closed verification, no startup DDL, and manual-deploy blueprint constraints.

Functionality:
- Frontend API contracts and response shapes are unchanged.
- Google auth, OTP, verification, AI, chat, swipe/match, and profile features remain available behind their existing explicit configuration.
- No production access, migration, or deployment was performed.

Tests:
- Targeted Phase 1 and safety tests: 47 passed, 0 failed (57 subtests passed).
- Full backend suite: 636 passed, 20 failed, 2 skipped.
- Baseline comparison on the same disposable PostgreSQL setup: 609 passed, 21 failed, 2 skipped, with one additional collection error in `test_milestone3_regression.py` that is resolved by the current test isolation fix. All 20 remaining failures reproduce on baseline; one baseline verification-status failure now passes.
- `pip check`: no broken requirements after pinning `websockets==16.1.1`.
- `pip install --dry-run -r requirements.txt`: resolver completed without conflicts.

Remaining issues carried into later phases:
- Twenty pre-existing test failures remain in AI fixture setup, DatingML manifest drift, and verification-gated feed/swipe/profile tests.
- Exact Neon host/database/role identity and Render secret values remain operator-managed and were not read or written.
- Render dashboard Auto Deploy still requires an operator check before cutover; the new blueprint declares `autoDeploy: false`.

### Phase 2 — Authoritative Alembic chain and migration safety

Status: COMPLETE

Files changed:
- `alembic/versions/f4a7c1e9d2b8_align_dating_domain_constraints.py` — new forward migration adding the eight missing dated-domain indexes and the named `uq_user_profile` unique constraint; refuses to create the constraint if duplicate `user_id` values exist.
- `alembic/env.py` — accepts an explicit `RAAHI_ALEMBIC_DATABASE_NAME` for the second allowlisted disposable migration database while keeping production opt-in and exact-identity guards.
- `test_migration_chain.py` — extended the existing graph tests to the new head, added file/graph parity and environment-guard tests, and made the opt-in disposable integration test assert schema parity with `alembic check`.
- `ALEMBIC_BASELINE_RECONCILIATION.md` — updated migration head, disposable target variables, Neon/Supabase wording, and provider-neutral backup guidance.
- `.env.example` — documents the disposable migration database-name variable.

Functionality:
- The Alembic chain remains authoritative with one head, `f4a7c1e9d2b8`; no A-tree migration was transplanted.
- Application startup remains DDL-free; all schema objects now come from reviewed migrations.
- No production database was accessed and no migration was applied outside local disposable databases.

Tests:
- Targeted migration/config/safety tests with the opt-in disposable integration test: 52 passed, 0 failed (75 subtests passed).
- `alembic upgrade head` succeeded from empty schema on both `test_raahi_migration_fresh_disposable` and `test_raahi_migration_existing_disposable`.
- `alembic check` reports `No new upgrade operations detected` on both disposable databases.
- Full backend suite: 638 passed, 20 failed, 2 skipped. All 20 failures are the same pre-existing failures from the baseline comparison.

Remaining issues carried into later phases:
- The same 20 pre-existing failures remain in AI fixture setup, DatingML manifest drift, and verification-gated dating tests.
- Production migration identity values, backups, and operator authorization remain explicit prerequisites; no production command was run.
- Render dashboard Auto Deploy still requires an operator check before cutover.

### Phase 3 — Authentication, OTP, and verification hardening

Status: COMPLETE

Files changed:
- `app/services/google_auth.py` — removed the production-facing mock-claims bypass, required a valid expiration claim, added an origin allowlist for OAuth redirects, and required HTTPS in production.
- `app/main.py` — removes the runtime `CREATE TABLE` fallback so Alembic is the only schema authority, rejects unapproved Google redirect URIs, revalidates the stored callback URI before token exchange, atomically locks one-time verification codes, and discards undelivered SMS OTP records instead of leaving usable codes behind.
- `app/verification_storage.py` — resolves relative private evidence paths from the backend root so evidence cannot move with the process working directory.
- `test_auth_hardening.py` — regression tests for no mock auth bypass, no runtime schema DDL, Google claim validation, redirect allowlisting, SMS delivery cleanup, and concurrent OTP single-use.
- `test_verification_storage.py`, `tests_auth_features.py` — added invalid-reviewer and stable-evidence-path coverage; the standalone Google claim test now calls the private validator directly instead of relying on a transport bypass.
- `.env.example` — documents Google Sign-In settings and redirect-origin behavior.

Functionality:
- Google ID tokens still require official signature verification through the Google client library; no forged-claim or mock path remains in production code.
- Client-supplied OAuth redirects are constrained to configured deployment origins; Google continues to enforce exact registered redirect URIs.
- One-time OTP/password-reset codes are consumed under a database row lock, so concurrent workers cannot both accept the same code.
- SMS OTP records are removed when delivery fails; email OTP/reset-link delivery already used the same cleanup pattern.
- OTP helpers fail closed on database errors instead of silently creating schema at runtime; `auth_verification_codes` is created only by migration `c2f3a4e5b6c7`.
- Verification evidence remains encrypted, private, fail-closed, and no longer depends on the caller's working directory.

Tests:
- Targeted auth/verification/safety suite: 48 passed, 0 failed, 1 skipped (18 subtests passed).
- Standalone `tests_auth_features.py`: 9 passed, 0 failed.
- Full backend suite: 647 passed, 20 failed, 2 skipped, 75 subtests passed. All 20 failures reproduce the Phase 0/2 baseline exactly (AI SQLite fixtures, DatingML manifest drift, and verification-gated dating tests); no new failure was introduced.

Remaining issues carried into later phases:
- The same 20 pre-existing failures remain in AI SQLite fixtures, DatingML manifest drift, and verification-gated dating tests. The canonical trust-badge discovery behavior was left unchanged; no product gate was silently flipped.
- Production OAuth redirect origins, SMS/SMTP credentials, verification reviewers, and encryption keys remain operator-managed and were not read or written.
- No production database, deployment, or provider API was contacted.

### Phase 4 — Verification workflow correctness and privacy

Status: COMPLETE

Files changed:
- `app/main.py` — added a single source of truth for verification status values; derived `is_face_verified`/`is_id_verified` from the latest final decision in approval, rejection, expiry, and cancellation paths; stopped labelling a profile as pending merely because a trust flag was set; reused the shared status vocabulary on the status endpoint.
- `app/models.py` and `alembic/versions/b6d1e4f7a9c2_constrain_verification_status.py` — enforce the frontend's exact `pending|passed|failed|cancelled` vocabulary with a named database check constraint. The migration aborts when an unexpected stored value exists instead of silently rewriting data; it is the new single Alembic head.
- `app/services/account_security.py` — collects evidence keys from `details_json` before deleting verification rows, so account deletion actually removes encrypted evidence files.
- `app/verification_storage.py` — corrected the backend-root resolution used for relative private evidence paths (the Phase 3 value pointed one directory too high), restoring the public-upload path guard.
- `.env.example` — removed the hardcoded reviewer ID and placeholder Fernet key; both settings are commented examples with no default, so a new deployment stays fail-closed until an operator provides real values.
- `test_verification_workflow_hardening.py` — 14 new regression tests covering missing reviewer config, missing/invalid encryption key or reviewer IDs, unauthorized reviewer list/view/decision access, reviewer self-review exclusion, approval and rejection, multiple records for one user, expiry, cancellation, private evidence access and public-path rejection, account-deletion cleanup, database status enforcement, no production mock verification provider, and the frontend status response shape.
- `test_migration_chain.py` — updated the expected revision graph and head, and asserted the new check constraint is present after a full upgrade.
- `conftest.py` — reconciles the disposable test database with the new constraint on setup, because `create_all` does not alter pre-existing tables. No application startup path performs DDL.

Functionality:
- Verification is fail-closed: with no valid reviewer IDs or encryption key, no record or evidence file is created and all reviewer operations return 503; non-allowlisted users receive 403 and unauthenticated access receives 401.
- A user's face and ID trust flags are always computed from the newest final decision for that family, so multiple submissions, rejection, expiry, or cancellation cannot leave stale badges.
- Profile-level status reflects reality: `pending` only while a request is actually pending, `rejected` after a failure, `verified` only when both badges are earned.
- Evidence remains encrypted, private, non-cacheable, and outside public uploads; reviewer-only access preserves its existing security headers.
- Account deletion removes every evidence file referenced by the user's verification records.
- Frontend contracts (`current_status`, verification record statuses, submission and reviewer response fields) are unchanged.

Tests:
- New Phase 4 regression suite: 14 passed, 0 failed.
- Targeted verification/auth/migration/config suite: 97 passed, 7 failed, 1 skipped (19 subtests passed). All seven failures are pre-existing baseline failures in `test_milestone3_auth_profile.py` dating-gating regressions.
- Full backend suite: 661 passed, 20 failed, 2 skipped, 76 subtests passed. The failure set is byte-for-byte identical to the Phase 3 baseline (AI SQLite fixtures, DatingML manifest drift, verification-gated dating tests, and the read-receipt test); no new failure was introduced.
- `alembic upgrade head` applied `b6d1e4f7a9c2` cleanly on both disposable migration databases; `alembic check` reports `No new upgrade operations detected` on both. No production database was contacted.
- `git diff --check` and `python3 -m compileall` passed.

Remaining issues carried into later phases:
- The same 20 pre-existing failures remain and are unrelated to Phase 4; canonical trust-badge gating was not silently changed.
- Production reviewer IDs and the Fernet encryption key remain operator-managed Render secrets; no real value was read, printed, or committed.
- Production migration identity values, backups, and operator authorization remain prerequisites; no production migration, deployment, or destructive operation was performed.
- Render dashboard Auto Deploy still requires an operator check before cutover.

### Phase 5 — AI and DatingML integration

Status: COMPLETE

Files changed:
- `app/ai/memory.py` — removed the eager `sentence_transformers` import, made embedding and reranker model loading lazy and opt-in via `ENABLE_HEAVY_AI`, added a user-scoped lexical fallback when embeddings are disabled, and preserved provider-text sanitization.
- `test_ai_memory_lazy_loading.py` — 4 new regression tests for disabled-by-default loading, lazy one-time loading when enabled, user-scoped memory search without embeddings, and the retained sanitization guard.
- `app/services/dating_ml_model/` — synced the DatingML V3 package from the authoritative deployed tree, including Gemini preference interpretation, standardized Google interest provider, extended preference handling, richer search intent, updated gazetteer/evaluation data, restored repository and service APIs, and their package tests.
- `config.json` and `external_interests.py` — intentionally retain the hardened canonical behavior: synthetic interest weight remains `0.0`, and mock-provider metadata helpers do not weaken consent or validation.
- `app/services/dating_ml_model/service.py` — exposes `check_eligibility` by appending to the class instead of editing the v2.1.0 core prefix, preserving the byte-level append-only regression guard.
- `dating_ml_model.source_manifest.json` — recomputed for the final reviewed package; the exact file-by-file hash guard remains enabled.
- `test_ai_coach_api.py`, `test_ai_notification_state.py`, `test_ai_part2.py`, `test_read_receipts.py` — added the `ProfilePhoto` table to lightweight SQLite fixtures so relationship loads do not fail on a missing table.

Functionality:
- Heavyweight local ML models are no longer imported at backend startup; Render's low-memory default keeps them disabled unless an operator explicitly opts in.
- Memory save, search, and reranking remain functional without embeddings, stay strictly user-scoped, and retain sanitization of provider-supplied text.
- DatingML V3's Gemini/Google preference and search-intent functionality is restored while synthetic interests remain disabled and all consent/validation guards are preserved.
- The original DatingML compatibility engine, golden predictions, and append-only module sections remain byte-identical to the validated v2.1.0 baseline.

Tests:
- New Phase 5 lazy-AI regression suite: 4 passed, 0 failed.
- Targeted AI, memory, DatingML, and fixture suite: 47 passed, 0 failed.
- Full backend suite: 678 passed, 7 failed, 2 skipped, 76 subtests passed. The seven remaining failures are the pre-existing milestone3 tests that expect verification to be a hard feed/swipe gate; canonical trust-badge discovery behavior was deliberately left unchanged.
- `python3 -m compileall` passed for the DatingML package and `app/ai/memory.py`.

Remaining issues carried into later phases:
- The seven pre-existing verification-gating tests remain; changing them would silently reverse the established product decision that verification is a trust badge rather than a hard discovery gate.
- Provider API keys, Gemini/Google credentials, and `ENABLE_HEAVY_AI` remain operator-managed; no real secret was read, printed, or committed.
- No production database, deployment, or provider API was contacted.

### Phase 6 — Security and performance audit

Status: COMPLETE

Files changed:
- `app/main.py` — added a pure ASGI `RequestSizeLimitMiddleware` with a default 32 MiB body cap from `RAAHI_MAX_REQUEST_BYTES`; malformed, negative, declared-oversize, and streamed-oversize bodies now fail with HTTP 413 before routing or file parsing, while valid bodies are replayed intact to downstream handlers.
- `app/database.py` — added bounded SQLAlchemy pooling for server databases via `RAAHI_DB_POOL_SIZE`, `RAAHI_DB_MAX_OVERFLOW`, and `RAAHI_DB_POOL_TIMEOUT`; SQLite test engines keep their existing pool behavior.
- `render.yaml` — declared the three database-pool settings and the request-size cap as non-secret environment values.
- `test_phase6_security_performance.py` — 10 new regression tests covering normal, declared-oversize, malformed-length, streamed-oversize, and replayed bodies; fail-closed integer settings; bounded server pools; SQLite pool exemption; and Render declarations.

Functionality:
- Request bodies are capped before FastAPI routing, JSON parsing, or multipart upload handling; the limit is large enough for the existing 25 MiB attachment and 10 MiB verification-evidence limits.
- Database connection pools are bounded and pre-pinged, with malformed or non-positive settings failing closed at startup instead of silently applying unsafe values.
- Heavy AI models remain unloaded at startup; no consent or verification behavior was changed.

Tests:
- New Phase 6 targeted suite with Render contract tests: 15 passed, 0 failed.
- Full backend suite: 688 passed, 7 failed, 2 skipped, 76 subtests passed. The seven failures are the same pre-existing milestone3 verification-gating tests; no new failure was introduced.
- Full DatingML V3 source suite: 465 passed, 1 skipped.
- `python3 -m compileall` and `git diff --check` passed.

Remaining issues carried into later phases:
- Splitting the 6,389-line `app/main.py` into routers is deferred because it is a high-risk structural refactor and is not required for the security/performance fixes in this phase.
- The seven pre-existing verification-gating tests remain unchanged for the established trust-badge product decision.
- No production database, deployment, provider API, or Render setting was touched.

### Phase 7 — End-to-end integration testing

Status: COMPLETE

Files changed:
- `contracts/frontend_backend_contract.json` — identical shared manifest on the independent `backend` and `frontend` branches, covering 43 HTTP/WebSocket paths used by the Raahi UI.
- `test_phase7_e2e_contract.py` — backend tests that compare the manifest with the live OpenAPI document and WebSocket routes, verify `/health` is live, verify protected feed access returns the frontend-compatible `detail` error contract, and verify `/openapi.json` is served.
- `frontend/package.json` and `frontend/tests/phase7BackendContract.test.ts` — frontend tests that validate the shared manifest, assert every contracted path is referenced by the frontend API layer, and exercise representative feed/swipe/verification wrappers with mocked responses.

Functionality:
- The separated branches now share one explicit API surface definition without merging their code or history.
- Backend route drift is caught against the same manifest the frontend tests consume.
- Frontend wrapper URLs, query parameters, JSON bodies, auth headers, and WebSocket routing are verified in one focused suite.
- No product behavior, verification gating, consent rule, or deployment setting was changed.

Tests:
- Backend Phase 7 targeted suite: 4 passed, 0 failed.
- Frontend Phase 7 targeted suite: 3 passed, 0 failed.
- Full backend suite: 692 passed, 7 failed, 2 skipped, 76 subtests passed. The seven failures remain the pre-existing milestone3 verification-gating tests; no new failure was introduced.
- Full frontend suite: 157 passed, 0 failed; frontend build passed.

Remaining issues carried into later phases:
- The shared contract is intentionally duplicated across the two independent branches; cross-branch identity was verified during Phase 7 and must be rechecked if either side changes.
- The seven pre-existing verification-gating tests remain unchanged for the established trust-badge product decision.
- No production database, deployment, provider API, or Render setting was touched.

### Phase 8 — Deployment configuration verification

Status: COMPLETE

Files changed:
- `render.yaml` — backend web service now tracks `branch: backend` with `rootDir: .`; frontend static site now tracks `branch: frontend` with `rootDir: .`. Manual deployment (`autoDeploy: false`), operator-only migrations, health check, secret injection, and existing public URLs are unchanged.
- `test_render_config.py` — added a regression test asserting both separated branch/rootDir pairs, root-level start and build commands, `dist` publish path, manual deploy, and no automatic Alembic execution.
- `frontend/package.json` and `frontend/tests/phase8DeploymentConfig.test.ts` — new frontend tests for the Vercel-style SPA rewrite, production build/test scripts, and the contracted `VITE_API_BASE_URL` / `VITE_ENABLE_DEMO_MODE` environment variables.

Functionality:
- The committed deployment blueprint now matches the actual repository layout after the frontend/backend split; neither branch contains the other's source tree.
- No Render dashboard setting, secret value, production URL, or deployment was changed. Only the in-repo blueprint file was corrected and tested.
- The frontend remains a static SPA with a catch-all rewrite to `index.html`; the backend remains a manually deployed Python web service with `/health` and no startup DDL or migrations.

Tests:
- Backend deployment/contract targeted suite: 10 passed, 0 failed.
- Frontend deployment targeted suite: 3 passed, 0 failed.
- `npm ci`: 0 vulnerabilities.

Remaining issues carried into later phases:
- Render dashboard Auto Deploy and the actual branch/root directory configured in the Render UI remain operator-verified items; this phase only verifies and corrects the repository blueprint.
- No production database, deployment, or provider API was touched.

### Phase 9 — Final regression testing and documentation

Status: COMPLETE

Verification performed across both independent branches:
- Full backend suite: 693 passed, 7 failed, 2 skipped, 76 subtests passed. The seven failures are the same pre-existing milestone3 verification-gating tests; no new failure was introduced.
- Full DatingML V3 source suite: 465 passed, 1 skipped.
- Full frontend suite: 160 passed, 0 failed; `npm run build` passed; `npm ci` reported 0 vulnerabilities.
- Backend import check: `app.main` imports successfully; request limit is 33,554,432 bytes; pool settings are 5 / 2 / 30; `sentence_transformers` and `torch` are not loaded at startup.
- `python3 -m compileall` passed for `app`, `ml/dating_ml_model`, `legacy_tests`, and the new Phase 6/7 backend test modules.
- Shared Phase 7 contract file is byte-identical on `backend` and `frontend`.
- Cross-contamination scan: no frontend markers on `backend`, no backend markers on `frontend` (the shared `contracts/` manifest is intentional).
- Secret scan: no API keys, tokens, or private keys in either branch tip.
- `git diff --check` clean on both branches.
- Remote tree hashes match the verified local trees for both pushed branches.

Remaining issues carried into later phases:
- BUG-004, the 6,389-line `app/main.py` router split, remains deliberately deferred as a high-risk structural refactor.
- The seven pre-existing verification-gating tests remain unchanged for the established trust-badge product decision.
- Production secrets, Neon identity, Render dashboard settings, migrations, and deployments remain operator-managed; none were accessed or changed.

### Post-Phase 9 hardening — runtime and CI

Status: COMPLETE

Files changed:
- `app/main.py` — added `RequestContextMiddleware` as the outermost HTTP middleware. It validates or generates an `X-Request-ID`, exposes it on `request.state` for logs, and adds baseline security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, Content-Security-Policy, HSTS) to **every** HTTP response, including CORS, 413, and error responses. The existing `/health` contract is unchanged.
- `app/main.py` — added `/health/live` (dependency-free liveness) and `/health/ready` (database reachability plus pool counts, returning 503 on failure). Unhandled-error logs now include the request ID.
- `test_backend_hardening.py` — 8 new regression tests for headers, request-ID echo/validation, route state, liveness, readiness success/failure, and headers on body-size rejection.
- `.github/workflows/backend-ci.yml` and `.github/workflows/frontend-ci.yml` — branch-scoped CI. Backend CI uses an isolated PostgreSQL service, generated disposable Fernet key, compile check, deterministic regression suites, DatingML source suite, startup import check, and cross-branch contract-identity check. Frontend CI runs `npm ci`, build, tests, and the same contract-identity check.
- `render.yaml` health check remains `/health` so deployment probing stays compatible with the existing contract; `/health/ready` is available for deeper monitoring.

Functionality:
- Operators can distinguish "process is up" from "database is ready" and correlate any response or error log with a request ID.
- Browsers receive baseline hardening headers on all API responses without changing any route behavior or gating.
- CI fails on regressions in the deterministic backend suites, DatingML suite, frontend build/tests, or contract drift between branches.
- The full provider-dependent test suite is intentionally not used in CI because it requires operator secrets; it remains the local release checklist.

Tests:
- New backend hardening targeted suite with Phase 6/7/render suites: 28 passed, 0 failed.
- Clean-environment CI simulation (no provider secrets): 88 passed, 1 skipped, 19 subtests passed.
- Full backend suite after changes: 701 passed, 7 failed, 2 skipped, 76 subtests passed. The seven failures remain the known milestone3 verification-gating tests; no new failure was introduced.
- DatingML V3 source suite: 465 passed, 1 skipped.
- Full frontend suite: 160 passed, 0 failed; build passed; `npm ci` reported 0 vulnerabilities.
- Both workflow YAML files parse successfully.

Remaining items:
- S3/R2-backed persistent storage for attachments, profile photos, and verification evidence is still an operator/architecture decision.
- Global per-IP abuse throttling and error tracking (e.g. Sentry) are still not implemented.
- The seven verification-gating test expectations and the `app/main.py` router split remain intentionally deferred.

## Final Phase 1–9 summary

| Phase | Focus | Outcome |
|---|---|---|
| 1 | Foundation hardening | Dependencies pinned; secrets/config externalized; verification fail-closed; manual-deploy blueprint added |
| 2 | Alembic/migration safety | Single authoritative head `f4a7c1e9d2b8`; indexes/constraint aligned; disposable migration guards verified |
| 3 | Auth/OTP/verification hardening | Mock bypass and runtime DDL removed; OAuth redirects allowlisted; one-time codes row-locked; evidence paths stabilized |
| 4 | Verification workflow | Exact status vocabulary enforced; trust flags derived from final decisions; evidence deleted on account deletion |
| 5 | AI and DatingML | Heavy models lazy/opt-in; DatingML V3 restored with consent and append-only guards intact |
| 6 | Security/performance | 32 MiB request cap; bounded DB pools; fail-closed settings; regression tests |
| 7 | End-to-end integration | Shared 43-path contract; OpenAPI/WebSocket/wrapper tests on both branches |
| 8 | Deployment configuration | Blueprint aligned to `backend`/`frontend` branches at root; SPA rewrite and env names verified |
| 9 | Final regression/docs | Full backend, DatingML, and frontend suites verified; integrity scans clean; phases documented |

Overall: Phases 1–9 are complete on the separated `backend` and `frontend` branches, with `main` untouched. The only intentional carry-forward items are the deferred `main.py` router split, the seven known verification-gating test expectations, and operator-managed production configuration.

## Change log

- Phase 0 recorded the baseline and repository verification.
- Phase 1 hardened configuration, verification fail-closed behavior, startup safety, database URL handling, dependency declarations, and the Render blueprint.
- Phase 2 aligned the Alembic chain with ORM metadata and extended migration target/safety testing.
- Phase 3 removed the production auth bypass and runtime DDL, hardened OAuth redirects and one-time codes, and stabilized private evidence paths.
- Phase 4 made verification fail-closed end to end, enforced the status vocabulary, recalculated trust flags from final decisions, fixed evidence cleanup on account deletion, and added regression coverage.
- Phase 5 made heavy AI memory models lazy and opt-in, restored DatingML V3 functionality without weakening consent, preserved the v2.1.0 byte-level guards, and repaired stale lightweight SQLite fixtures.
- Phase 6 capped request bodies, bounded database connection pools, declared the new safe limits in the Render blueprint, and added fail-closed regression coverage.
- Phase 7 added a shared frontend/backend API contract with end-to-end route, wrapper, auth-boundary, and OpenAPI verification on both independent branches.
- Phase 8 aligned the Render blueprint with the separated branches and added deployment config regression tests on both sides.
- Phase 9 completed final regression testing, integrity scans, and the Phase 1–9 documentation summary.
- Post-Phase 9 hardening added request correlation IDs, baseline security headers, live/ready probes, and branch-scoped CI pipelines.
