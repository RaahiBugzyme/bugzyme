# Separate age and verification screens

Registration now opens `/setup/age` to save the member's private birth date and basic identity details. Successful saving opens `/setup/verification`. Resuming setup or opening verification without completed identity details also leads to the age screen.

Verification follows the supplied reference: the “Prove you're real, not AI” heading, a clear-face-photo card, an ID card with College / Work / Govt ID selectors, dashed upload areas, a privacy strip and the full-width continuation button. College and work share one category; government ID and selfie are separate categories. Any two categories satisfy the existing upload requirement. Existing server-side age, privacy, evidence, moderation and discovery rules are retained.

Validation: production build and 197 frontend tests passed. Browser coverage passed for all three themes at 320, 390 and 1280 pixels, including age-to-verification navigation, college/work plus government ID, reload persistence and publication errors. A real isolated local registration saved age details, uploaded selfie plus college ID without government ID, reloaded and continued to theme selection successfully, without browser errors. No production identity documents or test accounts were created.
