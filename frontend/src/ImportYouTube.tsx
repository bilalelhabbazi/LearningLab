import { useEffect, useState } from 'react'
import { api } from './api'

export function ImportYouTube({onChange}:{onChange:()=>void}) {
  const [configured, setConfigured] = useState<boolean|null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  useEffect(()=>{api('/admin/youtube').then(r=>setConfigured(r.configured)).catch(e=>setMessage(e.message))},[])
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setBusy(true)
    setMessage('Vérification des vidéos publiques et intégrables…')
    const body = JSON.stringify(Object.fromEntries(new FormData(e.currentTarget)))
    try {
      const r = await api('/admin/youtube',{method:'POST', body})
      setMessage(`${r.title} · ${r.added} vidéo(s) ajoutée(s), ${r.duplicates} déjà présentes.`)
      onChange()
    } catch(e){setMessage((e as Error).message)} finally {setBusy(false)}
  }
  return <section className="detail yt-import">
    <span className="eyebrow">YOUTUBE DATA API V3</span>
    <h2>Importer une playlist comme cours</h2>
    <p>Les 200 premières entrées sont analysées. Les vidéos privées, les doublons et les vidéos non intégrables sont ignorés. Aucun fichier vidéo n’est téléchargé.</p>
    {configured===false && <p className="alert">Le catalogue initial est disponible. Pour ajouter des playlists, renseignez YOUTUBE_API_KEY dans .env et relancez Demarrer.cmd. La clé reste côté serveur.</p>}
    <form onSubmit={submit}>
      <label>Playlist YouTube<input name="playlist" placeholder="https://www.youtube.com/playlist?list=…" required maxLength={500}/></label>
      <label>Catégorie<input name="category" required maxLength={80} placeholder="Ex. Data science"/></label>
      <label>Niveau<select name="level"><option>Débutant</option><option>Intermédiaire</option><option>Avancé</option></select></label>
      <label>Langue du cours<select name="lang"><option value="FR">Français</option><option value="AR">العربية</option><option value="EN">English</option><option value="Autre">Autre</option></select></label>
      <button disabled={busy||!configured} className="primary">{busy?'Import en cours…':'Importer le cours'}</button>
    </form><p role="status">{message}</p>
  </section>
}
