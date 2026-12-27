# Optional social profile link

Verification includes one optional LinkedIn, Facebook (Meta), Instagram (Meta) or Threads (Meta) profile link. Members choose Private (the default), Public (eligible MaiBee profile viewers), or Connections only (accepted connections). They can edit or remove it from verification, linked from their profile.

The authenticated `PUT /api/v1/journey/social-profile` endpoint saves the link and visibility in the existing persistent journey JSON. Revision checks protect concurrent edits. The server validates HTTPS links against the chosen platform, strips tracking parameters, never fetches the external page, and does not treat a social link as document evidence or verification. No schema migration or provider activation is required.

Other-member profile, discovery and connection responses include the link only when authorized. Pending, declined and revoked requests do not unlock connection-only links; blocks override visibility. Retired connection purposes do not grant access. Private and connection-only links are excluded from the owner's public-profile preview. External links open with `noopener noreferrer` and no referrer.

Validation: 147 backend integration and policy tests and 197 frontend tests passed. Browser checks covered three themes at 320, 390 and 1280 pixels; real isolated registration saved and reloaded every visibility choice, removed the link, and completed document uploads. A separate real API/browser flow verified private and pending links stay hidden, public links display, accepted connections see links on profiles and connection cards, and revocation hides them. Tests use disposable local accounts and never upload production identity documents.

Two older journey test expectations were aligned with the already released adult-draft browsing policy: pending moderation still blocks publication, and migrated purpose choices must be loaded before checking the cleared-purpose gate. Application browsing policy was not changed for this feature.
