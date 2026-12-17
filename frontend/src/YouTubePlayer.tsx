import { useEffect, useRef, useState } from 'react'
import type { Progress, Resource } from './api'
import { createCollector } from './collector'
import { continuousInterval } from './intervals.mjs'
import type { PlayerControl } from './VideoPlayer'

declare global { interface Window { YT?: any; onYouTubeIframeAPIReady?: () => void } }
let loader: Promise<any> | null = null
export function loadYouTube(): Promise<any> {
  if (window.YT?.Player) return Promise.resolve(window.YT)
  if (!loader) loader = new Promise((resolve, reject) => {
    const previous = window.onYouTubeIframeAPIReady
    window.onYouTubeIframeAPIReady = () => { previous?.(); resolve(window.YT) }
    const script = document.createElement('script')
    script.src = 'https://www.youtube.com/iframe_api'
    script.onerror = () => { loader = null; reject(new Error('Lecteur YouTube inaccessible (connexion Internet requise)')) }
    document.head.appendChild(script)
  })
  return loader
}

// Lecteur YouTube intégré (aucun stockage du média). Les positions sont lues chaque seconde :
// un écart supérieur au temps écoulé × vitesse est interprété comme un déplacement (seek).
export function YouTubePlayer({ resource, sessionId, initial, onProgress, control }: { resource: Resource; sessionId: string; initial: Progress; onProgress: (p: Progress) => void; control?: { current: PlayerControl } }) {
  const host = useRef<HTMLDivElement>(null)
  const [status, setStatus] = useState('Chargement du lecteur YouTube…')
  const [error, setError] = useState('')
  useEffect(() => {
    let disposed = false, player: any = null, poll = 0
    const collector = createCollector(resource, sessionId, s => { if (!disposed) setStatus(s) }, p => { if (!disposed) onProgress(p) })
    let anchor: { position: number; time: number; rate: number } | null = null
    let stable = 0, rate = 1, resuming = false, playing = false
    const now = () => player?.getCurrentTime?.() ?? 0
    const sample = () => {
      if (!anchor) return
      const t = now(), elapsed = (performance.now() - anchor.time) / 1000
      const interval = continuousInterval(anchor.position, t, elapsed, anchor.rate)
      if (interval) collector.emit('heartbeat', t, interval)
      else if (Math.abs(t - (anchor.position + elapsed * anchor.rate)) > 2.5) {
        collector.emit('seek', t, { from_seconds: stable, to_seconds: t, reason: resuming ? 'resume' : 'user' }); resuming = false
      }
      stable = t
      anchor = playing ? { position: t, time: performance.now(), rate } : null
    }
    loadYouTube().then(YT => {
      if (disposed || !host.current) return
      player = new YT.Player(host.current.appendChild(document.createElement("div")), {
        videoId: resource.youtube_id, host: 'https://www.youtube-nocookie.com',
        playerVars: { rel: 0, playsinline: 1, origin: window.location.origin },
        events: {
          onReady: () => {
            if(disposed) return; setError(''); setStatus('Collecte active')
            if (initial.position_seconds > 0 && initial.position_seconds < resource.duration - 2) { resuming = true; player.seekTo(initial.position_seconds, true); player.pauseVideo(); stable = initial.position_seconds; collector.emit('seek', initial.position_seconds, { from_seconds: 0, to_seconds: initial.position_seconds, reason: 'resume' }); resuming = false }
          },
          onStateChange: (e: any) => {
            const t = now()
            if (e.data === YT.PlayerState.PLAYING) {
              if (Math.abs(t - stable) > 1.5) collector.emit('seek', t, { from_seconds: stable, to_seconds: t, reason: 'user' })
              collector.emit('play', t); collector.emit('playing', t)
              playing = true; stable = t; anchor = { position: t, time: performance.now(), rate }
            } else if (e.data === YT.PlayerState.PAUSED) { sample(); playing = false; anchor = null; collector.emit('pause', t); void collector.flush() }
            else if (e.data === YT.PlayerState.BUFFERING) { sample(); playing = false; anchor = null; collector.emit('waiting', t) }
            else if (e.data === YT.PlayerState.ENDED) { sample(); playing = false; anchor = null; collector.emit('ended', t); void collector.flush() }
          },
          onPlaybackRateChange: (e: any) => { sample(); collector.emit('rate_change', now(), { from_rate: rate, to_rate: e.data }); rate = e.data; if (playing) anchor = { position: now(), time: performance.now(), rate } },
          onError: (e: any) => { if(disposed)return; setStatus('Lecture interrompue'); setError(e.data===153 ? 'YouTube ne reçoit pas l’origine du site. Vérifiez les paramètres de confidentialité du navigateur.' : e.data === 101 || e.data === 150 ? 'Le propriétaire de cette vidéo interdit sa lecture intégrée.' : 'Vidéo YouTube indisponible.') },
        },
      })
      poll = window.setInterval(() => { if (playing) sample() }, 1000)
      if (control) control.current = { seek: seconds => { sample(); player.seekTo(seconds, true); player.playVideo() }, position: now }
    }).catch(e => { if (!disposed) setError(e.message) })
    const visibility = () => { sample(); collector.emit('visibility_change', now(), { visible: document.visibilityState === 'visible' }); void collector.flush() }
    const hide=()=>{sample();void collector.flush(true)}
    window.addEventListener('pagehide',hide)
    document.addEventListener('visibilitychange', visibility)
    return () => {
      sample(); disposed = true; clearInterval(poll); collector.dispose()
      window.removeEventListener('pagehide',hide)
      document.removeEventListener('visibilitychange', visibility)
      if (control) control.current = { seek: null, position: () => 0 }
      try { player?.destroy() } catch { /* lecteur déjà détruit */ }
    }
  }, [resource.id, sessionId])
  return <>
    <div className="youtube-frame"><div ref={host} /></div>
    {error && <p role="alert" className="alert">{error} <a href={`https://www.youtube.com/watch?v=${resource.youtube_id}`} target="_blank" rel="noreferrer">Voir sur YouTube</a></p>}
    <div className="player-tools"><span className="muted small">Vidéo YouTube intégrée · vitesse réglable dans le lecteur (⚙)</span><span role="status">● {status}</span></div>
  </>
}
