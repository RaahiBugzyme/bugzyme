# Direct photo grid and mandatory first photo

The photo page now uses four direct slots: tap an empty slot to choose one or multiple files, upload immediately, remove with ×, and drag to reorder. Selecting a photo exposes accessible earlier/later controls. The first position is the main photo. The old action selector, selection checkboxes and Apply button are removed. Failed mutations require a saved-state refresh before another change; uploads are not automatically replayed.

At least one usable profile photo is required to complete the Photos step, browse discovery and publish. The backend enforces the rule, including direct API calls, and the UI disables continuation for an empty gallery. Pending photos count while reviews are on hold; rejected photos do not. Removing the final photo hides the profile and blocks discovery and continuation until another usable photo is uploaded. The four-photo maximum and private identity documents remain unchanged.

The optional age-preset dropdown and its browser confirmation have been removed. Era/theme continues to control appearance. Existing explicit age preferences are preserved and can be edited through the normal Age criterion.

A read-only production audit found empty feeds caused by the absence of eligible published candidates among the small profile population, including incomplete and unpublished drafts. No member data, filters or publication choices were changed. The empty state now distinguishes an empty eligible feed from an API failure and explains that matching purpose and mutual preferences still apply. Eligible fresh profiles were tested discovering and being discovered through the real local backend.

Validation: 198 frontend tests and 134 backend tests passed. Real isolated browser tests cover immediate multi-file upload, the one-photo continuation gate, reorder/remove, mobile/desktop layout, removing the final photo, saved career/era edits and a newly created profile publishing and discovering an eligible candidate. Production checks do not create accounts or upload identity documents.
