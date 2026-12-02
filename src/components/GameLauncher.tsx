import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { ApiError } from '../api/client'
import { createGameChallenge, fetchGames, gameLabels, type GameType } from '../api/games'
import '../styles/games.css'

interface GameLauncherProps {
  open: boolean
  matchId: number
  partnerName: string
  onClose: () => void
}

export function GameLauncher({ open, matchId, partnerName, onClose }: GameLauncherProps) {
  const navigate = useNavigate()
  const [busyType, setBusyType] = useState<GameType | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return
    setError('')
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKeyDown)
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      document.body.style.overflow = previousOverflow
    }
  }, [open, onClose])

  if (!open) return null

  async function start(gameType: GameType) {
    if (busyType) return
    setBusyType(gameType)
    setError('')
    try {
      const game = await createGameChallenge(matchId, gameType)
      onClose()
      navigate(`/games/${game.id}`)
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) {
        const detail = (cause.payload as { detail?: { game_id?: number } } | null)?.detail
        if (detail?.game_id) {
          onClose()
          navigate(`/games/${detail.game_id}`)
          return
        }
        try {
          const existing = await fetchGames({ matchId })
          const active = existing.games.find(item => item.status === 'active')
          if (active) {
            onClose()
            navigate(`/games/${active.id}`)
            return
          }
        } catch {
          // Fall through to the visible error.
        }
      }
      setError(cause instanceof Error ? cause.message : 'Could not start the game. Try again.')
      setBusyType(null)
    }
  }

  return (
    <div className="game-launcher-overlay" role="dialog" aria-modal="true" aria-label="Choose a game">
      <button type="button" className="game-launcher-backdrop" aria-label="Close game picker" onClick={onClose} />
      <section className="game-launcher-sheet">
        <div className="game-launcher-handle" aria-hidden="true" />
        <header className="game-launcher-head">
          <div>
            <p className="game-launcher-eyebrow">🎮 BREAK THE ICE</p>
            <h2>Play with {partnerName}</h2>
            <p className="game-launcher-sub">Tap only — no typing. Both results are revealed after you both finish.</p>
          </div>
          <button type="button" className="game-launcher-close" onClick={onClose} aria-label="Close game picker">✕</button>
        </header>

        {error && <p className="game-error" role="alert">{error}</p>}

        <div className="game-launcher-grid">
          {(Object.keys(gameLabels) as GameType[]).map(gameType => {
            const meta = gameLabels[gameType]
            return (
              <button
                key={gameType}
                type="button"
                className={`game-launcher-card game-launcher-card-${gameType}`}
                onClick={() => void start(gameType)}
                disabled={busyType !== null}
              >
                <span className="game-launcher-emoji" aria-hidden="true">{meta.emoji}</span>
                <span className="game-launcher-card-copy">
                  <strong>{meta.title}</strong>
                  <span className="game-launcher-tagline">{meta.tagline}</span>
                  <span className="game-launcher-desc">{meta.description}</span>
                </span>
                <span className="game-launcher-cta">
                  {busyType === gameType ? 'Starting…' : 'Challenge →'}
                </span>
              </button>
            )
          })}
        </div>

        <p className="game-launcher-foot">Expires in 24h · Matched users only · Private result</p>
      </section>
    </div>
  )
}
