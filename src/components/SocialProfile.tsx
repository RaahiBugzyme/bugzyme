import { useEffect, useState } from 'react'
import { apiRequest } from '../api/client'
import { normalizeJourney, text, type Journey } from '../api/journey'

const platforms: Record<string, string> = { linkedin: 'LinkedIn', facebook: 'Facebook (Meta)', instagram: 'Instagram (Meta)', threads: 'Threads (Meta)' }

export function SocialProfileLink({ profile }: { profile: unknown }) {
  const value = profile && typeof profile === 'object' ? profile as Record<string, unknown> : {}
  const url = text(value.url)
  return url.startsWith('https://') && platforms[text(value.platform)] ? <a className="social-profile-link" href={url} target="_blank" rel="noopener noreferrer nofollow" referrerPolicy="no-referrer">{platforms[text(value.platform)]} profile ↗</a> : null
}

export function SocialProfileEditor({ journey, disabled, onSaved }: { journey: Journey; disabled: boolean; onSaved: (value: Journey) => void }) {
  const [platform, setPlatform] = useState('linkedin')
  const [url, setUrl] = useState('')
  const [visibility, setVisibility] = useState('private')
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const load = () => {
    const saved = journey.data.social_profile || {}
    setPlatform(text(saved.platform) || 'linkedin'); setUrl(text(saved.url)); setVisibility(text(saved.visibility) || 'private'); setDirty(false)
  }
  useEffect(() => { if (!dirty) load() }, [journey.revision])
  const changed = () => { setDirty(true); setMessage(''); setError('') }
  return <form className="verification-card social-profile-editor" onSubmit={async event => {
    event.preventDefault(); if (saving || disabled) return
    setSaving(true); setError(''); setMessage('')
    try {
      const saved = normalizeJourney(await apiRequest<Journey>('/api/v1/journey/social-profile', { method: 'PUT', body: JSON.stringify({ revision: journey.revision, platform, url, visibility }) }))
      setUrl(text(saved.data.social_profile.url)); setDirty(false); onSaved(saved)
      setMessage(url.trim() ? 'Social profile link and visibility saved.' : 'Social profile link removed.')
    } catch (error) { setError(error instanceof Error ? error.message : 'Could not save your social link. Your changes are ready to retry.') }
    finally { setSaving(false) }
  }}>
    <h2>Social profile link <small>Optional</small></h2>
    <p>Add LinkedIn or a Meta profile. This link does not count toward your two uploads or grant verification.</p>
    <label className="journey-field">Social platform<select aria-label="Social platform" disabled={disabled || saving} value={platform} onChange={e => { changed(); setPlatform(e.target.value) }}>{Object.entries(platforms).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
    <label className="journey-field">Social profile URL<input aria-label="Social profile URL" type="url" maxLength={500} placeholder="https://www.linkedin.com/in/your-name" value={url} disabled={disabled || saving} onChange={e => { changed(); setUrl(e.target.value) }} /><small>Leave empty and save to remove your link.</small></label>
    <label className="journey-field">Who can see this link?<select aria-label="Who can see this link?" disabled={disabled || saving} value={visibility} onChange={e => { changed(); setVisibility(e.target.value) }}><option value="private">Private — only me</option><option value="public">Public — anyone who can view my MaiBee profile</option><option value="connections">Connections only — accepted connections</option></select></label>
    <p>Your visibility choice applies when you save. Private is the default.</p>
    {error && <p className="journey-error" role="alert">{error}</p>}{message && <p role="status">{message}</p>}
    <button className="journey-primary" disabled={disabled || saving || !dirty}>{saving ? 'Saving link…' : 'Save social link'}</button>{dirty && <button type="button" disabled={saving || disabled} onClick={() => { load(); setError(''); setMessage('Loaded the saved link.') }}>Load saved link</button>}
  </form>
}
