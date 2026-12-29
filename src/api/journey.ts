import { apiRequest, uploadForm } from './client.ts'
import catalog from '../../bugzyme-backend/app/resources/journey-catalog.json' with { type: 'json' }
import type { GenerationId } from '../data/generations.ts'

export { catalog }
export type SocialProfile = { platform: string; url: string }
export type Section = Record<string, unknown>
export type Criterion = { mode: 'preferred' | 'required' | 'exclude'; values?: string[]; min?: number; max?: number }
export type Discovery = { mode: 'global' | 'radius'; radius_km?: number; verified_only?: boolean; active_within_days?: number }
export type Preferences = { criteria: Record<string, Criterion>; discovery: Discovery; by_intent: Record<string, { criteria: Record<string, Criterion>; discovery?: Discovery }> }
export type JourneyData = Record<string, Section> & { preferences: Preferences }
export type Photo = { id: number; url: string; primary: boolean; status: string; reason: string | null }
export type CatalogField = { field: string; premium: boolean; enabled: boolean; reason: string | null; modes: Array<Criterion['mode']> }
export interface Journey {
  verification_status?: 'verified' | 'pending' | 'not_submitted';
  review_on_hold?: boolean;
  auto_publish_ready?: boolean;
  can_discover?: boolean;
  upload_requirements?: { categories: string[]; count: number; required: number; government_required: boolean; ready: boolean; previously_verified: boolean };
  revision: number; data: JourneyData; completed: string[]; steps: string[]; next_step: string; needs_theme: boolean;
  published: boolean; paused: boolean; can_publish: boolean; government_id_required: boolean; eligibility_message: string | null; safety_state: string; content_status: string;
  review_reason: string | null; is_reviewer: boolean; premium: boolean; dormant_preferences: boolean; subscription_expired: boolean;
  billing_available: boolean; model_status: string; catalog_version: string; catalogs: Record<string, CatalogField[]>;
  photos: Photo[]; cities: Array<{ id: string; label: string }>; location_source: string | null;
  purpose_update_message?: string | null;
}
export interface Candidate { career?: Record<string, string>; review_pending?: boolean; verification_status?: 'verified' | 'pending' | 'not_submitted'; photo_review_status?: 'approved' | 'pending' | 'no_photo'; social_profile?: SocialProfile | null; user_id: number; name: string; age: number; photos: string[]; photo_url: string; bio: string; prompt: string; city: string | null; pronouns: string | null; languages: string[]; availability: string[]; interests: string[]; shared_interests: string[]; purpose: string; priority: number; reason: string; photo_verified: boolean; distance_band?: string }
export type Feed = { profiles: Candidate[]; next_cursor: string | null; ranking: string; model_status: string }
export type Connection = { social_profile?: SocialProfile | null; id: number; candidate_id: number; name: string; purpose: string; status: string; incoming: boolean; chat_id: number | null; updated_at: string; super_like: boolean; opening_message_sent: boolean }
export const romantic = new Set(['dating', 'long_term', 'marriage'])
export const social = new Set(['friendship', 'friendship_online', 'exploring'])
export const options = catalog.options as Record<string, string[]>
export const languageLabels = catalog.language_labels as Record<string, string>
export const text = (value: unknown) => typeof value === 'string' ? value : ''
export const list = (value: unknown): string[] => Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : []
export const flag = (value: unknown) => value === true
export const label = (value: string) => value === 'education_work' ? 'Education & Work' : languageLabels[value] || value.replace(/_/g, ' ').replace(/^\w/, v => v.toUpperCase())
export const purposeLabel = (id: string) => catalog.purposes.find(p => p.id === id)?.label || label(id)
export const purposeCopy = (id: string, generation: GenerationId) => catalog.purposes.find(p => p.id === id)?.themes[generation === 'millennial' ? 2 : generation === 'zillenial' ? 1 : 0] || purposeLabel(id)
export const heading = (step: string, generation: GenerationId) => (catalog.heading_copy as Record<string, string[]>)[step]?.[generation === 'millennial' ? 2 : generation === 'zillenial' ? 1 : 0] || label(step)
export const blankPreferences = (): Preferences => ({ criteria: {}, discovery: { mode: 'global', verified_only: false }, by_intent: {} })
export function normalizeJourney(value: Journey): Journey {
  const data: JourneyData = { preferences: blankPreferences() }
  for (const step of catalog.steps) data[step] = {}
  Object.assign(data, value.data)
  data.preferences = { ...blankPreferences(), ...value.data.preferences }
  return { ...value, data }
}
export async function fetchJourney() { return normalizeJourney(await apiRequest<Journey>('/api/v1/journey')) }
export async function patchJourney(revision: number, section: string, value: Section | Preferences, complete = false, confirmation = false, retain = false, requestId = crypto.randomUUID().replace(/-/g, '')) {
  return normalizeJourney(await apiRequest<Journey>('/api/v1/journey', { method: 'PATCH', body: JSON.stringify({ request_id: requestId, revision, section, value, complete, confirm_scope_removal: confirmation, retain_private_answers: retain }) }))
}
export async function journeyAction(path: string, body?: unknown, method = 'POST') { return normalizeJourney(await apiRequest<Journey>('/api/v1/journey' + path, { method, body: body === undefined ? undefined : JSON.stringify(body) })) }
export async function uploadJourneyPhoto(file: File, progress: (value: number) => void) { const form = new FormData(); form.append('file', file); return normalizeJourney(await uploadForm<Journey>('/api/v1/journey/photos', form, progress)) }
export const fetchConnections = () => apiRequest<Connection[]>('/api/v1/journey/connections')
export const feedback = (candidate_id: number, purpose: string, priority: number, action: string, event_id = crypto.randomUUID().replace(/-/g, '')) => apiRequest('/api/v1/journey/interactions', { method: 'POST', body: JSON.stringify({ candidate_id, purpose, priority, action, event_id }) })
export const invite = (candidate_id: number, purpose: string, priority: number, request_id = crypto.randomUUID().replace(/-/g, ''), super_like = false) => apiRequest<Connection>('/api/v1/journey/connections', { method: 'POST', body: JSON.stringify({ candidate_id, purpose, priority, request_id, super_like }) })
export const respond = (id: number, action: string) => apiRequest<Connection>(`/api/v1/journey/connections/${id}/respond`, { method: 'POST', body: JSON.stringify({ action }) })

export function toggleSelection(current: string[], value: string, limit = 20) {
  if (current.includes(value)) return { values: current.filter(v => v !== value), error: '' }
  return current.length >= limit ? { values: current, error: `Choose up to ${limit} options. Your previous choices are unchanged.` } : { values: [...current, value], error: '' }
}
export function nextStep(steps: string[], current: string, direction = 1) { return steps[Math.max(0, Math.min(steps.length - 1, steps.indexOf(current) + direction))] || 'welcome' }
export function relevantLifestyle(selected: string[]) {
  const fields = new Set(['values', 'lifestyle', 'profession', 'education', 'work', 'company', 'institute'])
  if (selected.some(v => romantic.has(v))) ['smoking', 'drinking', 'marital_status'].forEach(v => fields.add(v))
  if (selected.some(v => ['long_term', 'marriage'].includes(v))) ['family_goals', 'children', 'diet', 'pets', 'profession', 'education', 'religion', 'ethnicity', 'height', 'body_type'].forEach(v => fields.add(v))
  if (selected.includes('friendship_online')) fields.add('skills')
  if (selected.includes('travel')) ['travel_interests', 'travel_style', 'travel_budget'].forEach(v => fields.add(v))
  return [...fields]
}
