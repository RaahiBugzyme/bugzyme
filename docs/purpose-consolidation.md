# Five connection choices

The founder's 24 December 2026 request replaces the original twelve-purpose catalog with Dating, Long-term relationship, Marriage, Friendship and Exploring. All five appear on the purpose screen in every theme. Members can select up to three.

Friendship combines conversations, companionship, travel/adventure, shared activities and learning. Its optional profile fields and scoped filters include travel interests, travel style, travel budget and skills alongside the existing friendship fields. Professional connections and dedicated industry/business/skills-offered/skills-needed fields are removed from active forms and catalogs. Occupation remains an ordinary relationship profile/filter field.

## Existing accounts

On the owner's next draft load, retired social selections collapse into one Friendship selection. Business is removed; a business-only account must choose a new purpose. Original private scoped rules are archived in the database, excluded from API responses, and never silently applied to the broader Friendship category. Common filters remain. Affected members review their choices, lifestyle and preferences before republishing; eligibility checks also exclude unreviewed legacy profiles before their first load.

Historical passes and hides continue to protect discovery choices. Retired connection cards disappear, and existing chat history remains readable without granting fresh messaging consent for a broader purpose. Blocks and normal mutual acceptance rules remain enforced. The woman's Super Like opening-message exception is unchanged.

## Validation

- Frontend unit suite: 189 passed.
- PostgreSQL-backed journey/migration suite: 119 passed, 22 subtests passed, one existing skipped test.
- Browser workflow: onboarding, identity/photo review, publication, mutual acceptance, bidirectional messaging and the Super Like exception passed against an isolated local API.
- Full browser suite: 362 checks passed, including 17 routes at seven widths (320–1440px) in all three themes, with no horizontal document overflow or browser runtime errors. Purpose screenshots were visually reviewed for each theme at 390px.
- Production deployment requires restored Render authentication; the saved credential currently returns HTTP 401.

V3.3 model integration remains paused.
