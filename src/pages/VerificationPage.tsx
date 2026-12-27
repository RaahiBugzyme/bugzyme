import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { fetchJourney, type Journey } from '../api/journey'
import { getVerificationStatus, removeVerification, submitIdVerification, submitFaceVerification, type VerificationStatus } from '../api/verification'
import { BowIcon } from '../components/MatchFlowers'
import { SocialProfileEditor } from '../components/SocialProfile'
import '../styles/journey.css'
import '../styles/verification.css'

type Evidence = 'affiliation' | 'government' | 'face'
export default function VerificationPage() {
  const navigate = useNavigate()
  const [journey, setJourney] = useState<Journey | null>(null)
  const [status, setStatus] = useState<VerificationStatus | null>(null)
  const [files, setFiles] = useState<Partial<Record<Evidence, File>>>({})
  const [idType, setIdType] = useState<'id_college' | 'id_work' | 'id_govt'>('id_college')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const reload = async () => {
    setLoading(true)
    try {
      const [profile, verification] = await Promise.all([fetchJourney(), getVerificationStatus()])
      setJourney(profile); setStatus(verification)
      if (!profile.completed.includes('identity')) navigate('/setup/age', { replace: true })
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
      await reload(); setReplacing(null)
    } catch (e) { setError(e instanceof Error ? e.message : 'Upload failed. Your selected file is ready to retry.') }
    finally { setBusy(false); setProgress(0) }
  }
  const requirements = journey?.upload_requirements
  const ready = requirements?.ready === true
  const hasIdentity = Boolean(journey?.completed.includes('identity'))
  const unavailable = busy || loading || !hasIdentity || !status?.verification_available
  const [replacing, setReplacing] = useState<Evidence | null>(null)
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
      {submitted && <p role="status">{kind === 'government' ? 'Government ID' : kind === 'face' ? 'Selfie' : 'College / office ID'} saved privately. {record?.status === 'passed' ? 'Approved.' : 'Document review deferred.'}</p>}{submitted && <div className="journey-action-group"><button disabled={unavailable} onClick={() => setReplacing(kind)}>Replace upload</button>{record && <button disabled={unavailable} onClick={async () => { if (!window.confirm('Remove this private verification upload? Any verification based on it will be withdrawn.')) return; setBusy(true); setError(''); try { const removed = await removeVerification(record.id); await reload(); setMessage(removed.evidence_deletion_pending ? 'Upload withdrawn. Evidence cleanup is pending.' : 'Private upload removed. You can add another at any time.'); setReplacing(null) } catch (e) { setError(e instanceof Error ? e.message : 'Could not remove the upload.') } finally { setBusy(false) } }}>Remove upload</button>}</div>}{(!submitted || replacing === kind) && <>
        {record?.status === 'failed' && <p className="journey-notice">The previous upload is no longer eligible. Please upload a fresh document.</p>}
        {fileField(kind, kind === 'affiliation' ? idType === 'id_work' ? 'Office ID' : 'College ID' : kind === 'face' ? 'Selfie' : 'Government ID')}
        <button className="journey-primary" disabled={unavailable || !files[kind]} onClick={() => void upload(kind)}>{kind === 'affiliation' ? 'Submit college / office ID' : kind === 'government' ? 'Submit government ID' : 'Submit selfie'}</button>
      </>}
    </section>
  }
  return <main className="journey-shell verification-shell">
    <header className="journey-top"><Link to="/">MaiBee <BowIcon /></Link><Link to="/settings">Settings</Link></header>
    <section className="journey-panel verification-panel">
      <div className="verification-heading"><p className="journey-eyebrow">Verification Required</p><span aria-label="Step 2 of 2">● ●</span></div><h1>Prove you're real,<br />not AI 🛡️</h1>
      <p>Welcome to MaiBee. Upload any two categories: a clear selfie, college / office ID, or government ID.</p>
      <p className="journey-notice">Manual document checks are currently deferred. Uploads do not prove identity or age and do not grant a verified badge.</p>
      {error && <p role="alert" className="journey-error">{error}</p>}{message && <p role="status" className="journey-notice">{message}</p>}{loading && <p role="status">Loading your saved uploads…</p>}
      {status && !status.verification_available && <p className="journey-notice">Uploads are temporarily unavailable. Your profile draft stays saved. Refresh status to retry.</p>}
      {journey && status && <>{card('face', 'Clear Face Photo', 'Upload a clear, close-up selfie. This is private and separate from your public profile photos.')}
      <section className="verification-id-card" aria-label="ID Verification"><h2>🪪 ID Verification</h2><p>Work / College / Govt ID. Saved privately and never shown on your profile.</p>
        <div className="verification-id-types" role="group" aria-label="ID type">{(['id_college', 'id_work', 'id_govt'] as const).map(type => <button key={type} disabled={unavailable} aria-pressed={idType === type} onClick={() => { if (idType !== type && type !== 'id_govt') setFiles(previous => ({ ...previous, affiliation: undefined })); setIdType(type) }}>{type === 'id_college' ? 'College' : type === 'id_work' ? 'Work' : 'Govt ID'}{requirements?.categories.includes(type === 'id_govt' ? 'government' : 'affiliation') ? ' \u2713' : ''}</button>)}</div>
        {idType === 'id_govt' ? card('government', 'Government ID', 'For age evidence, use an ID matching your saved date of birth.') : card('affiliation', 'College / Office ID', 'College and office documents count as one upload category.')}
      </section></>}
      {journey && <SocialProfileEditor journey={journey} disabled={busy || loading} onSaved={setJourney} />}
      <p className="verification-privacy">🔒 Documents stay private regardless of your social link visibility. Files are encrypted in storage, restricted to authorized reviewers, and removed under the retention policy.</p>
      {progress > 0 && <progress max={100} value={progress} aria-label="Evidence upload progress" />}
      <p role="status">{requirements?.previously_verified ? 'Your previously approved verification is retained.' : journey?.review_on_hold ? 'Verification is optional while reviews are on hold.' : (requirements?.count || 0) + ' of 2 required categories uploaded'}{ready ? ' · Ready to continue.' : ' · Choose any two categories.'}</p>
      <footer className="journey-footer"><Link to="/setup/age">{"\u2190"} Age details</Link><button disabled={busy || loading} onClick={() => { setError(''); void reload() }}>Refresh status</button><button className="journey-primary" disabled={(!ready && !journey?.review_on_hold) || busy || loading} onClick={() => navigate(journey?.can_discover ? '/discover' : '/setup/resume')}>I'm real, let me in →</button></footer>
    </section>
  </main>
}
