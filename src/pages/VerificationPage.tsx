import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { fetchJourney, patchJourney, options, label, text, type Journey } from '../api/journey'
import { getVerificationStatus, submitIdVerification, submitFaceVerification, type VerificationStatus } from '../api/verification'
import { BowIcon } from '../components/MatchFlowers'
import '../styles/journey.css'
import '../styles/verification.css'

type Evidence = 'affiliation' | 'government' | 'face'
export default function VerificationPage() {
  const navigate = useNavigate()
  const [journey, setJourney] = useState<Journey | null>(null)
  const [status, setStatus] = useState<VerificationStatus | null>(null)
  const [files, setFiles] = useState<Partial<Record<Evidence, File>>>({})
  const [idType, setIdType] = useState<'id_college' | 'id_work'>('id_college')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [identity, setIdentity] = useState({ display_name: '', date_of_birth: '', gender: '' })
  const reload = async () => {
    setLoading(true)
    try {
      const [profile, verification] = await Promise.all([fetchJourney(), getVerificationStatus()])
      setJourney(profile); setStatus(verification)
      setIdentity({ display_name: text(profile.data.identity.display_name), date_of_birth: text(profile.data.identity.date_of_birth), gender: text(profile.data.identity.gender) })
    } catch (e) { setError(e instanceof Error ? e.message : 'Verification status could not be loaded.') }
    finally { setLoading(false) }
  }
  useEffect(() => { void reload() }, [])
  const chooseFile = (kind: Evidence, file?: File) => {
    setError(''); setMessage(''); setFiles(previous => ({ ...previous, [kind]: undefined }))
    if (!file) return
    if (file.size > 10 * 1024 * 1024 || file.size === 0) { setError('Choose a non-empty file up to 10 MB.'); return }
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) && !(kind !== 'face' && file.type === 'application/pdf')) { setError(kind === 'face' ? 'Choose a JPEG, PNG or WebP selfie.' : 'Choose a JPEG, PNG, WebP or PDF document.'); return }
    setFiles(previous => ({ ...previous, [kind]: file }))
  }
  const upload = async (kind: Evidence) => {
    const selected = files[kind]
    if (!selected || busy || loading || !status?.verification_available) return
    setBusy(true); setError(''); setMessage(''); setProgress(0)
    try {
      if (kind === 'face') await submitFaceVerification(selected, setProgress)
      else await submitIdVerification(kind === 'government' ? 'id_govt' : idType, selected, setProgress)
      setFiles(previous => ({ ...previous, [kind]: undefined }))
      setMessage('Upload saved privately. Manual document review is currently deferred; this does not award a verified badge.')
      await reload()
    } catch (e) { setError(e instanceof Error ? e.message : 'Upload failed. Your selected file is ready to retry.') }
    finally { setBusy(false); setProgress(0) }
  }
  const requirements = journey?.upload_requirements
  const ready = requirements?.ready === true
  const hasIdentity = Boolean(journey?.completed.includes('identity'))
  const unavailable = busy || loading || !hasIdentity || !status?.verification_available
  const recordFor = (types: string[]) => status?.verifications.find(record => types.includes(record.verification_type))
  const fileField = (kind: Evidence, title: string) => <label className="verification-dropzone">
    <span aria-hidden="true">{kind === 'face' ? '📷' : '📄'}</span>
    <strong>{files[kind]?.name || 'Tap to upload ' + title}</strong>
    <input aria-label={title + ' · Private'} type="file" accept={kind === 'face' ? 'image/jpeg,image/png,image/webp' : 'image/jpeg,image/png,image/webp,application/pdf'} disabled={unavailable} onChange={e => chooseFile(kind, e.target.files?.[0])} />
    <small>{kind === 'face' ? 'JPEG, PNG or WebP' : 'JPEG, PNG, WebP or PDF'} · up to 10 MB</small>
  </label>
  const card = (kind: Evidence, title: string, description: string) => {
    const record = recordFor(kind === 'face' ? ['face'] : kind === 'government' ? ['id_govt'] : ['id_college', 'id_work'])
    const submitted = requirements?.categories.includes(kind)
    return <section className="verification-card" aria-labelledby={kind + '-title'}>
      <h2 id={kind + '-title'}>{title} {submitted && <span className="verification-saved">✓ Uploaded</span>}</h2><p>{description}</p>
      {submitted ? <p role="status">{kind === 'government' ? 'Government ID' : kind === 'face' ? 'Selfie' : 'College / office ID'} saved privately. {record?.status === 'passed' ? 'Approved.' : 'Document review deferred.'}</p> : <>
        {record?.status === 'failed' && <p className="journey-notice">The previous upload is no longer eligible. Please upload a fresh document.</p>}
        {kind === 'affiliation' && <div className="verification-id-types" role="group" aria-label="College or office ID"><button disabled={unavailable} aria-pressed={idType === 'id_college'} onClick={() => { setIdType('id_college'); setFiles(previous => ({ ...previous, affiliation: undefined })) }}>College</button><button disabled={unavailable} aria-pressed={idType === 'id_work'} onClick={() => { setIdType('id_work'); setFiles(previous => ({ ...previous, affiliation: undefined })) }}>Office</button></div>}
        {fileField(kind, kind === 'affiliation' ? idType === 'id_work' ? 'Office ID' : 'College ID' : kind === 'face' ? 'Selfie' : 'Government ID')}
        <button className="journey-primary" disabled={unavailable || !files[kind]} onClick={() => void upload(kind)}>{kind === 'affiliation' ? 'Submit college / office ID' : kind === 'government' ? 'Submit government ID' : 'Submit selfie'}</button>
      </>}
    </section>
  }
  return <main className="journey-shell verification-shell">
    <header className="journey-top"><Link to="/">MaiBee <BowIcon /></Link><Link to="/settings">Settings</Link></header>
    <section className="journey-panel verification-panel">
      <p className="journey-eyebrow">VERIFICATION UPLOADS</p><h1>Prove you're real.</h1>
      <p>Welcome to MaiBee. Upload any two categories: a clear selfie, college / office ID, or government ID.</p>
      <p className="journey-notice">Manual document checks are currently deferred. Successful uploads unlock browsing after your matching choices; they do not prove identity or age and do not grant a verified badge.</p>
      {error && <p role="alert" className="journey-error">{error}</p>}{message && <p role="status" className="journey-notice">{message}</p>}{loading && <p role="status">Loading your saved uploads…</p>}
      {journey && !hasIdentity && <form className="verification-card" onSubmit={async e => {
        e.preventDefault(); if (busy) return; setBusy(true); setError('')
        try { const saved = await patchJourney(journey.revision, 'identity', { ...journey.data.identity, ...identity }, true); setJourney(saved) }
        catch (e) { setError(e instanceof Error ? e.message : 'Could not save your identity details.') }
        finally { setBusy(false) }
      }}><h2>Your age details</h2><p>Save these private details before uploading. You must be 18 or older.</p>
        <label className="journey-field">Display name<input required minLength={2} maxLength={50} value={identity.display_name} onChange={e => setIdentity({ ...identity, display_name: e.target.value })} /></label>
        <label className="journey-field">Date of birth<input required type="date" min="1970-01-01" max={(new Date().getFullYear() - 18) + '-' + String(new Date().getMonth() + 1).padStart(2, '0') + '-' + String(new Date().getDate()).padStart(2, '0')} value={identity.date_of_birth} onChange={e => setIdentity({ ...identity, date_of_birth: e.target.value })} /></label>
        <label className="journey-field">Gender<select aria-label="Gender" required value={identity.gender} onChange={e => setIdentity({ ...identity, gender: e.target.value })}><option value="">Choose an option</option>{options.gender.map(value => <option key={value} value={value}>{label(value)}</option>)}</select></label>
        <button className="journey-primary" disabled={busy || loading}>Save age details</button>
      </form>}
      {status && !status.verification_available && <p className="journey-notice">Uploads are temporarily unavailable. Your profile draft stays saved. Refresh status to retry.</p>}
      {journey && status && <>{card('face', 'Clear Face Photo', 'Upload a clear, close-up selfie. This is private and separate from your public profile photos.')}{card('affiliation', 'College / Office ID', 'Choose your college or office ID. Your document is never shown on your profile.')}{card('government', 'Government ID', 'An optional category for age evidence. Use an ID matching your saved date of birth. A changed date of birth requires a fresh government-ID upload.')}</>}
      <p className="verification-privacy">🔒 Files are encrypted in storage, restricted to authorized reviewers, and removed under the retention policy.</p>
      {progress > 0 && <progress max={100} value={progress} aria-label="Evidence upload progress" />}
      <p role="status">{requirements?.previously_verified ? 'Your previously approved verification is retained.' : (requirements?.count || 0) + ' of 2 required categories uploaded'}{ready ? ' · Ready to continue.' : ' · Choose any two categories.'}</p>
      <footer className="journey-footer"><button disabled={busy || loading} onClick={() => { setError(''); void reload() }}>Refresh status</button><button className="journey-primary" disabled={!ready || busy || loading} onClick={() => navigate(journey?.can_discover ? '/discover' : '/setup/resume')}>I'm real, let me in →</button></footer>
    </section>
  </main>
}
