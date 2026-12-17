import {createCollector} from './collector'
import { useEffect, useRef, useState } from 'react'
import { api, type Progress, type Resource } from './api'
import { continuousInterval } from './intervals.mjs'

export type PlayerControl = { seek: ((seconds: number) => void) | null; position: () => number }

export function VideoPlayer({ resource, sessionId, initial, onProgress, control }: { resource: Resource; sessionId: string; initial: Progress; onProgress: (p: Progress) => void; control?: { current: PlayerControl } }) {
  const video = useRef<HTMLVideoElement>(null)
  const [status, setStatus] = useState('Collecte active')
  const [mediaError, setMediaError] = useState(false)
  useEffect(() => {
    const v = video.current!
    const collector=createCollector(resource,sessionId,setStatus,onProgress)
    const flush=collector.flush
    let disposed=false
    let anchor: { position: number; time: number; rate: number } | null = null
    let stable = 0, seekFrom = 0, resuming = false, rate = v.playbackRate
    let initialized = false, renewedAt = 0
    const emit=(kind:string,payload={})=>collector.emit(kind,v.currentTime,payload)
    const reset = () => { anchor = !v.paused && !v.seeking && v.readyState >= 3 ? { position: v.currentTime, time: performance.now(), rate: v.playbackRate } : null }
    const sample = () => {
      if (anchor) {
        const interval = continuousInterval(anchor.position, v.currentTime, (performance.now() - anchor.time) / 1000, anchor.rate)
        if (interval) emit('heartbeat', interval)
      }
      reset()
    }
    const loaded = () => {
      if (initialized) return
      initialized = true
      if (initial.position_seconds > 0 && initial.position_seconds < v.duration - 2) {
        resuming = true
        v.currentTime = Math.min(initial.position_seconds, v.duration)
      }
    }
    const play = () => emit('play')
    const playing = () => { emit('playing'); reset() }
    const pause = () => { sample(); anchor = null; emit('pause'); void flush() }
    const waiting = () => { sample(); anchor = null; emit('waiting') }
    const seeking = () => { seekFrom = stable; anchor = null }
    const seeked = () => {
      emit('seek', { from_seconds: seekFrom, to_seconds: v.currentTime, reason: resuming ? 'resume' : 'user' })
      resuming = false; stable = v.currentTime; reset()
    }
    const timeupdate = () => { if (!v.seeking) stable = v.currentTime }
    const ratechange = () => { sample(); emit('rate_change', { from_rate: rate, to_rate: v.playbackRate }); rate = v.playbackRate; reset() }
    const ended = () => { sample(); anchor = null; emit('ended'); void flush() }
    const visibility = () => { sample(); emit('visibility_change', { visible: document.visibilityState === 'visible' }); void flush() }
    const pagehide = () => { sample(); void flush(true) }
    const error = async () => {
      if (!v.src.includes('X-Amz-') || Date.now() - renewedAt < 60000) return
      renewedAt = Date.now()
      const position = v.currentTime, wasPlaying = !v.paused
      try {
        const access = await api<{ url: string }>(`/resources/${resource.id}/access-url`)
        if (disposed) return
        v.addEventListener('loadedmetadata', () => {
          resuming = position > 0
          v.currentTime = position
          if (wasPlaying) void v.play().catch(() => {})
        }, { once: true })
        v.src = access.url
        v.load()
        setMediaError(false)
      } catch { if (!disposed) setMediaError(true) }
    }
    const handlers = { loadedmetadata: loaded, play, playing, pause, waiting, seeking, seeked, timeupdate, ratechange, ended, error }
    for (const [name, handler] of Object.entries(handlers)) v.addEventListener(name, handler)
    document.addEventListener('visibilitychange', visibility)
    window.addEventListener('pagehide', pagehide)
    // Sample frequently; flush separately with bounded exponential retry delay.
    const sampler = window.setInterval(() => { if (!v.paused && !v.seeking) sample() }, 1000)
    if (v.readyState >= 1) loaded()
    if (control) control.current = { seek: seconds => { v.currentTime = Math.max(0, Math.min(seconds, v.duration || seconds)); if (v.paused) void v.play().catch(() => {}) }, position: () => v.currentTime }
    return () => {
      if (control) control.current = { seek: null, position: () => 0 }
      sample(); disposed = true; void flush(true)
      clearInterval(sampler); collector.dispose()
      for (const [name, handler] of Object.entries(handlers)) v.removeEventListener(name, handler)
      document.removeEventListener('visibilitychange', visibility)
      window.removeEventListener('pagehide', pagehide)
    }
  }, [resource.id, sessionId])
  return <>
    <video ref={video} controls preload="metadata" src={resource.url} onError={() => setMediaError(true)} aria-label={resource.title} />
    {mediaError && <p role="alert">Le média externe est indisponible. Réessayez plus tard.</p>}
    <div className="player-tools"><label>Vitesse <select defaultValue="1" onChange={e => { if (video.current) video.current.playbackRate = Number(e.target.value) }}><option value="0.75">0,75×</option><option value="1">1×</option><option value="1.5">1,5×</option><option value="2">2×</option></select></label><span role="status">● {status}</span></div>
  </>
}
