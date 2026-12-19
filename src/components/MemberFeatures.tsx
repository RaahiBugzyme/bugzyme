import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { apiRequest } from '../api/client'
import { useAuth } from '../state/AuthContext'
import '../styles/member-features.css'

export type MemberOptions = { details: { region: string; religion: string; professions: string[]; interests: string[]; languages: string[]; games: string[] }; preferences: { global_discovery: boolean; cities: string[]; regions: string[]; religions: string[]; professions: string[]; interests: string[] } }
export const blankMemberOptions: MemberOptions = { details: { region: '', religion: '', professions: [], interests: [], languages: [], games: [] }, preferences: { global_discovery: true, cities: [], regions: [], religions: [], professions: [], interests: [] } }
const suggestions = ['Books', 'Travel', 'Music', 'Food', 'Fitness', 'Art', 'Technology', 'Board games', 'Movies', 'Gardening', 'Photography', 'Pets']
const errorText = (e: unknown) => e instanceof Error ? e.message : 'Please try again.'

export function MemberDetails({ userId }: { userId: number }) {
  const [details, setDetails] = useState<MemberOptions['details'] | null>(null)
  useEffect(() => { let alive = true; setDetails(null); apiRequest<MemberOptions['details']>(`/api/v1/member/${userId}/details`).then(v => { if (alive) setDetails(v) }).catch(() => {}); return () => { alive = false } }, [userId])
  if (!details || !Object.values(details).some(v => v.length)) return null
  return <section className="member-features"><h2>Interests & more</h2>{Object.entries(details).filter(([, v]) => v.length).map(([key, value]) => <p key={key}><strong>{key[0].toUpperCase() + key.slice(1)}:</strong> {Array.isArray(value) ? value.join(', ') : value}</p>)}</section>
}

function ListField({ label, value, change }: { label: string; value: string[]; change: (value: string[]) => void }) {
  const [text, setText] = useState(value.join(', '))
  useEffect(() => { setText(current => current.split(',').map(v => v.trim()).filter(Boolean).join(', ') === value.join(', ') ? current : value.join(', ')) }, [value])
  return <label>{label}<input maxLength={1600} value={text} placeholder="Separate choices with commas" onChange={e => { setText(e.target.value); change(e.target.value.split(',').map(v => v.trim()).filter(Boolean)) }} /></label>
}

export function MemberOptionsFields({ value, onChange }: { value: MemberOptions; onChange: (v: MemberOptions) => void }) {
  const detail = (key: keyof MemberOptions['details'], item: string | string[]) => onChange({ ...value, details: { ...value.details, [key]: item } })
  return <div className="member-features">
    <h2>More about you</h2><p>Optional details appear on your profile. Share only what you want others to see.</p>
    <label>Region<input value={value.details.region} maxLength={80} onChange={e => detail('region', e.target.value)} /></label>
    <label>Religion<input value={value.details.religion} maxLength={80} onChange={e => detail('religion', e.target.value)} /></label>
    {(['professions', 'interests', 'languages', 'games'] as const).map(key => <ListField key={key} label={key === 'games' ? 'Favourite board games' : key[0].toUpperCase() + key.slice(1)} value={value.details[key]} change={v => detail(key, v)} />)}
    <p>Conversation starters</p><div className="member-chips">{suggestions.map(interest => <button type="button" key={interest} aria-pressed={value.details.interests.includes(interest)} onClick={() => detail('interests', value.details.interests.includes(interest) ? value.details.interests.filter(v => v !== interest) : [...value.details.interests, interest])}>{interest}</button>)}</div>
    <h2>Who you want to meet</h2><p>Choose any values in each category. Selected categories work together. Location uses city names.</p>
    <label className="member-toggle"><input type="checkbox" checked={value.preferences.global_discovery} onChange={e => onChange({ ...value, preferences: { ...value.preferences, global_discovery: e.target.checked } })} />Go global — no optional filters</label>
    {!value.preferences.global_discovery && (['cities', 'regions', 'religions', 'professions', 'interests'] as const).map(key => <ListField key={key} label={key[0].toUpperCase() + key.slice(1)} value={value.preferences[key]} change={v => onChange({ ...value, preferences: { ...value.preferences, [key]: v } })} />)}
  </div>
}

export function PreferencesPage() {
  const [value, setValue] = useState<MemberOptions>(blankMemberOptions)
  const [ready, setReady] = useState(false)
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('')
  useEffect(() => { apiRequest<MemberOptions>('/api/v1/member/preferences').then(v => { setValue(v); setReady(true) }).catch(e => setStatus(errorText(e))) }, [])
  return <main className="member-features member-page"><Link to="/settings">← Settings</Link><h1>Profile & matching preferences</h1>{ready && <form onSubmit={async e => { e.preventDefault(); setBusy(true); try { await apiRequest('/api/v1/member/preferences', { method: 'PUT', body: JSON.stringify(value) }); setStatus('Saved. Your discovery filters are updated.') } catch (e) { setStatus(errorText(e)) } finally { setBusy(false) } }}><MemberOptionsFields value={value} onChange={setValue} /><button disabled={busy}>{busy ? 'Saving…' : 'Save preferences'}</button></form>}<p role="status">{status}</p><Link to="/verification">Identity & photo verification</Link><p><Link to="/community">Interest communities</Link> · <Link to="/conversations">Play board games in chats</Link></p></main>
}

type Game = { id: number; kind: string; players: number[]; turn: number; board: number[]; status: string; winner: number | null; revision: number }
export function ChatGames({ chatId }: { chatId: number }) {
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  const [game, setGame] = useState<Game | null>(null)
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const refresh = useCallback(() => apiRequest<Game[]>(`/api/v1/chats/${chatId}/games`).then(g => setGame(g[0] ?? null)), [chatId])
  useEffect(() => { setGame(null); setOpen(false); setStatus('') }, [chatId])
  useEffect(() => { if (!open) return; let alive = true; const poll = () => { if (alive) void refresh().catch(e => setStatus(errorText(e))) }; poll(); const timer = setInterval(poll, 3000); return () => { alive = false; clearInterval(timer) } }, [open, refresh])
  async function act(path: string, body: unknown) { setBusy(true); setStatus(''); try { setGame(await apiRequest<Game>(`/api/v1/chats/${chatId}/games${path}`, { method: 'POST', body: JSON.stringify(body) })) } catch (e) { setStatus(errorText(e)); void refresh().catch(() => {}) } finally { setBusy(false) } }
  const ownTurn = game?.turn === user?.id
  const mark = (player: number) => player === 0 ? '' : (game?.players[0] === player ? 'X' : 'O')
  return <section className="member-features chat-games"><button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>Board games {open ? '⌃' : '⌄'}</button>{open && <><p>Play together: Tic-tac-toe or Connect Four. Boards update automatically.</p>{(!game || game.status !== 'playing') && <div className="member-chips"><button disabled={busy} onClick={() => void act('', { kind: 'tic-tac-toe' })}>Start Tic-tac-toe</button><button disabled={busy} onClick={() => void act('', { kind: 'connect-four' })}>Start Connect Four</button></div>}{game && <><h3>{game.kind === 'tic-tac-toe' ? 'Tic-tac-toe' : 'Connect Four'}</h3><p role="status">{game.status === 'won' ? (game.winner === user?.id ? 'You won!' : 'Your match won!') : game.status === 'draw' ? 'Draw!' : ownTurn ? `Your turn (${mark(user!.id)})` : 'Waiting for your match…'}</p>{game.kind === 'connect-four' && <div className="game-board seven">{Array.from({ length: 7 }, (_, c) => <button key={c} disabled={busy || !ownTurn || game.status !== 'playing'} onClick={() => void act(`/${game.id}/moves`, { cell: c, revision: game.revision })} aria-label={`Drop in column ${c + 1}`}>↓</button>)}</div>}<div className={`game-board ${game.kind === 'connect-four' ? 'seven' : ''}`} aria-label="Game board">{game.board.map((player, cell) => game.kind === 'tic-tac-toe' ? <button key={cell} aria-label={`Row ${Math.floor(cell / 3) + 1}, column ${cell % 3 + 1}: ${mark(player) || 'empty'}`} disabled={busy || !!player || !ownTurn || game.status !== 'playing'} onClick={() => void act(`/${game.id}/moves`, { cell, revision: game.revision })}>{mark(player) || '·'}</button> : <span key={cell} aria-label={mark(player) || 'empty'}>{mark(player) || '·'}</span>)}</div></>}<p role="alert">{status}</p></>}</section>
}

type Group = { key: string; name: string; joined: boolean }
type Post = { id: number; user_id: number; name: string; body: string }
export function CommunityPage() {
  const [groups, setGroups] = useState<Group[]>([])
  const [selected, setSelected] = useState('')
  const [posts, setPosts] = useState<Post[]>([])
  const [body, setBody] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const refreshGroups = () => apiRequest<Group[]>('/api/v1/communities').then(setGroups)
  useEffect(() => { void refreshGroups().catch(e => setStatus(errorText(e))) }, [])
  const refreshPosts = useCallback(() => apiRequest<Post[]>(`/api/v1/communities/${selected}/posts`).then(setPosts), [selected])
  useEffect(() => { setPosts([]); if (!selected) return; void refreshPosts().catch(e => setStatus(errorText(e))); const timer = setInterval(() => { void refreshPosts().catch(e => setStatus(errorText(e))) }, 10000); return () => clearInterval(timer) }, [selected, refreshPosts])
  async function membership(group: Group) { setBusy(true); try { await apiRequest(`/api/v1/communities/${group.key}/membership`, { method: group.joined ? 'DELETE' : 'PUT' }); if (selected === group.key) setSelected(''); await refreshGroups() } catch (e) { setStatus(errorText(e)) } finally { setBusy(false) } }
  return <main className="member-features member-page"><Link to="/settings">← Settings</Link><h1>Interest communities</h1><p>Meet people through shared interests. Join a group to read and take part.</p>{groups.map(group => <section key={group.key} className="community-group"><h2>{group.name}</h2><div className="member-chips"><button disabled={busy} onClick={() => void membership(group)}>{group.joined ? 'Leave group' : 'Join group'}</button>{group.joined && <button onClick={() => { setSelected(group.key); setStatus('') }}>Open conversations</button>}</div></section>)}{selected && <section><h2>{groups.find(g => g.key === selected)?.name}</h2><form onSubmit={async e => { e.preventDefault(); setBusy(true); try { await apiRequest(`/api/v1/communities/${selected}/posts`, { method: 'POST', body: JSON.stringify({ body }) }); setBody(''); await refreshPosts() } catch (e) { setStatus(errorText(e)) } finally { setBusy(false) } }}><label>Message<textarea required maxLength={2000} value={body} onChange={e => setBody(e.target.value)} /></label><button disabled={busy || !body.trim()}>Post</button></form>{posts.length === 0 && <p>Start the conversation with a question about your shared interest.</p>}{posts.map(post => <article key={post.id} className="community-group"><Link to={`/discover/${post.user_id}`}>{post.name}</Link><p>{post.body}</p></article>)}</section>}<p role="status">{status}</p></main>
}
