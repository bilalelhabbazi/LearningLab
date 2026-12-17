import { clock } from './api'

// Passages déjà consultés (union des intervalles joués) ; un clic ramène le lecteur à ce passage.
export function PassageBar({ intervals, duration, position, onSeek }: { intervals: [number, number][]; duration: number; position?: number; onSeek: (seconds: number) => void }) {
  if (!duration) return null
  return <div className="passages">
    <div className="passage-track" role="slider" aria-label="Passages déjà consultés : cliquez pour y revenir" aria-valuemin={0} aria-valuemax={Math.round(duration)} aria-valuenow={Math.round(position || 0)} tabIndex={0}
      onKeyDown={e => { if (e.key === 'ArrowLeft') onSeek(Math.max(0, (position || 0) - 10)); if (e.key === 'ArrowRight') onSeek(Math.min(duration, (position || 0) + 10)) }}
      onClick={e => { const box = e.currentTarget.getBoundingClientRect(); onSeek(Math.max(0, Math.min(duration, (e.clientX - box.left) / box.width * duration))) }}>
      {intervals.map(([a, b]) => <span key={a} className="seen" style={{ left: `${a / duration * 100}%`, width: `${Math.max(.4, (b - a) / duration * 100)}%` }} title={`${clock(a)} → ${clock(b)}`} />)}
      {position !== undefined && <span className="cursor" style={{ left: `${position / duration * 100}%` }} />}
    </div>
    <div className="passage-list">{intervals.length ? intervals.map(([a, b]) => <button type="button" key={a} onClick={() => onSeek(a)}>↺ {clock(a)}–{clock(b)}</button>) : <span className="muted small">Aucun passage consulté pour l’instant.</span>}</div>
  </div>
}
