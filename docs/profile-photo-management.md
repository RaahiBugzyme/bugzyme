# Editable profiles and shared photo controls

The profile page exposes direct edit links for photos, education/work, and era/theme, alongside the other editable sections. The existing optional education, profession, job title, company and institute fields remain available during creation and editing for every connection purpose. Their individual sharing consents and premium filter rules are unchanged. Career fields appear first on the Lifestyle screen.

Era changes opened from the profile save to the account and return to the profile. New-member era selection continues into setup as before. Existing Settings theme persistence is retained.

The photo screen uses selectable cards and one shared action selector and Apply button. Members can select one or multiple files for upload, select one or several existing photos for removal or movement, and select exactly one to make primary. No photo card has its own action buttons. Moving a selection preserves its relative order. The maximum remains four photos. All actions use existing authenticated owner-only APIs; verification documents and verification controls are unchanged.

Uploads and removals run sequentially within the selected batch and preserve each confirmed result. Failed mutations are not automatically replayed: the screen requires a refresh of saved photos before another change. Removing all photos retains the existing server behavior of hiding the profile until a photo is added and the profile is published again.

Validation: 198 frontend tests and the production build passed. Real local API/browser tests edited a published profile, uploaded multiple files without duplicating a rapid double click, reordered a selected group, changed primary photo, removed multiple photos, enforced the four-photo limit, recovered from an injected network failure through refresh, persisted career and era changes, and checked removal of every photo hides the profile. The shared controls had no horizontal overflow at 320, 390 and 1280 pixels. Test accounts and images were isolated locally.
