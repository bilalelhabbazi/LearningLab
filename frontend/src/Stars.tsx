import { useState } from 'react'

export function Stars({ value, onChange, size = 22, label = 'Votre note' }: { value: number | null; onChange?: (value: number | null) => void; size?: number; label?: string }) {
  const [hover, setHover] = useState(0)
  const shown = hover || value || 0
  if (!onChange) return <span className="stars readonly" aria-label={value ? `${value.toFixed(1)} sur 5` : 'Pas encore noté'} style={{ fontSize: size }}>{[1, 2, 3, 4, 5].map(n => <span key={n} className={n <= Math.round(value || 0) ? 'on' : ''}>★</span>)}</span>
  return <span className="stars" role="radiogroup" aria-label={label} onMouseLeave={() => setHover(0)}>
    {[1, 2, 3, 4, 5].map(n => <button type="button" key={n} role="radio" aria-checked={value === n} aria-label={`${n} étoile${n > 1 ? 's' : ''}`} className={n <= shown ? 'on' : ''} style={{ fontSize: size }} onMouseEnter={() => setHover(n)} onFocus={() => setHover(n)} onBlur={() => setHover(0)} onClick={() => onChange(value === n ? null : n)}>★</button>)}
  </span>
}
