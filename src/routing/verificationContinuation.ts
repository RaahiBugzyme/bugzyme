/**
 * Only a Vite development build may expose the manual-review continuation.
 * The production gate remains based on the backend's verified status.
 */
export function shouldOfferDevelopmentVerificationContinuation(
  developmentBuild: boolean,
  pendingReview: boolean,
) {
  return developmentBuild && pendingReview
}

/**
 * Skipping only dismisses the verification screen for now. It never grants the
 * verified badge and never unlocks verification-only actions; the badge stays
 * earned through the backend review workflow.
 */
export const verificationSkipDestination = '/discover'
