# Matching model audit — 19 December 2026

## Scope and deployment evidence

Reviewed the actual API integration, not only the standalone package capabilities. Last saved successful deployment records show backend `0054989b0bebe10123055f755e2df91a5dae9f80` and frontend `63fa7f8c159fa972ef93ea49210d46bb6d864418`. A fresh Render status request failed DNS resolution, so these records are historical evidence, not a fresh live check. New member preferences, games, communities, durable image storage, and the verification flag correction are local, pending migration/testing/deployment.

## Feed pipeline

1. Require the requester's dating profile and age of at least 18.
2. Exclude the requester, candidates younger than 18, either-direction blocks, and every candidate already swiped by the requester (Like, Pass, or Super Like).
3. Apply both participants' gender and generation/era preferences. `any` is unrestricted for that category.
4. Score candidates only when both members consent to orientation-based matching. The model also requires supported sex/orientation values and mutual directional attraction. Its current sex mapping handles male/female and orientation mapping handles straight/gay/lesbian/bisexual aliases.
5. Profiles lacking consent, or rejected by model eligibility, remain in the feed without scores; model eligibility is therefore a scoring gate, not the same as the feed visibility gate.
6. Sort scored candidates first, then recommendation score, adjusted compatibility, profile completeness, and user ID. Apply pagination after ranking.

Neither missing photos nor incomplete face/ID verification currently excludes adult profiles from discovery. Match creation is controlled by swipe rules, not a compatibility-score threshold.

## What the ranking actually uses

This is a deterministic, weighted compatibility engine with optional per-member swipe-based personalization. It is not a demonstrated, globally trained predictor of relationship success. The integration explicitly labels ranking weights as unvalidated.

| Signal | Configured base weight | Actual application integration |
| --- | ---: | --- |
| Compatibility | 0.50 | Age difference, derived generation, education and profession, when known |
| Location | 0.15 | City-centroid distance when both cities resolve in the bundled gazetteer; no collected precise coordinates |
| Explicit model preferences | 0.15 | Advanced standalone preference objects are not supplied by the live feed adapter |
| Relationship intention | 0.05 | Used when both stored values can be interpreted |
| Swipe behavior | 0.10 | Only with persisted personalization opt-in and sufficient evidence |
| Mutual-interest predictor | 0 | Explicitly disabled by the adapter |
| Search intent | 0.10 | Package supports it, but the adapter supplies only swipe events, not search events |
| Shared interests | 0 | Explicitly zero-weighted by the adapter |

Base weights are relative and do not represent fixed percentages of every result: unavailable signals receive zero effective weight and the remaining weights are normalized. Location, preference and behavioral contributions are also confidence-scaled.

The configuration lists lifestyle, family and attraction categories, but the adapter passes those profile attributes as unknown. Religion and ethnicity scoring are explicitly disabled. Income, language and astrology are excluded. These fields must not be advertised as active scoring signals merely because the standalone package contains code for them.

Age similarity declines with age gap (20 years is the similarity scale, not an API hard age-gap filter). Generation is an exact derived-generation comparison. Education uses mapped level differences. Profession gives full credit for an exact recognized match and partial credit for the same broad profession group. Generation scoring derives from birth data, whereas the separate hard era preference gate uses the stored era field.

Missing compatibility evidence reduces confidence and shrinks the adjusted score toward 50. The frontend displays the raw compatibility score, while ordering uses the combined recommendation score, so displayed percentages need not descend in feed order. A percentage is profile alignment, not a probability of a successful relationship.

## Behavioral learning

Only the authenticated member's persisted Like, Pass and Super Like history is supplied. History candidates must still meet the current SQL eligibility and block gates. Super Likes count positively and Passes negatively. The configuration requires at least 10 distinct decisions and 5 observations for a learned preference feature. Evidence decays with a 30-day half-life; the adapter does not impose a hard history cutoff. No actual messages, voice recordings, conversation quality or date outcomes are fed to this matching adapter.

## Search filters

The search API supports query text, city, profession, relationship intention, interests, minimum/maximum age and era, along with adult, bilateral gender/era and block gates. These are explicit search filters, not proof that the same attributes contribute to ML ranking. The live feed has no configured radius exclusion or live regional/religion preference filter.

The pending optional discovery preferences add city, region, religion, profession and interest restrictions before feed ranking/pagination. Multiple selected values within a category are alternatives; selected categories combine. Go Global disables these optional filters while retaining adult, block and bilateral gender/era safeguards.

## Findings

1. **Incorrect verification badges:** feed adapter hard-coded both verification flags to true. Corrected locally to return stored flags; deployment pending.
2. **Shared-interest ranking inactive:** profile interests exist, but their ranking weight is zero. New interest filtering does not automatically change that ranking weight.
3. **Advanced package features are not all integrated:** explicit model preferences, search-intent evidence, personality and mutual-interest training are not wired into the feed in the way a reader of the package alone might assume.
4. **Limited location coverage:** only city names are mapped. Unknown cities produce no distance signal; a default preferred distance is not a hard radius filter.
5. **Consent and mapping coverage affect scoring:** missing orientation consent and unsupported sex/orientation labels yield unscored profiles rather than a verified mutual-attraction score.
6. **Short stale-score window:** the 60-second recommendation cache key includes candidate IDs, opt-in and event count but not profile-field values. A profile edit can leave scores stale until expiry.
7. **Weights lack outcome validation:** package tests verify behavior and regressions, not predictive quality, fairness, conversion improvement or successful relationships.

## Validation

Ran the integrated package's isolated test suite: **373 passed, 1 skipped**. The skip and a Starlette dependency deprecation warning remain. No production data was modified during this audit. Production connectivity could not be freshly verified because Render DNS lookup failed.
