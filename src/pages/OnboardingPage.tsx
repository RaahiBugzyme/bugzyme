import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useParams } from 'react-router'
import { fetchJourney, patchJourney } from '../api/journey'
import { generationThemes, type GenerationId } from '../data/generations'
import { useTheme } from '../state/ThemeContext'
import '../styles/onboarding-flow.css'
import '../styles/match-era.css'

export default function OnboardingPage() {
  const { step } = useParams(); const navigate = useNavigate(); const { generation, setGeneration } = useTheme()
  const [selected, setSelected] = useState<GenerationId>(generation); const [revision, setRevision] = useState<number | null>(null); const [busy, setBusy] = useState(false); const [error, setError] = useState('')
  const load = () => fetchJourney().then(journey => { setRevision(journey.revision); const saved = journey.data.welcome.theme; if (saved === 'genz' || saved === 'zillenial' || saved === 'millennial') { setSelected(saved); setGeneration(saved) } }).catch(e => setError(e instanceof Error ? e.message : 'Could not load your saved theme.'))
  useEffect(() => { void load() }, [])
  if (step !== 'era') return <Navigate to="/setup/resume" replace />
  return <main className="onboarding-flow" data-theme={selected}><div className="onboarding-flow-glow" /><header className="onboarding-flow-header"><Link to="/profile">← My profile</Link><span>{generationThemes[selected].name}</span></header><section className="onboarding-flow-content"><p className="step-label">YOUR LOOK. YOUR ENERGY.</p><h1>Pick your era <span aria-hidden="true">➶</span></h1><p className="onboarding-flow-sub">Choose the energy that feels like you. Your theme changes the design and wording, never your matching preferences.</p>{revision !== null && <><div className="onboarding-choice-grid" role="radiogroup" aria-label="Pick your era">{(Object.keys(generationThemes) as GenerationId[]).map(id => { const theme = generationThemes[id]; return <button key={id} role="radio" aria-checked={selected === id} data-era={id} className={`onboarding-choice era-choice ${selected === id ? 'selected' : ''}`} onClick={() => { setSelected(id); setGeneration(id) }}><span className="match-emoji-wrap-v3" aria-hidden="true">{theme.emoji}</span><span className="match-info-v3"><strong className="match-name-v3">{theme.name}</strong><small className="match-desc-v3">{theme.eraDescription}</small><span className="choice-tags">{theme.eraTags.join(' \u00b7 ')}</span></span><span className="match-radio-v3" aria-hidden="true" /></button> })}</div><button className="onboarding-flow-primary btn-cta" disabled={busy} onClick={async () => { setBusy(true); setError(''); try { await patchJourney(revision, 'welcome', { theme: selected }); navigate('/setup/welcome') } catch (e) { setError(e instanceof Error ? e.message : 'Could not save your theme. Please retry.') } finally { setBusy(false) } }}>{busy ? 'Saving…' : 'Next →'}</button></>}{revision === null && !error && <p role="status">Loading your saved theme…</p>}{error && <p role="alert">{error}<button onClick={() => void load()}>Reload saved theme</button></p>}</section></main>
}
