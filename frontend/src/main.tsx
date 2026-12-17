import { Academy, Continue, Lesson, CourseTools, Smart, type Hub } from './Academy'
import { Preferences } from './Preferences'
import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, bindTracking, flushTracking, setToken, track, type Course, type Feedback, type Progress, type Resource } from './api'
import { VideoPlayer, type PlayerControl } from './VideoPlayer'
import { YouTubePlayer } from './YouTubePlayer'
import { PdfViewer } from './PdfViewer'
import { PassageBar } from './PassageBar'
import { Stars } from './Stars'
import './style.css'
import './v06.css'
import { Admin } from './Admin'

type User = { id:string; email: string; interests: string[]; role: string }
type Context = 'catalogue' | 'recommendations' | 'favorites' | 'course'
type Selection = { resource: Resource; sessionId: string; progress: Progress; feedback: Feedback }
type Recommendations = { request_id: string; algorithm: string; effective_algorithm: string; fallback: boolean; reason: string; items: Resource[]; metadata: { confidence?: number; history_items?: number } }
type View = 'explore' | 'courses' | 'favorites' | 'profile' | 'library' | 'path' | 'calendar' | 'awards' | 'inbox'
const extraViews: [View,string,string][] = [['path','↗','Mon parcours'],['library','▤','Ma bibliothèque'],['calendar','◷','Planning'],['awards','♢','Défis et badges'],['inbox','◉','Notifications'],['profile','◎','Mon profil']]

function Thumbnail({id}:{id?:string|null}) {
  return id ? <img loading="lazy" alt="" referrerPolicy="no-referrer" src={`https://i.ytimg.com/vi/${id}/mqdefault.jpg`} onError={e=>{e.currentTarget.hidden=true}}/> : null
}

function App() {
  const [user, setUser] = useState<User | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [view, setView] = useState<View>('explore')
  const [page,setPage] = useState(0)
  const [courseQuery,setCourseQuery] = useState('')
  const [language,setLanguage] = useState('')
  const [items, setItems] = useState<Resource[]>([])
  const [recommendations, setRecommendations] = useState<Recommendations | null>(null)
  const [methods, setMethods] = useState<{ id: string; name: string; available: boolean; family: string }[]>([])
  const [recommendationInfo, setRecommendationInfo] = useState('')
  const [algorithm, setAlgorithm] = useState('hybrid')
  const [q, setQ] = useState(''), [kind, setKind] = useState(''), [level, setLevel] = useState('')
  const [courses, setCourses] = useState<Course[]>([])
  const [courseId, setCourseId] = useState('')
  const [course, setCourse] = useState<(Course & { resources: Resource[] }) | null>(null)
  const [favorites, setFavorites] = useState<Resource[]>([])
  const [selection, setSelection] = useState<Selection | null>(null)
  const [interests, setInterests] = useState('')
  const [adminView, setAdminView] = useState(false)
  const [revision, setRevision] = useState(0)
  const [notice, setNotice] = useState('')
  const control = useRef<PlayerControl>({ seek: null, position: () => 0 })
  const [category,setCategory]=useState('')
  const filteredCourses = courses.filter(c=>(!category||c.category===category||data?.categories.some((x:any)=>x.parent===category&&x.target===c.category))&&(!language || c.description.includes('· '+language+' ·')) && [c.title,c.description,c.category].join(' ').toLowerCase().includes(courseQuery.trim().toLowerCase()))
  useEffect(()=>setPage(0),[q,kind,level,courseId])
  const [data,setData]=useState<any>()
  const [library,setLibrary]=useState<Record<string,Resource>>({})
  const [refresh,bump]=useState(0)

  useEffect(()=>{
    if(!user)return
    let active=true
    api('/academy').then(r=>{if(active)setData(r)}).catch(e=>{if(active)setError(e.message)})
    return ()=>{active=false}
  },[user,revision,refresh])
  useEffect(()=>{
    if(!user)return
    let active=true
    api<Resource[]>('/academy/library').then(rs=>{if(active)setLibrary(Object.fromEntries(rs.map(r=>[r.id,r])))})
      .catch(e=>{if(active)setError(e.message)})
    return ()=>{active=false}
  },[user,revision])
  useEffect(()=>{
    if(!user)return
    const navigate=()=>{
      const id=location.hash.match(/^#cours\/([a-zA-Z0-9_-]+)$/)?.[1]
      if(id){setSelection(null);void openCourse(id);history.replaceState({},'',location.pathname)}
    }
    navigate()
    window.addEventListener('hashchange',navigate)
    return ()=>window.removeEventListener('hashchange',navigate)
  },[user])
  async function act(payload:any){
    try{
      const result=await api('/academy',{method:'POST',body:JSON.stringify(payload)})
      if(['quiz','hide'].includes(payload.kind))setRevision(r=>r+1)
      else bump(n=>n+1)
      return result
    }catch(e){alert((e as Error).message);return null}
  }
  useEffect(()=>{
    if(!user)return
    function focus(){if(document.visibilityState==='visible')bump(n=>n+1)}
    const timer=window.setInterval(focus,90000)
    window.addEventListener('focus',focus)
    return ()=>{clearInterval(timer);window.removeEventListener('focus',focus)}
  },[user])
  const hub:Hub={data,library,courses,interests,act,
    play:async(id)=>{try{await open(await api('/academy/content/'+id),'catalogue')}catch(e){setError((e as Error).message)}},
    course:(id)=>{setSelection(null);void openCourse(id);window.scrollTo(0,0)},
    go:next=>go(next),saveProfile:values=>{setInterests(values.join(', '));if(user)setUser({...user,interests:values})}}
  const recoSection = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!user) return
    let active = true
    api<Course[]>('/courses').then(data => { if (active) setCourses(data) }).catch(e => { if (active) setError(e.message) })
    api<Resource[]>(`/resources?limit=25&offset=${page*24}&q=${encodeURIComponent(q)}&kind=${kind}&level=${encodeURIComponent(level)}&course_id=${encodeURIComponent(courseId)}`).then(data => { if (active) setItems(data) }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [user, q, kind, level, courseId, revision, page])
  useEffect(() => {
    if (!user || adminView || view!=='explore') return
    let active = true
    setRecommendations(null); setRecommendationInfo('Calcul des recommandations…')
    api<{ algorithms: { id: string; name: string; available: boolean; family: string }[] }>('/algorithms').then(data => { if (active) setMethods(data.algorithms) }).catch(e => { if (active) setError(e.message) })
    api<Recommendations>(`/recommendations?algorithm=${algorithm}`).then(data => { if (active) { setRecommendations(data); setRecommendationInfo(data.reason) } }).catch(e => { if (active) { setError(e.message); setRecommendationInfo('Calcul indisponible pour cette méthode.') } })
    return () => { active = false }
  }, [user, algorithm, revision, adminView, view])
  useEffect(() => {
    if (!user || view !== 'favorites') return
    api<Resource[]>('/me/favorites').then(setFavorites).catch(e => setError(e.message))
  }, [user, view, revision])
  // Impressions : enregistrées une fois par requête, quand la liste devient réellement visible.
  useEffect(() => {
    const node = recoSection.current
    if (!node || !recommendations?.items.length) return
    const observer = new IntersectionObserver(entries => {
      for(const entry of entries){
        if(entry.intersectionRatio<.5)continue
        const item=cards.get(entry.target)
        if(!item)continue
        track({resource_id:item.id,event_type:'impression',context:'recommendations',request_id:recommendations.request_id,algorithm:recommendations.algorithm,rank:item.rank})
        observer.unobserve(entry.target)
      }
    },{threshold:.5})
    const cards=new Map<Element,Resource>()
    node.querySelectorAll('.resource-card').forEach((el,i)=>{cards.set(el,recommendations.items[i]);observer.observe(el)})
    return () => observer.disconnect()
  }, [recommendations,view,adminView])

  async function login(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const data = new FormData(event.currentTarget)
    try {
      const auth = await api('/auth/login', { method: 'POST', body: JSON.stringify(Object.fromEntries(data)) })
      setToken(auth.access_token)
      const me = await api<User>('/me'); bindTracking(me.id); setUser(me); setInterests(me.interests.join(', '))
    } catch (e) { setToken(''); setError((e as Error).message) }
    finally { setBusy(false) }
  }
  async function open(resource: Resource, context: Context) {
    setError(''); setNotice(''); setBusy(true)
    setNotice('')
    track({ resource_id: resource.id, event_type: 'click', context, ...(context === 'recommendations' && recommendations ? { request_id: recommendations.request_id, algorithm: recommendations.algorithm, rank: resource.rank } : {}) })
    try {
      const [session, progress, feedback] = await Promise.all([api(`/resources/${resource.id}/sessions`, { method: 'POST' }), api<Progress>(`/resources/${resource.id}/progress`), api<Feedback>(`/resources/${resource.id}/feedback`)])
      const access = await api(`/resources/${resource.id}/access-url`)
      setSelection({ resource: { ...resource, url: access.url, youtube_id: access.youtube_id ?? resource.youtube_id, source: access.source ?? resource.source }, sessionId: session.session_id, progress, feedback })
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  async function feedback(value: Partial<Feedback>) {
    if (!selection) return
    try {
      const saved = await api<Feedback>(`/resources/${selection.resource.id}/feedback`, { method: 'PUT', body: JSON.stringify(value) })
      setSelection(previous => previous ? { ...previous, feedback: saved } : previous)
      setNotice(value.rating !== undefined ? (saved.rating ? `Note enregistrée : ${saved.rating}/5` : 'Note retirée') : saved.favorite ? 'Ajouté à vos favoris' : 'Retiré de vos favoris')
    } catch (e) { setError((e as Error).message) }
  }
  function close() { setNotice('');setSelection(null); setRevision(r => r + 1) }
  async function logout() {
    try { setSelection(null); await new Promise(resolve=>setTimeout(resolve,40)); await flushTracking(); await api('/auth/logout', { method: 'POST' }); setSelection(null); setToken(''); setUser(null);setCategory('');setData(undefined);setLibrary({});setAdminView(false); setCourse(null); setLanguage(''); setCourseQuery(''); setPage(0); setFavorites([]); setQ(''); setCourseId(''); setLevel(''); setKind(''); setNotice(''); setItems([]); setRecommendations(null); setError(''); setView('explore') }
    catch (e) { setError((e as Error).message) }
  }
  async function openCourse(id: string) {
    setError(''); setView('courses'); setAdminView(false)
    try { setCourse(await api(`/courses/${id}`)) } catch (e) { setError((e as Error).message) }
  }
  const go = (next: View) => { window.scrollTo(0,0); setSelection(null); setView(next); setAdminView(false); setCourse(null); setRevision(r => r + 1) }

  const card = (r: Resource, context: Context) => <button className="resource-card" key={r.id} onClick={() => void open(r, context)} disabled={busy}>
    <div className={`cover ${r.kind} ${r.source === 'youtube' ? 'youtube' : ''}`}><Thumbnail id={r.youtube_id}/><span>{r.kind === 'video' ? '▶' : '▤'}</span><small>{r.id.startsWith('demo-') && r.kind === 'video' && 'Simulation · '}{r.kind === 'video' ? `${Math.round(r.duration / 60)} min${r.source === 'youtube' ? ' · YouTube' : ''}` : 'PDF'}</small>{r.already_consumed && <em className="consumed">Déjà consulté</em>}</div>
    <div className="card-body"><span className="eyebrow">{r.topic}</span><h3>{r.title}</h3><p>{r.description}</p>
      {context === 'recommendations' && r.explanation && 'content' in r.explanation && <p className="why">Contenu {Math.round(Number(r.explanation.content) * 100)} % · Interactions {Math.round(Number(r.explanation.interactions) * 100)} %</p>}
      {context==='recommendations'&&r.reason&&<p className="why">{r.reason}</p>}
      {data?.progress[r.id]>0&&<progress max={100} value={data.progress[r.id]}/>}
      <footer>{r.level}<span>{r.average_rating ? <><Stars value={r.average_rating} size={11} /> {r.average_rating.toFixed(1)} ({r.rating_count})</> : r.kind === 'video' ? 'Vidéo' : 'Document'}</span></footer></div>
  </button>
  const levels = ['Débutant', 'Intermédiaire', 'Avancé']

  return <div className={user ? 'app' : 'app welcome'}><aside><a href="/" onClick={e=>{if(user){e.preventDefault();go('explore')}}} className="brand"><span>l.</span>learning lab</a><p className="nav-label">VOTRE ESPACE</p>
    {user && <nav className="learner-nav" aria-label="Navigation apprenant">
      <button className={`nav-item ${view === 'explore' && !adminView ? 'active' : ''}`} onClick={() => go('explore')}>▦ &nbsp; Explorer</button>
      <button className={`nav-item ${view === 'courses' && !adminView ? 'active' : ''}`} onClick={() => go('courses')}>❒ &nbsp; Cours</button>
      <button className={`nav-item ${view === 'favorites' && !adminView ? 'active' : ''}`} onClick={() => go('favorites')}>★ &nbsp; Mes favoris</button>
      {extraViews.map(([v,icon,title])=><button key={v} className={'nav-item '+(view===v&&!adminView?'active':'')} onClick={()=>go(v)}><span>{icon}</span> {title}{v==='inbox'&&data?.messages.some((x:any)=>x.time>data.read)&&' •'}</button>)}
      {user.role === 'admin' && <button className={`nav-item ${adminView ? 'active' : ''}`} onClick={() => { setAdminView(true); setSelection(null) }}>⚙ &nbsp; Administration</button>}
    </nav>}
     {!user && <div className="welcome-art"><span>SCIENCE DES DONNÉES</span><h2>Apprendre à<br/>votre rythme.</h2><svg viewBox="0 0 440 300" aria-hidden="true">{Array.from({length:24},(_,i)=><ellipse key={i} cx="220" cy="150" rx="196" ry="58" fill="none" stroke="#caefab" strokeWidth="1.3" transform={`rotate(${i*3-35} 220 150)`}/>)}<circle cx="220" cy="150" r="28" fill="#ffb174"/></svg><p>Des recommandations qui évoluent avec vos lectures, vos notes et vos favoris.</p></div>}<div className="aside-note"><span>LE LABORATOIRE</span><p>Apprendre.<br/>Observer.<br/>Expérimenter.</p><small>Un terrain d’exploration des systèmes de recommandation.</small></div><small className="version">LEARNING LAB · 2.0</small></aside>
    <main><Preferences/><header><span>Espace d’apprentissage <span className="muted">/ {adminView ? 'Administration' : view === 'courses' ? 'Cours' : view === 'favorites' ? 'Mes favoris' : extraViews.find(v=>v[0]===view)?.[2]||'Explorer'}</span></span>{user && <span className="header-user"><span className="muted small">{user.email}</span><button className="text-button" onClick={() => void logout()}>Déconnexion</button></span>}</header>
      {error && <div role="alert" className="alert">{error} <button onClick={() => setError('')} aria-label="Fermer l’erreur">×</button></div>}
      {!user ? <section className="login"><span className="eyebrow">LEARNING LAB  /  ESPACE PERSONNEL</span><h1>Se connecter</h1><p>Connectez-vous pour explorer les ressources et retrouver votre progression.</p><form onSubmit={login}><label>Adresse e-mail<input name="email" type="email" autoComplete="username" required /></label><label>Mot de passe<input name="password" type="password" autoComplete="current-password" required /></label><button className="primary" disabled={busy}>{busy ? 'Connexion…' : 'Se connecter →'}</button></form><p className="privacy">Pilote pédagogique : les actions de lecture, pauses, déplacements, clics et portions visionnées sont enregistrés pour expérimenter les recommandations. Ils ne mesurent pas votre compréhension. Les identifiants du pilote sont fournis par votre enseignant.</p></section> : <>
      <div hidden={adminView}>
      {!selection&&data&&extraViews.some(([v])=>v===view)&&<Academy key={view} h={hub} view={view}/>}
      {selection && <section className="detail resource-detail"><button className="text-button" onClick={close}>← Fermer la ressource</button>
        <span className="eyebrow">{selection.resource.topic} · {selection.resource.level}</span><h2>{selection.resource.title}</h2><p>{selection.resource.description}</p>
        {selection.resource.kind === 'video'
          ? (selection.resource.source === 'youtube'
            ? <YouTubePlayer key={selection.sessionId} resource={selection.resource} sessionId={selection.sessionId} initial={selection.progress} control={control} onProgress={progress => setSelection(previous => previous?.sessionId === selection.sessionId ? { ...previous, progress } : previous)} />
            : <VideoPlayer key={selection.sessionId} resource={selection.resource} sessionId={selection.sessionId} initial={selection.progress} control={control} onProgress={progress => setSelection(previous => previous?.sessionId === selection.sessionId ? { ...previous, progress } : previous)} />)
          : <PdfViewer key={selection.sessionId} resource={selection.resource} sessionId={selection.sessionId} />}
        {selection.resource.kind === 'video' && <><div className="progress"><progress max="1" value={selection.progress.coverage}/><span>{Math.round(selection.progress.coverage * 100)} % visionné · {Math.round((selection.progress.played_seconds || 0) / 60)} min de lecture · {selection.progress.event_count} interactions enregistrées</span></div>
          <h3 className="passages-title">Passages déjà consultés</h3><PassageBar intervals={selection.progress.intervals || []} duration={selection.resource.duration} position={selection.progress.position_seconds} onSeek={seconds => control.current.seek?.(seconds)} /></>}
        <div className="feedback"><button className="favorite-toggle" aria-pressed={selection.feedback.favorite} onClick={() => void feedback({ favorite: !selection.feedback.favorite })}>{selection.feedback.favorite ? '★ Dans mes favoris' : '☆ Ajouter aux favoris'}</button><span>Votre note :</span><Stars value={selection.feedback.rating} onChange={rating => void feedback({ rating })} />{selection.feedback.rating && <span className="muted small">{selection.feedback.rating}/5 · cliquez de nouveau pour retirer</span>}</div>
        {notice && <small role="status" className="muted">{notice}</small>}
        {data&&<Lesson key={selection.sessionId} h={hub} r={selection.resource} control={control}/>}
      </section>}

      {view === 'explore' && <>
      {!selection && <section className="hero"><span className="eyebrow">LA CURIOSITÉ COMME POINT DE DÉPART</span><h1>Quel sujet voulez-vous<br/><em>explorer aujourd’hui ?</em></h1><p>Retrouvez vos cours en français, en arabe et en anglais. Enregistrez vos favoris pour affiner les suggestions.</p><div className="hero-badge">↗<span>COURS DISPONIBLES<br/><strong>{courses.length} parcours</strong></span></div></section>}
      {!selection&&data&&<><Continue h={hub}/><Smart h={hub}/></>}
      <section className="profile"><div><h2>Vos centres d’intérêt</h2><p>Quelques mots pour orienter vos premières recommandations ; votre historique prend ensuite le relais.</p></div><form onSubmit={async e => { e.preventDefault(); setError(''); setNotice(''); try { const result = await api('/me/profile', { method: 'PATCH', body: JSON.stringify({ interests: interests.split(',').map(s => s.trim()).filter(Boolean) }) }); setUser({ ...user, interests: result.interests }); setNotice('Centres d’intérêt enregistrés'); setRevision(r => r + 1) } catch (e) { setError((e as Error).message) } }}><input aria-label="Centres d’intérêt séparés par des virgules" placeholder="big data, recommandation, statistiques…" value={interests} onChange={e => setInterests(e.target.value)}/><button className="secondary">Enregistrer</button></form></section>
      <section ref={recoSection}><div className="section-heading"><div><span className="eyebrow">UNE PISTE POUR CONTINUER</span><h2>Recommandé pour vous</h2></div><label className="algorithm">Méthode <select value={algorithm} onChange={e => setAlgorithm(e.target.value)}>{methods.length ? methods.map(m => <option key={m.id} value={m.id} disabled={!m.available}>{m.name}{m.id === 'hybrid' ? ' (par défaut)' : ''}{!m.available ? ' · modèle à préparer' : ''}</option>) : <option value="hybrid">Hybride</option>}</select></label></div>
        <p className="muted small reco-info" role="status">{recommendations?.fallback && <strong className="chip">Repli</strong>}{recommendationInfo}</p>
        {recommendations?.metadata?.confidence !== undefined && <div className="confidence"><span>Personnalisation</span><progress max="1" value={recommendations.metadata.confidence} /><small>{Math.round((recommendations.metadata.confidence || 0) * 100)} % · {recommendations.metadata.history_items} ressource(s) appréciée(s) dans votre historique</small></div>}
        <div className="cards">{recommendations?.items.map(r => card(r, 'recommendations'))}</div></section>
      <section id="catalogue"><div className="section-heading"><div><span className="eyebrow">À EXPLORER</span><h2>Le catalogue</h2></div><span className="muted">Page {page+1}</span></div><div className="filters"><input aria-label="Rechercher une ressource" placeholder="Rechercher une ressource…" value={q} onChange={e => setQ(e.target.value)}/><select aria-label="Cours" value={courseId} onChange={e => setCourseId(e.target.value)}><option value="">Tous les cours</option>{courses.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select><select aria-label="Niveau" value={level} onChange={e => setLevel(e.target.value)}><option value="">Tous niveaux</option>{levels.map(l => <option key={l}>{l}</option>)}</select><select aria-label="Type de ressource" value={kind} onChange={e => setKind(e.target.value)}><option value="">Tous les formats</option><option value="video">Vidéos</option><option value="file">Documents PDF</option></select></div><div className="cards">{items.slice(0,24).map(r => card(r, 'catalogue'))}</div>{items.length === 0 && <p>Aucune ressource ne correspond à votre recherche.</p>}
      <nav className="pager"><button className="secondary" disabled={!page} onClick={()=>{setPage(page-1);document.getElementById('catalogue')?.scrollIntoView()}}>← Précédent</button>
      <span>{page+1}</span><button className="secondary" disabled={items.length<=24} onClick={()=>{setPage(page+1);document.getElementById('catalogue')?.scrollIntoView()}}>Suivant →</button></nav></section>
      </>}

      {view === 'courses' && (course ? <section><button className="text-button" onClick={() => setCourse(null)}>← Tous les cours</button><div className="course-head"><span className="eyebrow">{course.category || 'COURS'} · {course.level || 'Tous niveaux'}</span><h1>{course.title}</h1><p>{course.description}</p><span className="muted">{course.resources.length} ressource(s)</span></div>{data&&<CourseTools key={course.id} h={hub} c={course}/>}<div className="cards">{course.resources.map(r => card(r, 'course'))}</div>{!course.resources.length && <p>Aucune ressource publiée dans ce cours.</p>}</section>
        : <section><div className="section-heading"><div><span className="eyebrow">PARCOURS</span><h2>Les cours</h2></div><span className="muted"> {filteredCourses.length} cours</span></div>
        <div className="filters"><input placeholder="Rechercher un cours, une chaîne, un thème…" aria-label="Rechercher un cours" value={courseQuery} onChange={e=>setCourseQuery(e.target.value)}/>
        <select aria-label="Catégorie" value={category} onChange={e=>setCategory(e.target.value)}><option value="">Toutes les catégories</option>{Array.from(new Set<string>([...courses.map(c=>c.category).filter(Boolean),...(data?.categories||[]).map((x:any)=>x.target)])).map(x=><option value={x} key={x}>{x}</option>)}</select>
        <select value={language} aria-label="Langue du cours" onChange={e=>setLanguage(e.target.value)}><option value="">Toutes les langues</option><option value="FR">Français</option><option value="AR">العربية</option><option value="EN">English</option></select></div>
        <div className="cards">{filteredCourses.map(c => <button key={c.id} className="resource-card course-card" onClick={() => void openCourse(c.id)}><div className="cover course"><Thumbnail id={c.cover}/><span>▶</span><small>{c.resource_count} ressource(s)</small></div><div className="card-body"><span className="eyebrow">{c.category || 'Cours'}</span><h3>{c.title}</h3><p>{c.description}</p><footer>{c.level || 'Tous niveaux'}<span>Voir le cours →</span></footer></div></button>)}</div>{!filteredCourses.length && <p>Aucun cours trouvé.</p>}</section>)}

      {view === 'favorites' && <section><div className="section-heading"><div><span className="eyebrow">VOTRE SÉLECTION</span><h2>Mes favoris</h2></div><span className="muted">{favorites.length} ressource(s)</span></div><div className="cards">{favorites.map(r => card(r, 'favorites'))}</div>{!favorites.length && <p className="muted">Aucun favori pour l’instant : ouvrez une ressource et cliquez sur « Ajouter aux favoris ».</p>}</section>}
      <p className="privacy">Vos interactions servent aux expérimentations du cours. Une pause ou un retour arrière ne permet pas de conclure à une difficulté. Contactez votre enseignant pour toute demande sur vos données.</p>
      </div>{adminView && <Admin onChange={() => setRevision(r => r + 1)} />}
      </>}
    </main></div>
}
createRoot(document.getElementById('root')!).render(<App />)


