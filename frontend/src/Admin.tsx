import { Studio } from './Studio'
import { ImportYouTube } from './ImportYouTube'
import { useEffect, useState } from 'react'
import { api } from './api'
import './admin.css'
import { Analytics } from './Analytics'
import { Algorithms } from './Algorithms'
import { Dashboard } from './Dashboard'
import { Evaluation } from './Evaluation'
import { loadYouTube } from './YouTubePlayer'

type Course = { id: string; title: string; description: string; category: string; level: string; archived: boolean }
type Resource = { id: string; title: string; description: string; topic: string; level: string; kind: string; duration: number; tags: string[]; course_id: string; archived: boolean; ready: boolean; source?: string; youtube_url?: string | null }
const emptyResource = { title: '', description: '', topic: '', level: 'Débutant', kind: 'video', duration: 0, tags: [], course_id: '', archived: false, youtube_url: '' } as Omit<Resource, 'id' | 'ready'>
const emptyCourse = { id: '', title: '', description: '', category: '', level: '', archived: false }

// Durée d'une vidéo YouTube lue par le lecteur officiel (aucun téléchargement du média).
async function youtubeDuration(url: string): Promise<number> {
  const match = url.match(/(?:v=|youtu\.be\/|embed\/|shorts\/|live\/)([A-Za-z0-9_-]{11})/) || url.match(/^([A-Za-z0-9_-]{11})$/)
  if (!match) throw new Error('Lien YouTube invalide')
  const YT = await loadYouTube()
  const host = document.createElement('div'); host.style.display = 'none'; document.body.appendChild(host)
  return new Promise((resolve, reject) => {
    const timeout = window.setTimeout(() => { player.destroy(); host.remove(); reject(new Error('Durée introuvable : saisissez-la manuellement')) }, 15000)
    const player = new YT.Player(host, { videoId: match[1], events: { onReady: () => { const d = player.getDuration(); window.clearTimeout(timeout); player.destroy(); host.remove(); d > 0 ? resolve(d) : reject(new Error('Durée introuvable : saisissez-la manuellement')) }, onError: () => { window.clearTimeout(timeout); player.destroy(); host.remove(); reject(new Error('Vidéo introuvable ou intégration interdite par son propriétaire')) } } })
  })
}

export function Admin({ onChange }: { onChange: () => void }) {
  const [view, setView] = useState('dashboard')
  const [courses, setCourses] = useState<Course[]>([]), [resources, setResources] = useState<Resource[]>([])
  const [course, setCourse] = useState(emptyCourse)
  const [resource, setResource] = useState({ ...emptyResource, id: '', ready: false })
  const [source, setSource] = useState<'upload' | 'youtube'>('upload')
  const [file, setFile] = useState<File | null>(null), [tags, setTags] = useState('')
  const [busy, setBusy] = useState(false), [message, setMessage] = useState(''), [error, setError] = useState('')
  async function reload() { const [c, r] = await Promise.all([api<Course[]>('/admin/courses'), api<Resource[]>('/admin/resources')]); setCourses(c); setResources(r); onChange() }
  useEffect(() => { void reload().catch(e => setError(e.message)) }, [])
  async function run(action: () => Promise<void>) { setBusy(true); setError(''); setMessage(''); try { await action(); await reload() } catch (e) { setError((e as Error).message) } finally { setBusy(false) } }
  async function selectFile(next: File | null) {
    setFile(next)
    if (!next || resource.kind !== 'video') return
    const url = URL.createObjectURL(next), video = document.createElement('video')
    video.preload = 'metadata'
    video.onloadedmetadata = () => { if (Number.isFinite(video.duration)) setResource(r => ({ ...r, duration: video.duration })); URL.revokeObjectURL(url) }
    video.onerror = () => { URL.revokeObjectURL(url); setError('Vidéo illisible : choisissez un MP4 compatible avec le navigateur') }
    video.src = url
  }
  const menu = <nav className="admin-tabs" aria-label="Administration">{[['dashboard', 'Tableau de bord'], ['studio','Atelier pédagogique'], ['content', 'Contenus et comptes'], ['youtube','YouTube'], ['analytics', 'Interactions'], ['algorithms', 'Algorithmes'], ['evaluation', 'Évaluation']].map(([id, label]) => <button key={id} aria-pressed={view === id} onClick={() => setView(id)}>{label}</button>)}</nav>
  if (view === 'studio') return <>{menu}<Studio onChange={onChange}/></>
  if (view === 'youtube') return <>{menu}<ImportYouTube onChange={onChange} /></>
  if (view === 'dashboard') return <>{menu}<Dashboard /></>
  if (view === 'analytics') return <>{menu}<Analytics /></>
  if (view === 'algorithms') return <>{menu}<Algorithms /></>
  if (view === 'evaluation') return <>{menu}<Evaluation onChange={onChange} /></>
  return <section className="admin">{menu}<span className="eyebrow">GESTION DES CONTENUS</span><h1>Administration</h1>{error && <p role="alert" className="alert">{error}</p>}{message && <p role="status">{message}</p>}
    <div className="admin-grid"><section className="detail"><h2>{course.id ? 'Modifier le cours' : 'Créer un cours'}</h2><form onSubmit={e => { e.preventDefault(); void run(async () => { await api('/admin/courses' + (course.id ? '/' + course.id : ''), { method: course.id ? 'PUT' : 'POST', body: JSON.stringify(course) }); setCourse(emptyCourse); setMessage('Cours enregistré') }) }}>
      <label>Titre<input required maxLength={200} value={course.title} onChange={e => setCourse({ ...course, title: e.target.value })}/></label><label>Description<textarea value={course.description} onChange={e => setCourse({ ...course, description: e.target.value })}/></label>
      <label>Catégorie<input maxLength={100} list="course-categories" placeholder="Big Data, Intelligence artificielle…" value={course.category} onChange={e => setCourse({ ...course, category: e.target.value })}/></label><datalist id="course-categories">{[...new Set(courses.map(c => c.category).filter(Boolean))].map(c => <option key={c} value={c} />)}</datalist>
      <label>Niveau<select value={course.level} onChange={e => setCourse({ ...course, level: e.target.value })}><option value="">Non précisé</option><option>Débutant</option><option>Intermédiaire</option><option>Avancé</option></select></label>
      <label><input type="checkbox" checked={course.archived} onChange={e => setCourse({ ...course, archived: e.target.checked })}/> Archiver le cours et masquer ses ressources</label><button className="primary" disabled={busy}>Enregistrer le cours</button><button type="button" className="text-button" onClick={() => setCourse(emptyCourse)}>Nouveau cours</button>
    </form><h3>Cours existants</h3>{courses.map(c => <button className="admin-row" key={c.id} onClick={() => setCourse({ ...emptyCourse, ...c, category: c.category || '', level: c.level || '' })}>{c.title} {c.category ? `· ${c.category}` : ''} {c.level ? `· ${c.level}` : ''} {c.archived ? '· Archivé' : ''} <span>Modifier →</span></button>)}</section>
    <section className="detail"><h2>{resource.id ? 'Modifier la ressource' : 'Importer une ressource'}</h2><form onSubmit={e => { e.preventDefault(); void run(async () => {
      const youtube = resource.kind === 'video' && source === 'youtube'
      let saved = await api<Resource>('/admin/resources' + (resource.id ? '/' + resource.id : ''), { method: resource.id ? 'PUT' : 'POST', body: JSON.stringify({ ...resource, youtube_url: youtube ? resource.youtube_url : null, tags: tags.split(',').map(t => t.trim()).filter(Boolean), duration: resource.kind === 'file' ? 0 : resource.duration }) })
      setResource(saved)
      if (file && !saved.ready) saved = await api<Resource>(`/admin/resources/${saved.id}/content`, { method: 'PUT', body: file, headers: { 'Content-Type': saved.kind === 'video' ? 'video/mp4' : 'application/pdf' } })
      setResource(saved); setFile(null); setMessage(saved.ready ? 'Ressource enregistrée et disponible dans le catalogue' : 'Brouillon enregistré : importez le fichier pour le publier')
    }) }}>
      <label>Cours<select required value={resource.course_id || ''} onChange={e => setResource({ ...resource, course_id: e.target.value })}><option value="">Choisir un cours</option>{courses.map(c => <option key={c.id} value={c.id}>{c.title}{c.archived ? ' (archivé)' : ''}</option>)}</select></label>
      <label>Titre<input required maxLength={200} value={resource.title} onChange={e => setResource({ ...resource, title: e.target.value })}/></label><label>Description<textarea value={resource.description} onChange={e => setResource({ ...resource, description: e.target.value })}/></label>
      <label>Thème<input required value={resource.topic} onChange={e => setResource({ ...resource, topic: e.target.value })}/></label><label>Niveau<select value={resource.level} onChange={e => setResource({ ...resource, level: e.target.value })}><option>Débutant</option><option>Intermédiaire</option><option>Avancé</option></select></label>
      <label>Format<select disabled={resource.ready} value={resource.kind === 'video' ? source === 'youtube' ? 'youtube' : 'video' : 'file'} onChange={e => { const value = e.target.value; setSource(value === 'youtube' ? 'youtube' : 'upload'); setResource({ ...resource, kind: value === 'file' ? 'file' : 'video', duration: 0 }); setFile(null) }}><option value="video">Vidéo MP4 (import MinIO)</option><option value="youtube">Vidéo YouTube (lien, aucun stockage)</option><option value="file">Document PDF (import MinIO)</option></select></label>
      {resource.kind === 'video' && source === 'youtube' && <label>Lien YouTube<input required disabled={resource.ready} placeholder="https://www.youtube.com/watch?v=… ou https://youtu.be/…" value={resource.youtube_url || ''} onChange={e => setResource({ ...resource, youtube_url: e.target.value })}/>{!resource.ready && <button type="button" className="secondary" disabled={busy || !resource.youtube_url} onClick={() => void run(async () => { const d = await youtubeDuration(resource.youtube_url || ''); setResource(r => ({ ...r, duration: Math.round(d * 10) / 10 })); setMessage(`Durée détectée : ${Math.round(d)} s`) })}>Détecter la durée</button>}<small className="muted">L’intégration peut être interdite par le propriétaire de la vidéo ; une connexion Internet est nécessaire.</small></label>}
      {resource.kind === 'video' && <label>Durée en secondes<input required type="number" min="0.01" step="any" disabled={resource.ready} value={resource.duration} onChange={e => setResource({ ...resource, duration: Number(e.target.value) })}/></label>}
      <label>Mots-clés séparés par des virgules<input value={tags} onChange={e => setTags(e.target.value)}/></label>
      {!resource.ready && (source === 'upload' || resource.kind === 'file') && <label>Fichier · 200 Mo maximum<input key={resource.id + resource.kind} type="file" accept={resource.kind === 'video' ? '.mp4,video/mp4' : '.pdf,application/pdf'} onChange={e => void selectFile(e.target.files?.[0] || null)}/></label>}
      <label><input type="checkbox" checked={resource.archived} onChange={e => setResource({ ...resource, archived: e.target.checked })}/> Archiver cette ressource</label><button className="primary" disabled={busy}>{busy ? 'Enregistrement / import…' : 'Enregistrer la ressource'}</button><button type="button" className="text-button" onClick={() => { setResource({ ...emptyResource, id: '', ready: false }); setTags(''); setFile(null); setSource('upload') }}>Nouvelle ressource</button>
    </form></section></div>
    <section className="detail"><h2>Ressources</h2>{resources.map(r => <button key={r.id} className="admin-row" onClick={() => { setResource({ ...r, youtube_url: r.youtube_url || '' }); setSource(r.source === 'youtube' ? 'youtube' : 'upload'); setTags(r.tags.join(', ')); setFile(null) }}>{r.title} · {r.source === 'youtube' ? 'YouTube' : r.kind === 'video' ? 'MP4' : 'PDF'} · {r.archived ? 'Archivée' : r.ready ? 'Disponible' : 'Brouillon'}<span>Modifier →</span></button>)}</section>
    <section className="detail"><h2>Créer un compte apprenant</h2><form onSubmit={e => { e.preventDefault(); const form = e.currentTarget, data = new FormData(form); void run(async () => { await api('/admin/learners', { method: 'POST', body: JSON.stringify(Object.fromEntries(data)) }); form.reset(); setMessage('Compte apprenant créé. Transmettez les identifiants au participant.') }) }}><label>E-mail<input name="email" type="email" required autoComplete="off"/></label><label>Mot de passe initial (12 caractères minimum)<input name="password" type="password" required minLength={12} autoComplete="new-password"/></label><button className="primary" disabled={busy}>Créer le compte</button></form></section>
  </section>
}
