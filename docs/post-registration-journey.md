# Post-registration journey implementation

Source: `MaiBee_Post_Registration_to_Discovery_User_Stories.docx`, 22 December 2026. Registration/authentication remain in place. The existing era selector saves to the server; `/setup/resume` decides the first unfinished screen from the account draft.

Purpose update (25 December 2026): the founder approved seven choices: Dating, Long-term relationship, Marriage, Friendship & companionship, Conversation & learning, Travel/activities/partner in crime, and Exploring. Keep these familiar concepts without online/offline labels. Professional connections and their dedicated fields remain removed. See [purpose consolidation](purpose-consolidation.md).

## Scope and release boundaries

The V3.3 integration remains paused at the founder's earlier instruction. This release uses explicit bilateral constraints, deterministic preferred-rule ordering and activity ordering. No ML score, success probability, synthetic profile, supervised training or sensitive matching is enabled.

Premium catalogs and expiring server entitlements are implemented; checkout is not provisioned and the UI does not pretend that an upgrade is available. Religion/ethnicity matching stays unavailable pending a separate release decision. Worldwide, safety and ordinary discovery filters are free.

**Verification operations:** the founder-designated existing reviewer account and an evidence encryption key have been configured in production. The private email and key are excluded from this repository. Unapproved accounts can save drafts but cannot publish or discover. Existing members must complete the new review before entering the new discovery flow; legacy verification badges do not automatically assert adult identity. The reviewer cannot approve their own profile or identity evidence.

**Messaging decision:** the founder explicitly retained the woman's Super Like first-message exception. A woman can send one opening text with a Super Like while the purpose-specific invitation is pending. The recipient can read it, and must accept before replying; a second opening message, voice/media uploads, games and other live interactions require acceptance. Men and ordinary Likes do not receive this exception. A Super Like alone does not create a mutual Match record. Blocking, declining and current eligibility still override the exception.

## Story coverage

| Stories | Implementation and verification |
|---|---|
| 14.01 | `/setup/resume`, server theme recovery, existing auth gate. Authentication redirects to server resume. |
| 14.02 | Versioned JSON draft, serialized autosave, explicit completion, optimistic conflicts, retry IDs, answers retained on failure, Back/Continue/optional Skip. Browser regression covers a delayed step-load overwrite race. |
| 14.03 | Shared canonical JSON catalog and existing three CSS themes; reduced-motion styles; same validation and IDs. Browser matrix covers all three themes. |
| 15.01 | Name 2-50, DOB private/adult/date minimum 1970, optional pronouns/self-description; server identity and profile DOB must agree with adult assurance. |
| 15.02 | Four-photo gallery, upload progress, primary ordering/removal/re-upload, actual Pillow decode and size caps, EXIF stripping, authenticated owner previews, durable DB image bytes, reviewer approval/rejection. Only approved images enter public cards. |
| 15.03 | Optional 300-character introduction/prompt, canonical languages, moderation before publication. Edits invalidate approval. |
| 16.01 | Exactly one connection purpose, explicit Exploring, confirmed removal with scoped-filter cleanup and separate private-answer retention. |
| 16.02 | Romantic-only gender choices and reciprocal related-romance opt-in; no inferred defaults. |
| 16.03 | Separate default-off fallback/discoverability, isolated P2 lane, friendship-only invitation consent. |
| 17.01 | Searchable curated interests/activities, caps and canonical validation; custom suggestions private in reviewer queue. |
| 17.02 | Optional multiselect personality/humor; no inference. |
| 17.03 | Optional communication/availability/IANA timezone, availability-sharing consent, no contact-detail fields. |
| 18.01-18.03 | Conditional values, habits and relationship/family goals; learning skills under Friendship and travel fields under Travel/adventure/activity partner. Dedicated business fields removed by the founder's later instruction. Skipped fields remain unknown. |
| 19.01 | Explicit age/language rules, numerical preset confirmation, free verified-photo and recent-activity rules. Theme never sets ages. |
| 19.02-19.03 | Per-purpose catalog tabs, omit/preferred/required/exclude, range restrictions, confirmed reset, editable active rules and server revalidation. Common hard rules cannot be weakened in a purpose tab. |
| 20.01 | Free Worldwide or 1-20,016km radius with presets. Radius requires a server-known, explicitly confirmed approximate city centre. This is not a claim of exact GPS verification. |
| 20.02 | Raw browser location used only to suggest a known city and discarded. City changes/suggestions rate limited; city/distance sharing default off; no exact coordinates/counts in results. |
| 20.03 | Purpose geography inherits common settings unless explicitly overridden; common hard age/language/photo/recency and both parties' constraints remain. |
| 21.01-21.03 | Context-specific advanced catalog, authoritative expiry/dormancy and free deletion; one-time hard search ANDed with saved constraints; no purchase simulation or released sensitive matching. |
| 22.01 | Configured non-self reviewer, approved government-ID review, explicit DOB-bound adult assurance, content/photo approval and safety clearance. Photo badge is separate. Pending accounts save only. |
| 22.02 | Pause/discoverability, independent display consents, personalization off by default, consent UTC/version records, reset/withdrawal, training/sensitive matching disabled. |
| 22.03 | Block/report on public profiles, block in both directions, revocation stops writes, missing/future/30-day inactivity exclusion, opted-in weekly in-app reminders from day seven; no account purge. |
| 23.01 | Public preview and section edit links, public age and approved photo; private DOB/preferences/coordinates and scores omitted. Completion counts actual completed steps. |
| 23.02-23.03 | Atomic idempotent publication, authoritative gates, pending/rejected status, version checks, resume and current-eligibility reactivation. |
| 24.01 | Selected purpose tabs; Dating default only if selected; explicit separate friendship lane. |
| 24.02 | Approved public fields and consented shared-interest labels; no raw ML reasons/scores or private-pool counts. |
| 24.03 | Loading/error/retry/empty, stale-list restart, explicit links to edit filters/choose Worldwide; no automatic relaxation or fake accounts. |
| 24.04 | Scoped LIKE/PASS, social-group pass, global hide, 90-day pass expiry and guarded undo. Irreversible block/hide/match/unmatch cannot be undone through feedback. |
| 24.05 | Pending/accepted/declined/revoked requests, role checks, current-eligibility recheck, one canonical pair/purpose record. Sender invitation plus recipient acceptance required for ongoing chat; founder-authorized woman's Super Like opening-text exception as documented above. P2 stays friendship. |
| 24.06 | Signed actor-bound, pool-fingerprinted 15-minute cursors; changed pool/expiry restarts; no public raw counts. |
| 25.01 | Default-off personalization and real withdrawal/reset. ML remains paused. |
| 25.02 | Authenticated deduplicated scoped P1/P2 events with approved event-time public snapshots only; no private message/sensitive/GPS training. Actual adaptive/supervised learning intentionally deferred with V3.3. |
| 25.03 | Reviewer-only aggregate connection-health metrics with minimum five distinct members; no individual histories or time-on-app objective. Real PostgreSQL retrieval test covers 500 profiles, bounded SQL and duplicate-free pagination. A controlled production pilot and concurrent production-scale load test remain operational follow-up steps. |

## Tests and repeatability

- Frontend: `npm test`; `tests/journey.test.ts` adds canonical theme/purpose combinations, selection limits, optional-section normalization, conditional fields and navigation boundaries.
- Backend: `test_journey.py` contains parameterized unit cases and real PostgreSQL API tests for drafts, consent, image decoding/moderation, publication, bilateral criteria, invitations/chat revocation, cursors, P2, expiry, reminders and durable encrypted evidence. The root backend `conftest.py` requires an explicitly separate PostgreSQL test database and refuses application DB cleanup.
- Browser: real frontend server plus isolated API/PostgreSQL; authenticated test accounts; actual photo/ID uploads; reviewer UI; publish; invite/accept. Responsive matrix covers 320/375/390/430/768/1024/1440px across three themes and all new screens. Results and private local fixtures remain outside Git.
- Migration: additive `a04d86f7c903` follows `e82b64d5a701`; independent local upgrade/downgrade verified existing tables preserved and new column names match ORM. No paused V3.3 migration is included.

Validation recorded on 2026-12-23:

- Frontend: 206 tests passed; TypeScript and Vite build passed.
- Journey backend and migration-chain suite: 139 tests and 22 subtests passed. One fresh full-chain migration test skipped because its separately approved target was unavailable; the independent additive upgrade/downgrade check passed, preserving existing tables and checking ORM column parity.
- Real browser run: 362 checks, zero browser errors, covering all three themes and seven viewport widths. This includes ordinary mutual acceptance and the woman's Super Like opening text, read-only state, recipient acceptance and reply. Private screenshots and detailed results remain in ignored test artifacts.
- The broad legacy backend suite is not green. An earlier run returned 89 failures and 26 errors (736 passes), including pre-existing failures, retired feed/score contract expectations and legacy fixtures without purpose acceptance. Several subsequent fixes and the new scoped suite supersede portions of that run; this is not a claim that all historical tests pass. V3.3 tests and implementation remain paused.

Production release completed on 2026-12-23 (Asia/Kolkata):

- Backend and frontend both live on code commit `f8a5d0314412670f5ce26f23e8c5ca4209e0efdb`.
- Additive production migration `a04d86f7c903` applied; existing public and managed-auth tables preserved.
- Designated existing reviewer and evidence encryption key confirmed configured.
- Backend `/health` returned 200; all three tested journey/reviewer/discovery endpoints rejected anonymous requests with 401.
- Live frontend served the exact tested production bundle `/assets/index-CY3DznpJ.js`. Forty-two anonymous live browser checks across seven widths passed with no horizontal document overflow and no browser errors. Authenticated end-to-end scenarios ran against the isolated real API/PostgreSQL fixture, without impersonating production members.
- Final packaged authenticated browser flow passed all five scenarios with no browser errors, including the Super Like exception without a premature mutual match.

Live site: https://maibee-web.onrender.com. The designated reviewer can sign in normally and open `/review`. This deployment does not resume V3.3, provision checkout, enable sensitive matching or certify the historical backend suite as green.

### Run the real browser workflow

1. Configure `RAAHI_APPLICATION_DATABASE_URL` (the actual app identity, used only for the safety comparison) and a distinct `TEST_DATABASE_URL`. Never use the application DB as the test target.
2. Install normal frontend/backend test dependencies; Edge must be installed for the configured browser channel.
3. Build with `VITE_API_BASE_URL=http://127.0.0.1:5257` and run `python scripts/journey-test-server.py` from the repository root using the backend virtual environment.
4. Run `npm run test:journey:e2e` in another terminal. The fixture server uses an advisory lock to keep PostgreSQL unit-test cleanup from racing the browser run.
5. Stop the fixture server before running backend pytest. Generated access tokens, private evidence and screenshots remain in ignored `test-results/journey`.

The fixture server creates uniquely named synthetic accounts only in the validated test DB; it does not publish sample accounts to production. The browser exercises real HTTP, uploaded image/evidence bytes and two-way chat; it does not intercept API responses.


Verification upload policy (2026-12-26, supersedes the earlier final-step repair): Email/username registration now opens /setup/verification immediately, before theme and questionnaire choices. Phone registration and setup resume use the same entry. The screen follows the supplied card design: clear selfie, college/office ID, and government ID. Any two distinct categories satisfy the upload gate; college and office are one category, and government ID is optional. Private date of birth and gender are saved first to create the profile safely, and the existing 18+ date-of-birth validation remains enforced. A government upload is bound to the submitted DOB; changes require a fresh government upload for that category to count.

Only persisted server evidence or valid prior reviewer decisions count. File selection, failed uploads, rejected/cancelled evidence, another user's evidence and client-supplied verification flags cannot unlock browsing. Existing explicitly approved adult assurance retains access. Pending uploads do not grant verified badges. Evidence retention remains active, so expired uploads may require resubmission. Document checks are deferred for browsing; existing profile/photo publication moderation, restricted accounts, block lists, matching consent and connection-request rules remain enforced. An unpublished eligible member can browse/search approved public profiles and open their details; profile publishing and connection requests remain gated separately. The review page provides a Discover people action and preserves saved drafts.

MaiBee is used on the landing page, navigation and remaining visible brand labels. Stored legacy Raahi landing labels migrate on read. Internal storage keys, event names, existing service URLs and configured support email destinations are retained for compatibility; support links display MaiBee labels.

Validation: 195 frontend tests; 202 backend tests including five upload pair variants and bounded-query discovery; nine browser combinations (three themes, three widths) covering upload counts, persistence, unlocked browsing, publish-status handling and the arrow/flower animation. Real local registration also verifies selfie plus college ID works without government ID and before theme selection.
