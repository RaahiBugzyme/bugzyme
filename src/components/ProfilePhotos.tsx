import { useRef, useState, type ReactNode } from 'react'
import { fetchJourney, journeyAction, uploadJourneyPhoto, label, type Journey } from '../api/journey'
import '../styles/profile-photos.css'

export default function ProfilePhotos({ journey, disabled, beforeChange, onChanged, onBusyChange, renderPhoto }: {
  journey: Journey; disabled: boolean; beforeChange: () => Promise<boolean>; onChanged: (value: Journey) => void;
  onBusyChange: (value: boolean) => void; renderPhoto: (url: string, alt: string) => ReactNode
}) {
  const picker = useRef<HTMLInputElement>(null)
  const running = useRef(false)
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [refreshRequired, setRefreshRequired] = useState(false)
  const [selected, setSelected] = useState<number | null>(null)
  const [dragged, setDragged] = useState<number | null>(null)
  const locked = disabled || busy
  const ids = journey.photos.map(photo => photo.id)
  const perform = async (work: () => Promise<void>, refresh = false) => {
    if (locked || running.current || refreshRequired && !refresh) return
    running.current = true
    try {
      if (!(await beforeChange())) return
      setBusy(true); onBusyChange(true); setError(''); setMessage('')
      await work(); setMessage(refresh ? 'Saved photos refreshed. Check your gallery before retrying.' : 'Photo changes saved.')
    } catch (failure) {
      setError((failure instanceof Error ? failure.message : 'The photo change could not finish.') + ' Refresh saved photos before trying again.')
      setRefreshRequired(true)
    } finally { running.current = false; setBusy(false); onBusyChange(false); setProgress(0) }
  }
  const upload = (files: File[]) => {
    if (!files.length) return
    if (files.length + ids.length > 4) { setError('You can have up to four profile photos.'); return }
    if (files.some(file => !['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || !file.size || file.size > 10 * 1024 * 1024)) { setError('Choose JPEG, PNG or WebP photos, up to 10 MB each.'); return }
    void perform(async () => { for (const file of files) onChanged(await uploadJourneyPhoto(file, setProgress)) })
  }
  const move = (from: number, to: number) => {
    if (from === to || from < 0 || to < 0 || to >= ids.length) return
    const order = [...ids]; order.splice(to, 0, order.splice(from, 1)[0])
    void perform(async () => { onChanged(await journeyAction('/photos/order', { ids: order }, 'PUT')) })
  }
  return <section className="profile-photo-manager" aria-label="Manage profile photos">
    <p>Show your best side. Add at least one photo to continue, up to four in total.</p>
    <p className="photo-help">Drag photos to reorder, or select a photo and use the arrows. Your first photo is your main photo.</p>
    <input ref={picker} className="photo-picker" aria-label="Choose photos" type="file" multiple accept="image/jpeg,image/png,image/webp" disabled={locked || refreshRequired || ids.length === 4} onChange={event => { const files = Array.from(event.target.files || []); event.target.value = ''; upload(files) }} />
    <div className="photo-slot-grid">{Array.from({ length: 4 }, (_, index) => {
      const photo = journey.photos[index]
      return photo ? <article key={photo.id} className={`photo-slot${selected === photo.id ? ' is-selected' : ''}`} draggable={!locked && !refreshRequired} onDragStart={event => { setDragged(photo.id); event.dataTransfer.setData('text/plain', String(photo.id)); event.dataTransfer.effectAllowed = 'move' }} onDragEnd={() => setDragged(null)} onDragOver={event => { if (dragged !== null && !locked) event.preventDefault() }} onDrop={event => { event.preventDefault(); if (dragged !== null) move(ids.indexOf(dragged), index); setDragged(null) }}>
        <button className="photo-tile" aria-label={`Select photo ${index + 1}`} aria-pressed={selected === photo.id} disabled={locked || refreshRequired} onClick={() => setSelected(selected === photo.id ? null : photo.id)}>{renderPhoto(photo.url, `Your photo ${index + 1}`)}<span className="photo-position">{index === 0 ? 'Main photo' : index + 1}</span></button>
        <button className="photo-remove" aria-label={`Remove photo ${index + 1}`} disabled={locked || refreshRequired} onClick={() => { if (window.confirm('Remove this photo?' + (ids.length === 1 ? ' Add another photo before continuing or discovering people.' : ''))) void perform(async () => { onChanged(await journeyAction(`/photos/${photo.id}`, undefined, 'DELETE')); setSelected(null) }) }}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 7 10 10M17 7 7 17" /></svg></button>
        <small className="photo-review-label">{label(photo.status)}</small>
      </article> : <button key={'empty-' + index} className="photo-slot photo-add" aria-label={`Add photo ${index + 1}`} disabled={locked || refreshRequired} onClick={() => picker.current?.click()}><svg viewBox="0 0 40 40" aria-hidden="true"><path d="M20 10v20M10 20h20" /></svg><span>Add photo</span></button>
    })}</div>
    {selected !== null && ids.includes(selected) && <div className="photo-reorder" role="group" aria-label="Reorder selected photo"><span>Photo {ids.indexOf(selected) + 1} selected</span><button aria-label="Move photo earlier" disabled={locked || refreshRequired || ids.indexOf(selected) === 0} onClick={() => move(ids.indexOf(selected), ids.indexOf(selected) - 1)}>Move left</button><button aria-label="Move photo later" disabled={locked || refreshRequired || ids.indexOf(selected) === ids.length - 1} onClick={() => move(ids.indexOf(selected), ids.indexOf(selected) + 1)}>Move right</button></div>}
    <p className="photo-count" role="status">{ids.length} of 4 photos {ids.length ? '- Ready to continue' : '- At least one required'}</p>
    {busy && <p role="status">Saving photos...</p>}{progress > 0 && <progress aria-label="Upload progress" max={100} value={progress} />}
    {error && <p className="journey-error" role="alert">{error}</p>}{refreshRequired && <button disabled={locked} onClick={() => void perform(async () => { onChanged(await fetchJourney()); setRefreshRequired(false) }, true)}>Refresh saved photos</button>}{message && <p role="status">{message}</p>}
    <small>Location metadata is removed. Pending photos carry a review label while reviews are on hold.</small>
  </section>
}
