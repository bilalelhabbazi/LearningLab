import {queuePlayer,flushTracking} from './api'
import { useEffect, useState } from 'react'
import { api, authHeader, type Resource } from './api'

// Le PDF est relayé par l'API (authentifiée) puis affiché dans la page via une URL blob locale.
export function PdfViewer({ resource, sessionId }: { resource: Resource; sessionId: string }) {
  const [url, setUrl] = useState(''), [error, setError] = useState('')
  useEffect(() => {
    let active = true, objectUrl = ''
    setUrl(''); setError('')
    fetch(`/api/resources/${resource.id}/document`, { headers: authHeader() }).then(async response => {
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail || `Erreur ${response.status}`)
      const blob = await response.blob()
      if (!active) return
      objectUrl = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }))
      setUrl(objectUrl)
      queuePlayer({ schema_version: 1, event_id: crypto.randomUUID(), session_id: sessionId, sequence: 1, resource_id: resource.id, event_type: 'document_open', occurred_at: new Date().toISOString(), position_seconds: 0, payload: {} });void flushTracking()
    }).catch(e => { if (active) setError(e.message) })
    return () => { active = false; if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [resource.id, sessionId])
  if (error) return <p role="alert" className="alert">Document indisponible : {error}</p>
  if (!url) return <p role="status" className="pdf-loading">Chargement du document…</p>
  return <iframe className="pdf-frame" src={url} title={resource.title} />
}
