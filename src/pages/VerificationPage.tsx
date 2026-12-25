import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { fetchJourney, type Journey } from '../api/journey'
import { getVerificationStatus, submitIdVerification, submitFaceVerification, type VerificationStatus } from '../api/verification'
import { BowIcon } from '../components/MatchFlowers'
import '../styles/journey.css'

type Evidence = 'affiliation' | 'government' | 'face'
export default function VerificationPage() {
  const [journey, setJourney] = useState<Journey | null>(null)
  const [status, setStatus] = useState<VerificationStatus | null>(null)
  const [files, setFiles] = useState<Partial<Record<Evidence, File>>>({})
  const [idType, setIdType] = useState<'id_college' | 'id_work'>('id_college')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const reload = async () => {
    setLoading(true)
    try { const [profile, verification] = await Promise.all([fetchJourney(), getVerificationStatus()]); setJourney(profile); setStatus(verification) }
    catch (e) { setError(e instanceof Error ? e.message : 'Verification status could not be loaded.') }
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
    if (!selected || busy || !status?.verification_available || loading) return
    setBusy(true); setError(''); setMessage(''); setProgress(0)
    try {
      if (kind === 'face') await submitFaceVerification(selected, setProgress)
      else await submitIdVerification(kind === 'government' ? 'id_govt' : idType, selected, setProgress)
      setFiles(previous => ({ ...previous, [kind]: undefined }))
      setMessage('Evidence submitted privately. An authorized reviewer must approve it; uploading does not verify your account.')
      await reload()
    } catch (e) { setError(e instanceof Error ? e.message : 'Upload failed. Your selected file is ready to retry.') }
    finally { setBusy(false); setProgress(0) }
  }
  const recordFor = (types: string[]) => status?.verifications.find(record => types.includes(record.verification_type) && record.status !== 'cancelled')
  const affiliation = recordFor(['id_college', 'id_work'])
  const government = recordFor(['id_govt'])
  const face = recordFor(['face'])
  const unavailable = busy || loading || !status?.verification_available
  const fileField = (kind: Evidence, title: string) => <label className="journey-field">{title} · Private
    <input key={`${kind}-${kind === 'affiliation' ? idType : ''}-${files[kind]?.name || ''}`} type="file" accept={kind === 'face' ? 'image/jpeg,image/png,image/webp' : 'image/jpeg,image/png,image/webp,application/pdf'} disabled={unavailable} onChange={e => chooseFile(kind, e.target.files?.[0])} />
    <small>{kind === 'face' ? 'JPEG, PNG or WebP' : 'JPEG, PNG, WebP or PDF'} · up to 10 MB. Encrypted and available only to authorized reviewers; removed under the verification retention policy.</small>
  </label>
  return <main className="journey-shell">
    <header className="journey-top"><Link to="/setup/review">← Profile review</Link><Link to="/settings">Settings</Link></header>
    <section className="journey-panel">
      <p className="journey-eyebrow"><BowIcon /> A SAFER PLACE TO CONNECT</p><h1>Identity verification</h1><p className="journey-notice">Final setup step before profile review. Your choices are already saved. Submit both IDs below, then continue to review; you can return while approval is pending.</p>
      <p>Add your college or office ID and one government ID for private review. Government ID confirms adult eligibility. Profile and photo approval remain separate.</p>
      {error && <p role="alert" className="journey-error">{error}</p>}{message && <p role="status" className="journey-notice">{message}</p>}{loading && <p role="status">Loading your verification status…</p>}
      {journey && status && !journey.data.identity.date_of_birth ? <Link to="/setup/identity">Complete your identity details first</Link> : journey && status && <>
        {!status.verification_available && <p className="journey-notice">Identity review is not configured yet. No evidence will be accepted until the service is available. Your profile draft stays saved.</p>}
        <section aria-labelledby="affiliation-title"><h2 id="affiliation-title">College / Office ID</h2>
          {affiliation?.status === 'passed' ? <p role="status">College / office ID approved.</p> : affiliation?.status === 'pending' ? <p role="status">Your college / office ID is awaiting private review.</p> : <>
            {affiliation?.status === 'failed' && <p className="journey-notice">Your previous college / office ID was not approved. Upload a clear document to retry.</p>}
            <label className="journey-field">ID type<select value={idType} disabled={unavailable} onChange={e => { setIdType(e.target.value as 'id_college' | 'id_work'); setFiles(previous => ({ ...previous, affiliation: undefined })) }}><option value="id_college">College ID</option><option value="id_work">Office ID</option></select></label>
            {fileField('affiliation', idType === 'id_college' ? 'College ID' : 'Office ID')}<button className="journey-primary" disabled={unavailable || !files.affiliation} onClick={() => void upload('affiliation')}>Submit college / office ID</button>
          </>}
        </section>
        <section aria-labelledby="government-title"><h2 id="government-title">Government ID</h2>
          <p className="journey-notice">{government?.status === 'pending' ? 'Your government ID is awaiting a private review.' : journey.government_id_required ? 'Submit one government ID for your current date of birth. A changed date of birth requires a fresh review.' : 'Government ID approved for your current date of birth. Check profile review for adult-assurance and publication status.'}</p>
          {journey.government_id_required && government?.status !== 'pending' && <>{fileField('government', 'Government ID')}<button className="journey-primary" disabled={unavailable || !files.government} onClick={() => void upload('government')}>Submit government ID</button></>}
        </section>
        <details><summary>Optional photo verification</summary><p>A selfie review can add a photo-verification badge. It does not replace government-ID adult review or gallery photo approval.</p>{status.is_face_verified ? <p>Photo verification approved.</p> : face?.status === 'pending' ? <p>Selfie review pending.</p> : <>{fileField('face', 'Selfie')}<button disabled={unavailable || !files.face} onClick={() => void upload('face')}>Submit selfie for review</button></>}</details>
      </>}
      {progress > 0 && <progress max={100} value={progress} aria-label="Evidence upload progress" />}
      <footer className="journey-footer"><button disabled={busy || loading} onClick={() => { setError(''); void reload() }}>Refresh status</button><Link to="/setup/privacy">Back to privacy choices</Link><Link className="journey-primary" to="/setup/review">Continue to profile review</Link></footer>
    </section>
  </main>
}
