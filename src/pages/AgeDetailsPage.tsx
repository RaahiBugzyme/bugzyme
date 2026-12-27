import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { fetchJourney, patchJourney, options, label, text, type Journey } from '../api/journey'
import { BowIcon } from '../components/MatchFlowers'
import '../styles/journey.css'
import '../styles/verification.css'

export default function AgeDetailsPage() {
  const navigate = useNavigate()
  const [journey, setJourney] = useState<Journey | null>(null)
  const [identity, setIdentity] = useState({ display_name: '', date_of_birth: '', gender: '' })
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  useEffect(() => { fetchJourney().then(profile => {
    setJourney(profile)
    setIdentity({ display_name: text(profile.data.identity.display_name), date_of_birth: text(profile.data.identity.date_of_birth), gender: text(profile.data.identity.gender) })
  }).catch(e => setError(e instanceof Error ? e.message : 'Could not load your details.')).finally(() => setLoading(false)) }, [])
  return <main className="journey-shell age-shell"><header className="journey-top"><Link to="/">MaiBee <BowIcon /></Link><Link to="/settings">Settings</Link></header><section className="journey-panel"><p className="journey-eyebrow">YOUR AGE - STEP 1 OF 2</p><h1>Let's start with you.</h1><p>Your full date of birth stays private. Document uploads come next.</p>{error && <p role="alert" className="journey-error">{error}</p>}{loading && <p role="status">Loading your details...</p>}
      {journey && <form className="verification-card" onSubmit={async e => {
        e.preventDefault(); if (busy) return; setBusy(true); setError('')
        try { const saved = await patchJourney(journey.revision, 'identity', { ...journey.data.identity, ...identity }, true); setJourney(saved); navigate('/setup/verification') }
        catch (e) { setError(e instanceof Error ? e.message : 'Could not save your identity details.') }
        finally { setBusy(false) }
      }}><h2>Your age details</h2><p>Save these private details before uploading. You must be 18 or older.</p>
        <label className="journey-field">Display name<input required minLength={2} maxLength={50} value={identity.display_name} onChange={e => setIdentity({ ...identity, display_name: e.target.value })} /></label>
        <label className="journey-field">Date of birth<input required type="date" min="1970-01-01" max={(new Date().getFullYear() - 18) + '-' + String(new Date().getMonth() + 1).padStart(2, '0') + '-' + String(new Date().getDate()).padStart(2, '0')} value={identity.date_of_birth} onChange={e => setIdentity({ ...identity, date_of_birth: e.target.value })} /></label>
        <label className="journey-field">Gender<select aria-label="Gender" required value={identity.gender} onChange={e => setIdentity({ ...identity, gender: e.target.value })}><option value="">Choose an option</option>{options.gender.map(value => <option key={value} value={value}>{label(value)}</option>)}</select></label>
        <button className="journey-primary" disabled={busy || loading}>Save age details</button>
      </form>}
</section></main>
}
