import { useEffect, useRef, useState, type CSSProperties } from 'react'
import './match-flowers.css'

export function BowIcon({ className = '' }: { className?: string }) {
  return <svg className={`bow-icon ${className}`} viewBox="0 0 80 80" fill="none" aria-hidden="true">
    <path d="M28 8Q78 40 28 72" stroke="var(--ep)" strokeWidth="5" strokeLinecap="round" />
    <path d="M28 8 14 40 28 72" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
    <g className="bow-arrow" stroke="var(--es)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
      <path d="M7 40H74M64 30 76 40 64 50M17 40 7 30M17 40 7 50" />
    </g>
  </svg>
}

export function celebrateMatch(chatId: number | undefined) {
  if (chatId) window.dispatchEvent(new CustomEvent('raahi:match-celebration', { detail: { chatId } }))
}

export function MatchFlowers() {
  const [burst, setBurst] = useState(0)
  const seen = useRef(new Set<number>())
  useEffect(() => {
    const celebrate = (event: Event) => {
      const chatId = (event as CustomEvent<{ chatId: number }>).detail?.chatId
      if (!chatId || seen.current.has(chatId)) return
      if (seen.current.size >= 100) seen.current.clear()
      seen.current.add(chatId)
      setBurst(value => value + 1)
    }
    window.addEventListener('raahi:match-celebration', celebrate)
    return () => window.removeEventListener('raahi:match-celebration', celebrate)
  }, [])
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    if (!burst) return
    setVisible(true)
    const timer = window.setTimeout(() => setVisible(false), 4600)
    return () => window.clearTimeout(timer)
  }, [burst])
  if (!visible) return null
  return <div key={burst} className="match-flower-celebration" aria-hidden="true">
    <div className="match-flower-bow"><BowIcon /></div>
    <svg className="match-flower-arrow" viewBox="0 0 24 150" fill="none">
      <path d="M12 145V6M3 19 12 4 21 19M12 125 4 137M12 125 20 137" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
    {Array.from({ length: 24 }, (_, index) => {
      const angle = index * 2.39996
      const radius = 100 + (index % 5) * 34
      const style = {
        '--flower-x': `${Math.cos(angle) * radius}px`,
        '--flower-left': `${5 + (index * 37 % 90)}%`,
        '--flower-y': `${Math.sin(angle) * 60}px`,
        '--flower-spin': `${index % 2 ? 240 : -240}deg`,
        '--flower-delay': `${1050 + (index % 8) * 100}ms`,
        color: index % 3 === 0 ? 'var(--theme-text-accent)' : index % 2 ? 'var(--es)' : 'var(--ep)',
      } as CSSProperties
      return <svg key={index} className="match-flower" viewBox="0 0 24 24" style={style}>
        {Array.from({ length: 5 }, (_, petal) => <ellipse key={petal} cx="12" cy="6" rx="3.5" ry="6" fill="currentColor" transform={`rotate(${petal * 72} 12 12)`} />)}
        <circle cx="12" cy="12" r="3.2" fill="#fde68a" />
      </svg>
    })}
  </div>
}
