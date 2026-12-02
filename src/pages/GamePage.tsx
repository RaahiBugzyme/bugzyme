import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import { useNavigate, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { sendTextMessage } from '../api/chat'
import {
  createGameChallenge,
  declineGame,
  fetchGame,
  fetchGames,
  gameLabels,
  submitGameAnswers,
  type GameDetail,
  type GameQuestion,
} from '../api/games'
import { LoadingState } from '../components/LoadingState'
import '../styles/games.css'

function errorMessage(cause: unknown, fallback: string) {
  if (cause instanceof ApiError) {
    if (cause.status === 401) return 'Session expire ho gaya. Dobara sign in karo.'
    if (cause.status === 404 || cause.status === 410) return 'Ye game ab available nahi hai.'
    return cause.message || fallback
  }
  return cause instanceof Error ? cause.message : fallback
}

function playTapTone() {
  try {
    if (globalThis.localStorage?.getItem('raahi_setting_gameSounds') === 'false') return
    const AudioCtor = window.AudioContext
      ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!AudioCtor) return
    const context = new AudioCtor()
    const oscillator = context.createOscillator()
    const gain = context.createGain()
    oscillator.type = 'sine'
    oscillator.frequency.value = 560
    gain.gain.setValueAtTime(0.05, context.currentTime)
    gain.gain.exponentialRampToValueAtTime(0.0001, context.currentTime + 0.14)
    oscillator.connect(gain)
    gain.connect(context.destination)
    oscillator.start()
    oscillator.stop(context.currentTime + 0.15)
    oscillator.onended = () => void context.close()
  } catch {
    // Audio is a nice-to-have; never block the game.
  }
}

function resultHeadline(percent: number) {
  if (percent >= 80) return { title: 'Certified vibe match 💫', sub: 'Tum dono ka taste almost same hai.' }
  if (percent >= 50) return { title: 'Solid connection ✨', sub: 'Kuch cheezein same, kuch alag — perfect conversation material.' }
  return { title: 'Opposites attract 😅', sub: 'Tum dono bilkul alag ho, aur wahi interesting hai.' }
}

export default function GamePage() {
  const navigate = useNavigate()
  const { gameId } = useParams()
  const id = Number(gameId)
  const [game, setGame] = useState<GameDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [index, setIndex] = useState(0)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [selected, setSelected] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [declining, setDeclining] = useState(false)
  const [sendingOpener, setSendingOpener] = useState<string | null>(null)
  const [restarting, setRestarting] = useState(false)
  const [nudgeSent, setNudgeSent] = useState(false)
  const advanceTimer = useRef<number | null>(null)

  const load = useCallback(async () => {
    if (!Number.isInteger(id) || id <= 0) {
      setError('Game not found.')
      setLoading(false)
      return
    }
    setLoading(true)
    setError('')
    try {
      setGame(await fetchGame(id))
    } catch (cause) {
      setError(errorMessage(cause, 'Game load nahi ho paya.'))
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => { void load() }, [load])

  useEffect(() => () => {
    if (advanceTimer.current) window.clearTimeout(advanceTimer.current)
  }, [])

  const waitingForPartner = Boolean(
    game && game.status === 'active' && game.my_answered && !game.partner_answered,
  )

  useEffect(() => {
    if (!waitingForPartner) return
    const timer = window.setInterval(() => {
      void fetchGame(id).then(setGame).catch(() => undefined)
    }, 8000)
    return () => window.clearInterval(timer)
  }, [id, waitingForPartner])

  async function submitAll(finalAnswers: Record<string, string>) {
    if (!game) return
    setSubmitting(true)
    setError('')
    try {
      const updated = await submitGameAnswers(
        game.id,
        game.questions.map(question => ({
          question_id: question.id,
          answer: finalAnswers[question.id],
        })),
      )
      setGame(updated)
    } catch (cause) {
      setError(errorMessage(cause, 'Answers submit nahi ho paye. Try again.'))
    } finally {
      setSubmitting(false)
    }
  }

  function choose(question: GameQuestion, value: string) {
    if (!game || selected || submitting) return
    playTapTone()
    setSelected(value)
    const nextAnswers = { ...answers, [question.id]: value }
    setAnswers(nextAnswers)
    advanceTimer.current = window.setTimeout(() => {
      if (index + 1 >= game.questions.length) {
        void submitAll(nextAnswers)
      } else {
        setIndex(current => current + 1)
        setSelected(null)
      }
    }, 260)
  }

  async function skipRound() {
    if (!game || declining) return
    setDeclining(true)
    setError('')
    try {
      setGame(await declineGame(game.id))
    } catch (cause) {
      setError(errorMessage(cause, 'Game decline nahi ho paya.'))
    } finally {
      setDeclining(false)
    }
  }

  async function sendOpener(text: string) {
    if (!game || sendingOpener) return
    setSendingOpener(text)
    setError('')
    try {
      await sendTextMessage(game.chat_id, text)
      navigate(`/conversations/${game.chat_id}`)
    } catch (cause) {
      setError(errorMessage(cause, 'Message send nahi hua.'))
      setSendingOpener(null)
    }
  }

  async function nudgePartner() {
    if (!game || nudgeSent) return
    setNudgeSent(true)
    try {
      await sendTextMessage(game.chat_id, '🎮 Tumhara move hai — game khelo!')
    } catch {
      setNudgeSent(false)
      setError('Nudge send nahi hua. Chat me directly message kar do.')
    }
  }

  async function playAgain() {
    if (!game || restarting) return
    setRestarting(true)
    setError('')
    try {
      const next = await createGameChallenge(game.match_id, game.game_type)
      navigate(`/games/${next.id}`)
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) {
        try {
          const existing = await fetchGames({ matchId: game.match_id })
          const active = existing.games.find(item => item.status === 'active')
          if (active) {
            navigate(`/games/${active.id}`)
            return
          }
        } catch {
          // Show the original error below.
        }
      }
      setError(errorMessage(cause, 'Naya game start nahi ho paya.'))
      setRestarting(false)
    }
  }

  if (loading) return <main className="game-screen"><LoadingState label="Game load ho raha hai…" /></main>

  if (!game) {
    return (
      <main className="game-screen">
        <div className="game-status-card">
          <span className="game-status-emoji" aria-hidden="true">🎮</span>
          <h1>Game nahi mila</h1>
          <p role="alert">{error || 'Ye game exist nahi karta ya tum part nahi ho.'}</p>
          <button type="button" className="game-primary-btn" onClick={() => navigate('/conversations')}>
            Back to chats
          </button>
        </div>
      </main>
    )
  }

  const meta = gameLabels[game.game_type]
  const back = () => navigate(`/conversations/${game.chat_id}`)

  if (game.status === 'completed') {
    const percent = game.score_percent ?? 0
    const headline = resultHeadline(percent)
    const radius = 54
    const circumference = 2 * Math.PI * radius
    return (
      <main className="game-screen game-screen-result">
        <div className="game-confetti" aria-hidden="true">
          {['💖', '✨', '🎉', '💫', '🫶', '⭐'].map((emoji, position) => (
            <span key={emoji} style={{ '--i': position } as CSSProperties}>{emoji}</span>
          ))}
        </div>
        <header className="game-topbar">
          <button type="button" className="game-back" onClick={back} aria-label="Back to chat">←</button>
          <span className="game-topbar-title">{meta.emoji} {meta.title}</span>
          <span className="game-status-pill done">Completed</span>
        </header>

        <section className="game-result-hero">
          <div className="game-score-ring">
            <svg viewBox="0 0 120 120" aria-hidden="true">
              <circle className="game-ring-bg" cx="60" cy="60" r={radius} />
              <circle
                className="game-ring-fill"
                cx="60"
                cy="60"
                r={radius}
                strokeDasharray={circumference}
                strokeDashoffset={circumference * (1 - percent / 100)}
              />
            </svg>
            <div className="game-score-ring-copy">
              <strong>{percent}%</strong>
              <span>same vibe</span>
            </div>
          </div>
          <h1 className="game-result-title">{headline.title}</h1>
          <p className="game-result-sub">{headline.sub}</p>
          <p className="game-result-count">
            <strong>{game.score ?? 0}/{game.total ?? 0}</strong> answers same · {game.partner.name} ke saath
          </p>
        </section>

        {error && <p className="game-error" role="alert">{error}</p>}

        <section className="game-openers">
          <h2>Ek tap me baat shuru karo</h2>
          <div className="game-opener-row">
            {game.icebreakers.map(opener => (
              <button
                key={opener}
                type="button"
                className="game-opener-chip"
                onClick={() => void sendOpener(opener)}
                disabled={sendingOpener !== null}
              >
                {sendingOpener === opener ? 'Sending…' : opener}
              </button>
            ))}
          </div>
        </section>

        <section className="game-answer-list" aria-label="Answer comparison">
          {game.result.map((row, position) => (
            <article key={row.question_id} className={`game-answer-row${row.same ? ' same' : ''}`}>
              <div className="game-answer-prompt">
                <span className="game-answer-index">{String(position + 1).padStart(2, '0')}</span>
                <span>{row.prompt}</span>
                <span className="game-answer-match" aria-label={row.same ? 'Same answer' : 'Different answer'}>
                  {row.same ? '✓ same' : '≠'}
                </span>
              </div>
              <div className="game-answer-pair">
                <span className="game-answer-chip mine">{row.my_label}</span>
                <span className="game-answer-vs">vs</span>
                <span className="game-answer-chip theirs">{row.partner_label}</span>
              </div>
            </article>
          ))}
        </section>

        <div className="game-result-actions">
          <button type="button" className="game-primary-btn" onClick={back}>
            Back to chat 💬
          </button>
          <button type="button" className="game-secondary-btn" onClick={() => void playAgain()} disabled={restarting}>
            {restarting ? 'Starting…' : 'Play again 🎮'}
          </button>
        </div>
      </main>
    )
  }

  if (game.status === 'declined' || game.status === 'expired') {
    return (
      <main className="game-screen">
        <header className="game-topbar">
          <button type="button" className="game-back" onClick={back} aria-label="Back to chat">←</button>
          <span className="game-topbar-title">{meta.emoji} {meta.title}</span>
          <span className="game-status-pill muted">{game.status}</span>
        </header>
        <div className="game-status-card">
          <span className="game-status-emoji" aria-hidden="true">{game.status === 'expired' ? '⏳' : '🙈'}</span>
          <h1>{game.status === 'expired' ? 'Game expire ho gaya' : 'Game decline ho gaya'}</h1>
          <p>
            {game.status === 'expired'
              ? '24 ghante me dono ne nahi khela. Koi pressure nahi — naya round try karo.'
              : `${game.partner.name} ne is round ko skip kiya. Tum koi aur game try kar sakte ho.`}
          </p>
          {error && <p className="game-error" role="alert">{error}</p>}
          <button type="button" className="game-primary-btn" onClick={() => void playAgain()} disabled={restarting}>
            {restarting ? 'Starting…' : 'Start a new game'}
          </button>
          <button type="button" className="game-secondary-btn" onClick={back}>Back to chat</button>
        </div>
      </main>
    )
  }

  if (game.my_answered) {
    return (
      <main className="game-screen">
        <header className="game-topbar">
          <button type="button" className="game-back" onClick={back} aria-label="Back to chat">←</button>
          <span className="game-topbar-title">{meta.emoji} {meta.title}</span>
          <span className="game-status-pill live">Waiting</span>
        </header>
        <div className="game-waiting-card">
          <div className="game-waiting-orbit" aria-hidden="true">
            <span className="game-waiting-avatar">{game.partner.name.slice(0, 1).toUpperCase()}</span>
            <span className="game-waiting-pulse" />
          </div>
          <p className="game-eyebrow">YOUR MOVES ARE IN 🎯</p>
          <h1>{game.partner.name} ka turn hai</h1>
          <p>Tumne saare answers de diye. Jaise hi {game.partner.name} khelega, result dono ko dikh jayega.</p>
          <div className="game-waiting-dots" aria-hidden="true"><span /><span /><span /></div>
          {error && <p className="game-error" role="alert">{error}</p>}
          <button type="button" className="game-primary-btn" onClick={() => void nudgePartner()} disabled={nudgeSent}>
            {nudgeSent ? 'Nudge sent ✓' : 'Nudge in chat 🔔'}
          </button>
          <button type="button" className="game-secondary-btn" onClick={back}>Back to chat</button>
          <p className="game-waiting-foot">Result automatically refresh hoga.</p>
        </div>
      </main>
    )
  }

  const question = game.questions[index]
  if (!question) {
    return (
      <main className="game-screen">
        <div className="game-status-card">
          <h1>Round incomplete</h1>
          <p>Questions load nahi ho paye. Chat me wapas jaake dobara try karo.</p>
          <button type="button" className="game-primary-btn" onClick={back}>Back to chat</button>
        </div>
      </main>
    )
  }
  const progress = Math.round((index / game.questions.length) * 100)
  const isEmoji = game.game_type === 'emoji_battle'

  return (
    <main className={`game-screen game-screen-play${isEmoji ? ' emoji-mode' : ''}`}>
      <header className="game-topbar">
        <button type="button" className="game-back" onClick={back} aria-label="Back to chat">←</button>
        <span className="game-topbar-title">{meta.emoji} {meta.title}</span>
        <span className="game-question-count">{index + 1}/{game.questions.length}</span>
      </header>

      <div className="game-progress-track" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress}>
        <span className="game-progress-fill" style={{ width: `${Math.max(progress, 4)}%` }} />
      </div>

      <section className="game-play-card" key={question.id}>
        <p className="game-eyebrow">TAP ONE · {game.partner.name} ka same sawaal</p>
        <h1 className="game-question">{question.prompt}</h1>

        <div className={`game-options${isEmoji ? ' emoji-grid' : ''}`}>
          {question.options.map(option => (
            <button
              key={option.value}
              type="button"
              className={`game-option${selected === option.value ? ' selected' : ''}`}
              onClick={() => choose(question, option.value)}
              disabled={submitting}
              aria-pressed={selected === option.value}
            >
              <span className="game-option-emoji" aria-hidden="true">{option.emoji}</span>
              {!isEmoji && <span className="game-option-label">{option.label}</span>}
            </button>
          ))}
        </div>

        {error && (
          <div className="game-submit-error" role="alert">
            <span>{error}</span>
            <button type="button" onClick={() => void submitAll(answers)} disabled={submitting}>
              {submitting ? 'Retrying…' : 'Retry submit'}
            </button>
          </div>
        )}
      </section>

      <p className="game-play-foot">
        {submitting ? 'Submitting your answers…' : 'Answers submit hone ke baad hi save hote hain.'}
      </p>

      {game.role === 'invitee' && (
        <button
          type="button"
          className="game-decline-btn"
          onClick={() => void skipRound()}
          disabled={declining || submitting}
        >
          {declining ? 'Skipping…' : 'Not now'}
        </button>
      )}
    </main>
  )
}
