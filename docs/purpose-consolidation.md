# Seven connection choices

Updated by the founder on 25 December 2026. Preserve the original concepts and group similar activities; do not label cards online/offline:

1. Dating
2. Long-term relationship
3. Marriage
4. Friendship & companionship
5. Conversation & learning (conversation, gaming, sharing ideas and learning together)
6. Travel, activities & partner in crime (trips, adventures, outings and shared activities)
7. Exploring

All seven cards appear immediately in every theme. Members can select up to three. Conversation & learning offers learning skills and communication filters. Friendship retains activity and communication filters. Travel offers travel interests, style and budget. The friendship and conversation choices require their own shared-purpose selections; neither silently implies the other. The separate friendship fallback requires explicit opt-in. Professional connections and dedicated professional fields remain removed. Occupation remains an ordinary relationship profile/filter field.

## Existing members

The catalog is versioned as journey-4. Members with the old combined Friendship choice must explicitly choose their new group before republishing. The old broad choice is removed from active selections and its scoped filters are archived privately; it is not automatically assigned to either group. Common filters remain. Existing journey-3 Travel selections keep their scope. Older retired travel/adventure/activity choices still receive the existing one-time conversion and review. New selections do not trigger repeated conversion.

Historical passes follow their corresponding group. Retired connection cards disappear without deleting chat history or granting consent for a different purpose. Blocking and purpose-specific mutual acceptance remain enforced. The woman's Super Like opening-message exception is unchanged. V3.3 integration remains paused.

## Current validation

Frontend: 196 tests passed; TypeScript and production build passed. PostgreSQL-backed journey, seven-purpose discovery/acceptance/chat, verification and migration tests: 154 passed plus 22 subtests; one existing migration test skipped. Private evidence submissions are independently scoped to college/office and government ID, so both may await review together. The verified-only and adult-review gates remain enforced. Match acceptance triggers the upward arrow and falling-flower animation; ordinary screens use the bow-and-arrow symbol.

## Earlier validation (24 December)

Frontend tests: 192 passed. PostgreSQL-backed journey/migration tests: 124 passed plus 22 subtests; one existing migration test skipped. New regressions cover six exact choices, distinct Friendship/Travel fields, retired selection rejection, legacy conversion, new Travel drafts, historical pass preservation and removed professional messaging.

Browser suite: 362 checks passed against the isolated API, including onboarding with Friendship/Dating/Travel, identity and photo review, publication, mutual acceptance, bidirectional chat, the woman's Super Like exception, and 17 routes across seven widths (320–1440px) in all three themes. No horizontal document overflow or browser runtime errors. Purpose screenshots at 390px were visually reviewed for all themes.

Render access was verified on 25 December. Exact-commit deployment and production checks are tracked in the release record; the validation above does not itself claim deployment is complete.
