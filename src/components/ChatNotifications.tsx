import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { fetchChats, fetchMatches, type ChatSummary, type MatchItem } from '../api/chat'
import { apiRequest, getAuthToken, webSocketUrl } from '../api/client'
import type { Connection } from '../api/journey'
import { useAuth } from '../state/AuthContext'
import { messagePreview } from '../api/chatState'
import { celebrateMatch } from './MatchFlowers'
import './chat-notifications.css'

function enabled() {
  try { return localStorage.getItem('raahi_setting_notifications') !== 'false' }
  catch { return true }
}

export function ChatNotifications() {
  const { user } = useAuth()
  const location = useLocation()
  const currentPath = useRef(location.pathname)
  currentPath.current = location.pathname
  const [open, setOpen] = useState(false)
  const [chats, setChats] = useState<ChatSummary[]>([])
  const [matches, setMatches] = useState<MatchItem[]>([])
  const [requests, setRequests] = useState<Connection[]>([])
  const [reminders, setReminders] = useState<Array<{ id: string; message: string }>>([])
  const [toast, setToast] = useState<{ text: string; chatId: number } | null>(null)
  const [error, setError] = useState('')
  const [refreshVersion, setRefreshVersion] = useState(0)

  useEffect(() => {
    const show = () => setOpen(value => !value)
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') setOpen(false) }
    window.addEventListener('raahi:open-notifications', show)
    window.addEventListener('keydown', close)
    return () => {
      window.removeEventListener('raahi:open-notifications', show)
      window.removeEventListener('keydown', close)
    }
  }, [])

  useEffect(() => { setOpen(false); setToast(null) }, [location.pathname])
  useEffect(() => {
    if (!toast) return
    const timer = window.setTimeout(() => setToast(null), 6000)
    return () => window.clearTimeout(timer)
  }, [toast])

  useEffect(() => {
    const token = getAuthToken()
    if (!user || !token) return
    let alive = true
    let busy = false
    let initialized = false
    let socket: WebSocket | null = null
    let reconnect: number | undefined
    const seenMessages = new Set<number>()
    const seenMatches = new Set<number>()
    setChats([]); setMatches([]); setToast(null); setError('')
    const refresh = async () => {
      if (!alive || busy) return
      busy = true
      try {
        const [nextChats, nextMatches, journeyNotifications] = await Promise.all([fetchChats(), fetchMatches().catch(error => { if (error?.status === 403) return { matches: [] }; throw error }), apiRequest<{ requests: Connection[]; reminders: Array<{ id: string; message: string }> }>('/api/v1/journey/notifications')])
        if (!alive) return
        for (const chat of nextChats) {
          const message = chat.last_message
          if (!message) continue
          if (initialized && !seenMessages.has(message.id) && chat.unread_count > 0
            && message.sender_id !== user.id && enabled()
            && currentPath.current !== `/conversations/${chat.chat_id}`) {
            setToast({ text: `${chat.user.full_name || chat.user.username}: ${messagePreview(message)}`, chatId: chat.chat_id })
          }
          seenMessages.add(message.id)
        }
        for (const match of nextMatches.matches) {
          if (initialized && !seenMatches.has(match.id)) celebrateMatch(match.chat_id)
          if (initialized && !seenMatches.has(match.id) && enabled()) {
            setToast({ text: `New match with ${match.matched_user.full_name || match.matched_user.username || 'a MaiBee member'}. Start chatting!`, chatId: match.chat_id })
          }
          seenMatches.add(match.id)
        }
        initialized = true
        setChats(nextChats); setMatches(nextMatches.matches); setRequests(journeyNotifications.requests); setReminders(journeyNotifications.reminders); setError('')
        window.dispatchEvent(new CustomEvent('raahi:chats-updated', { detail: nextChats }))
      } catch {
        if (alive) setError('Notifications could not be refreshed. Please try again.')
      } finally { busy = false }
    }
    const connect = () => {
      if (!alive) return
      try { socket = new WebSocket(webSocketUrl('/ws', token)) }
      catch { reconnect = window.setTimeout(connect, 5000); return }
      socket.onopen = () => { void refresh() }
      socket.onmessage = event => {
        let payload: { type?: string }
        try { payload = JSON.parse(String(event.data)) } catch { return }
        if (['connection_request', 'message', 'voice_message', 'message_read', 'match_created', 'match_unmatched', 'user_blocked', 'chat_deleted'].includes(payload.type || '')) {
          void refresh()
        }
      }
      socket.onerror = () => socket?.close()
      socket.onclose = event => {
        if (alive && event.code !== 1008) reconnect = window.setTimeout(connect, 5000)
      }
    }
    void refresh()
    connect()
    // Recover missed events and discover matches even when the socket is unavailable.
    const poll = window.setInterval(() => { void refresh() }, 15000)
    const focus = () => { void refresh() }
    window.addEventListener('focus', focus)
    window.addEventListener('raahi:message-sent', focus)
    return () => {
      alive = false
      window.clearInterval(poll); window.clearTimeout(reconnect)
      window.removeEventListener('focus', focus)
      window.removeEventListener('raahi:message-sent', focus)
      socket?.close()
    }
  }, [user?.id, refreshVersion])

  const unread = chats.filter(chat => chat.unread_count > 0)
  const unreadCount = unread.reduce((total, chat) => total + chat.unread_count, 0) + requests.length + reminders.length
  return <>
    <button className="chat-notification-toggle" type="button" onClick={() => setOpen(value => !value)}
      aria-label={`Notifications${unreadCount ? `, ${unreadCount} unread messages` : ''}`}
      aria-expanded={open} aria-controls="chat-notification-inbox">
      🔔{unreadCount > 0 && <span>{unreadCount}</span>}
    </button>
    {toast && <div className="chat-notification-toast" role="status">
      <Link to={`/conversations/${toast.chatId}`}>{toast.text}</Link>
      <button type="button" onClick={() => setToast(null)} aria-label="Dismiss notification">×</button>
    </div>}
    {open && <section id="chat-notification-inbox" className="chat-notification-inbox" aria-label="Notifications">
      <header><strong>Notifications</strong><button type="button" onClick={() => setOpen(false)} aria-label="Close notifications">×</button></header>
      {error && <p role="alert">{error} <button type="button" onClick={() => setRefreshVersion(value => value + 1)}>Retry</button></p>}
      {requests.map(request => <Link key={`request-${request.id}`} to="/matches"><strong>{request.name} sent a connection request</strong><span>Review and choose whether to accept</span></Link>)}
      {reminders.map(reminder => <Link key={reminder.id} to="/setup/resume"><span>{reminder.message}</span></Link>)}
      {unread.map(chat => <Link key={chat.chat_id} to={`/conversations/${chat.chat_id}`}>
        <strong>{chat.user.full_name || chat.user.username} · {chat.unread_count} unread</strong>
        <span>{messagePreview(chat.last_message)}</span>
      </Link>)}
      {matches.slice(0, 10).map(match => <Link key={`match-${match.id}`} to={`/conversations/${match.chat_id}`}>
        <strong>Matched with {match.matched_user.full_name || match.matched_user.username}</strong><span>Open conversation</span>
      </Link>)}
      {!error && unread.length === 0 && matches.length === 0 && requests.length === 0 && reminders.length === 0 && <p>No notifications yet.</p>}
    </section>}
  </>
}
