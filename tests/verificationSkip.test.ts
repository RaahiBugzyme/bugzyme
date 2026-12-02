import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { verificationSkipDestination } from '../src/routing/verificationContinuation.ts'
import { isVerificationApproved } from '../src/routing/onboardingDestination.ts'
import type { DatingProfile } from '../src/api/datingProfile.ts'
import type { VerificationStatus } from '../src/api/verification.ts'

const verificationPage = readFileSync(
  new URL('../src/pages/VerificationPage.tsx', import.meta.url),
  'utf8',
)

test('Verification skip: final skip destination returns to browsing', () => {
  assert.equal(verificationSkipDestination, '/discover')
  assert.match(verificationPage, /className="verification-skip-link"/)
  assert.match(verificationPage, /Skip for now/)
  assert.match(verificationPage, /navigate\(verificationSkipDestination\)/)
})

test('Verification skip: skipping a step advances without submitting evidence', () => {
  assert.match(verificationPage, /skipCurrentStep|handleSkip/)
  assert.doesNotMatch(verificationPage, /onClick=\{[^}]*submitFaceVerification[^}]*Skip for now/)
  assert.doesNotMatch(verificationPage, /onClick=\{[^}]*submitIdVerification[^}]*Skip for now/)
})

test('Verification skip: per-step wizard keeps skip available on each step', () => {
  assert.match(verificationPage, /Skip for now/)
  assert.match(verificationPage, /handleSkip/)
  assert.match(verificationPage, /setStep\(\(current\) => current \+ 1\)/)
})

test('Verification skip: skipping does not grant the verified badge', () => {
  const profile: DatingProfile = {
    id: 1,
    user_id: 10,
    full_name: 'Test',
    age: 22,
    date_of_birth: '2002-01-01',
    gender: 'prefer_not_to_say',
    city: 'Mumbai',
    era: 'genz',
    vibe_tag: 'chill',
    target_gender_preference: 'any',
    match_era_preference: 'any',
    is_face_verified: false,
    is_id_verified: false,
    verification_status: 'unverified',
    photos: [],
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  }

  const status: VerificationStatus = {
    verifications: [],
    current_status: 'unverified',
    is_face_verified: false,
    is_id_verified: false,
    verification_available: true,
  }

  assert.equal(isVerificationApproved(profile, status), false)
})
