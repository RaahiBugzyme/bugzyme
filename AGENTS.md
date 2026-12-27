# MaiBee operating requirements

The user requires all released functionality, including future additions, to remain available continuously. Preserve this requirement when implementing, testing and deploying changes.

Hosting decision (2026-12-23): the user explicitly declined paid hosting and requested code-based GitHub automation. Keep this free-hosting constraint for future work; do not propose or apply a paid upgrade as an accepted decision. Use best-effort monitoring and application recovery, and state platform availability limits accurately.

Discovery policy decision (2026-12-28): reviews are temporarily on hold at the user's explicit request. RAAHI_REVIEW_HOLD defaults to true; set false to resume upload/completion requirements and approved-photo-only visibility. Adult eligibility, matching choices and explicit member publication confirmation remain required. Pending profile photos may appear on published profiles with accurate review/verification labels; identity documents remain private. Incomplete optional setup and pending verification must not block publication during the hold. Rejected/restricted accounts, blocks, paused profiles and mutual filters remain excluded. On the final setup page, automatically publish eligible profiles only after saved discovery visibility consent (completed Privacy with discoverable=true) or a prior explicit review confirmation. Private/paused profiles remain hidden. Never mark pending identities verified. Published profiles remain editable; changing pending content during the hold does not unpublish them. Members may replace/withdraw their own verification evidence and manage up to four profile photos.

- Treat availability as a feature requirement across authentication/recovery, profiles/photos, discovery, connections/chat/voice, notifications, games, community and verification. Future released features inherit the same requirement.
- Do not rely on GitHub scheduled wake-up requests as the sole availability mechanism. A passing health check does not establish that dependent features work.
- Account for backend idle sleep, database suspension, provider credentials/sender validation/quotas, persistent media and background-job execution. State unresolved dependencies accurately.
- Persist user data and required job state in durable storage. Process-local timers and ephemeral filesystem state alone cannot guarantee recovery after a restart.
- Use bounded readiness waits and reconnection where appropriate. Retry safe reads; do not blindly replay messages, uploads, recovery emails or other mutations. Preserve drafts and make failures actionable.
- Verify affected functionality with meaningful tests and production checks. Distinguish simulated provider delivery, provider acceptance and confirmed delivery. Report undeployed changes and known failures explicitly.
- Keep existing functionality and established user choices. Explicitly paused or unreleased features remain paused until the user requests their activation; this includes V3.3 integration and intentionally disabled providers. Availability is not permission to bypass privacy, consent, moderation, block or age restrictions.
- Honor the user's hosting budget. Do not claim a keep-awake schedule or a single instance provides guaranteed 100% uptime.

See `docs/availability.md` for the current hosting proposal and unresolved production prerequisites.
