import { useEffect, useRef, useState, type ReactNode } from 'react'
import { fetchJourney, journeyAction, uploadJourneyPhoto, label, type Journey } from '../api/journey'
import '../styles/profile-photos.css'

export function movePhotoSelection(ids: number[], selected: number[], direction: -1 | 1) {
  const result = [...ids]; const chosen = new Set(selected)
  const positions = direction === -1 ? ids.map((_, i) => i) : ids.map((_, i) => i).reverse()
  for (const index of positions) {
    const adjacent = index + direction
    if (adjacent >= 0 && adjacent < result.length && chosen.has(result[index]) && !chosen.has(result[adjacent])) {
      [result[index], result[adjacent]] = [result[adjacent], result[index]]
    }
  }
  return result
}

export default function ProfilePhotos({ journey, disabled, beforeChange, onChanged, onBusyChange, renderPhoto }: {
  journey: Journey; disabled: boolean; beforeChange: () => Promise<boolean>; onChanged: (value: Journey) => void;
  onBusyChange: (value: boolean) => void; renderPhoto: (url: string, alt: string) => ReactNode
}) {
  const [selected, setSelected] = useState<number[]>([])
  const [files, setFiles] = useState<File[]>([])
  const [operation, setOperation] = useState('add')
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [refreshRequired, setRefreshRequired] = useState(false)
  const running = useRef(false)
  useEffect(() => { setSelected(previous => previous.filter(id => journey.photos.some(photo => photo.id === id))) }, [journey.photos])
  const ids = journey.photos.map(photo => photo.id)
  const locked = disabled || busy
  const apply = async () => {
    if (locked || running.current) return
    if (refreshRequired && operation !== 'refresh') { setError('Refresh saved photos before making another change.'); return }
    if (operation === 'add' && (!files.length || files.length + ids.length > 4)) { setError('Choose one or more photos, up to four photos in total.'); return }
    if (['remove', 'earlier', 'later', 'primary'].includes(operation) && !selected.length) { setError('Select at least one photo first.'); return }
    if (operation === 'primary' && selected.length !== 1) { setError('Select exactly one photo to make primary.'); return }
    if (operation === 'remove' && !window.confirm(`Remove ${selected.length} selected photo${selected.length === 1 ? '' : 's'}?${selected.length === ids.length ? ' Removing all photos hides your profile until you add a photo and publish again.' : ''}`)) return
    running.current = true
    if (!(await beforeChange())) { running.current = false; return }
    setBusy(true); onBusyChange(true); setError(''); setMessage('')
    try {
      if (operation === 'refresh') { onChanged(await fetchJourney()); setRefreshRequired(false); setFiles([]) }
      else if (operation === 'add') {
        for (const file of files) { onChanged(await uploadJourneyPhoto(file, setProgress)); setFiles(previous => previous.filter(item => item !== file)) }
      } else if (operation === 'remove') {
        for (const id of selected) onChanged(await journeyAction(`/photos/${id}`, undefined, 'DELETE'))
        setSelected([])
      } else {
        const order = operation === 'primary' ? [selected[0], ...ids.filter(id => id !== selected[0])] : movePhotoSelection(ids, selected, operation === 'earlier' ? -1 : 1)
        onChanged(await journeyAction('/photos/order', { ids: order }, 'PUT'))
      }
      setMessage(operation === 'refresh' ? 'Saved photos refreshed. Check the list before choosing files again.' : 'Photo changes saved.')
    } catch (failure) {
      setError((failure instanceof Error ? failure.message : 'The photo change could not finish.') + ' Some changes may already be saved. Refresh saved photos and check the list before trying again.')
      setRefreshRequired(true); setOperation('refresh')
    } finally { running.current = false; setBusy(false); onBusyChange(false); setProgress(0) }
  }
  return <section className="profile-photo-manager" aria-label="Manage profile photos">
    <p>Add up to four photos. Select one or several photos, then use the shared controls below. The first photo is your primary photo. Location metadata is removed during upload.</p>
    {journey.review_on_hold && <p>While reviews are on hold, pending photos appear on published profiles with a pending label.</p>}
    {!!ids.length && <label className="photo-select-all"><input type="checkbox" ref={node => { if (node) node.indeterminate = selected.length > 0 && selected.length < ids.length }} disabled={locked} checked={selected.length === ids.length} onChange={e => setSelected(e.target.checked ? ids : [])} />Select all photos</label>}
    <div className="journey-photos">{journey.photos.map((photo, index) => <article key={photo.id} className={selected.includes(photo.id) ? 'photo-is-selected' : ''}>
      <label className="photo-selection"><input type="checkbox" disabled={locked} aria-label={`Select photo ${index + 1}`} checked={selected.includes(photo.id)} onChange={e => setSelected(previous => e.target.checked ? [...previous, photo.id] : previous.filter(id => id !== photo.id))} />
        {renderPhoto(photo.url, `Your photo ${index + 1}`)}<strong>{photo.primary ? 'Primary photo' : `Photo ${index + 1}`}</strong>
      </label><small>{label(photo.status)}</small>{photo.reason && <p>{photo.reason}</p>}
    </article>)}</div>
    <div className="photo-toolbar" role="group" aria-label="Shared photo controls">
      <p role="status">{selected.length} selected · {ids.length} of 4 photos</p>
      <label className="journey-field">Photo action<select aria-label="Photo action" disabled={locked} value={operation} onChange={e => { setOperation(e.target.value); setMessage('') }}>
        <option value="add">Add photos</option><option value="remove">Remove selected photos</option><option value="earlier">Move selected earlier</option><option value="later">Move selected later</option><option value="primary">Make selected photo primary</option><option value="refresh">Refresh saved photos</option>
      </select></label>
      {operation === 'add' && <label className="journey-field">Choose photos<input aria-label="Choose photos" type="file" multiple accept="image/jpeg,image/png,image/webp" disabled={locked || ids.length === 4 || refreshRequired} onChange={e => {
        const chosen = Array.from(e.target.files || []); e.target.value = ''; setError(''); setMessage('')
        if (chosen.length + ids.length > 4) { setFiles([]); setError('You can have up to four profile photos. Choose fewer files or remove existing photos first.'); return }
        if (chosen.some(file => !['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || !file.size || file.size > 10 * 1024 * 1024)) { setFiles([]); setError('Choose non-empty JPEG, PNG or WebP photos, up to 10 MB each.'); return }
        setFiles(chosen)
      }} /><small>{files.length ? files.map(file => file.name).join(', ') : 'Choose one or multiple photos, then Apply.'}</small></label>}
      <button className="journey-primary" disabled={locked || operation === 'add' && (!files.length || ids.length === 4 || refreshRequired)} onClick={() => void apply()}>{busy ? 'Saving photos…' : 'Apply photo action'}</button>
    </div>
    {progress > 0 && <progress aria-label="Upload progress" max={100} value={progress} />}
    {error && <p className="journey-error" role="alert">{error}</p>}{message && <p role="status">{message}</p>}
  </section>
}
