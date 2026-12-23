# Six connection choices

Approved by the founder on 24 December 2026:

1. Dating
2. Long-term relationship
3. Marriage
4. Friendship, conversation & learning (also includes companionship)
5. Travel, adventure & activity partner
6. Exploring

All six cards appear immediately in every theme. Members can select up to three. Friendship offers learning skills; Travel offers travel interests, style and budget. Both retain relevant activity and communication filters. Professional connections and dedicated professional fields are removed. Occupation remains an ordinary relationship profile/filter field.

## Existing members

Retired social choices collapse into their corresponding group on the owner's next draft load. Professional-only members must choose a new purpose. The original private scoped rules are archived in the database and excluded from API responses. They are not silently transferred to a broader category. Common filters remain. Affected profiles must review choices, lifestyle and filters before republishing; eligibility also excludes unreviewed retired selections before the owner opens setup. Existing Travel selections require review once because that category now also covers adventure and activities. New Travel selections do not trigger that conversion.

Historical passes follow their corresponding group. Retired connection cards disappear without deleting chat history or granting consent for a different purpose. Blocking and purpose-specific mutual acceptance remain enforced. The woman's Super Like opening-message exception is unchanged. V3.3 integration remains paused.

## Validation and deployment

Frontend tests: 192 passed. PostgreSQL-backed journey/migration tests: 124 passed plus 22 subtests; one existing migration test skipped. New regressions cover six exact choices, distinct Friendship/Travel fields, retired selection rejection, legacy conversion, new Travel drafts, historical pass preservation and removed professional messaging.

Browser suite: 362 checks passed against the isolated API, including onboarding with Friendship/Dating/Travel, identity and photo review, publication, mutual acceptance, bidirectional chat, the woman's Super Like exception, and 17 routes across seven widths (320–1440px) in all three themes. No horizontal document overflow or browser runtime errors. Purpose screenshots at 390px were visually reviewed for all themes.

Production deployment remains unverified. The earlier saved Render credential check returned HTTP 401; the latest deployment-status request timed out connecting to Render.
