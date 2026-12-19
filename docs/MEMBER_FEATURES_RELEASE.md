# Member features release

This release preserves the newer production login readiness/runtime fixes while retaining the mobile chat, theme, notification and flower-animation improvements from the feature branch.

Changes:

- Store profile image bytes transactionally in PostgreSQL; public image URLs stay unchanged. New uploads survive application redeployment. Deleted photo assets cascade with their records.
- Optional region, religion, multiple professions, interests, languages and favourite board games. Public member details never expose private discovery preferences.
- Onboarding and Settings offer city, region, religion, profession and interest filters. Filters execute in SQL before ranking/pagination. Go Global bypasses optional filters while preserving adult/block/gender/era gates.
- Expose Unmatch in the chat safety menu alongside Block and Report. Existing authorization and inactive-match messaging restrictions remain authoritative.
- Persist Tic-tac-toe and Connect Four inside active matched chats. Server-side turns, win/draw rules, row locks and revision checks prevent client-controlled board changes and stale moves. Boards poll every three seconds while open.
- Interest communities support membership, posts, polling and cursor-based API history. Posting requires membership, rejects whitespace-only messages, limits bursts, and filters blocked authors in both directions. Author links open their profile and its safety controls.
- Return actual profile verification flags rather than hard-coded verified badges.
- Keep profile details below the profile image and preserve compact mobile layouts. Chat header actions use a separate row so the member's name remains readable.

Migration `e82b64d5a701` adds five tables; it does not modify existing user, profile, chat or message columns. Exact production database identity and TLS are checked before operator-run Alembic execution. The existing migration guard remains enabled; application startup never performs migrations.

Photo audit: 10 existing photo records referenced files already unavailable on the deployed server; zero originals could be recovered. Members must remove those unavailable entries and upload their original photos again. The profile editor explains this when an image fails.

Validation:

- PostgreSQL member-feature tests, authentication-provider tests and migration-chain checks: 45 passed, 1 skipped, 21 subtests passed.
- Separate empty local test database: new migration upgrade, downgrade, existing-table preservation and ORM column parity passed.
- Frontend unit suite including cold-start readiness checks passed; production build passed.
- Browser flows: preference saving/reload, community join/post/leave, both board games, turn controls and Unmatch passed with synthetic accounts.
- Theme/layout audit: 165 cases passed before final header refinements; final responsive audit and live verification are recorded in the release operator's test artifacts.
- Broad backend suite: 644 passed, 69 failed, 26 errors, 2 skipped. The unchanged baseline has 632 passed, 71 failed, 26 errors, 2 skipped. No new failing test names were introduced. Existing failures include legacy auth fixtures rejected by current validation and AI-provider tests incompatible with the paused runtime. These are not represented as passing checks.

Ranking weights and disabled ML signals are unchanged; new preference filtering does not imply validated matching predictions or enable shared-interest ranking automatically.
