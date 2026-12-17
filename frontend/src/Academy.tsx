import { useEffect, useState } from 'react'
import { api, authHeader, type Course, type Resource } from './api'
import './academy.css'

export async function download(path:string,name:string){
  try{
    const response=await fetch('/api'+path,{headers:authHeader()})
    if(!response.ok)throw new Error((await response.json()).detail||'Export indisponible')
    const link=document.createElement('a')
    link.href=URL.createObjectURL(await response.blob())
    link.download=name; link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),20000)
  }catch(e){alert((e as Error).message)}
}
export type Hub={
 data:any; library:Record<string,Resource>; courses:Course[]; interests:string
 act:(payload:any)=>Promise<any>; play:(id:string)=>void; course:(id:string)=>void
 go:(v:any)=>void; saveProfile:(values:string[])=>void
}
export function useLoad(url:string){
 const [value,set]=useState<any>()
 const [err,error]=useState('')
 const [revision,reload]=useState(0)
 useEffect(()=>{
  let live=true
  set(undefined);error('')
  if(url)api(url).then(x=>{if(live)set(x)}).catch(e=>{if(live)error(e.message)})
  return ()=>{live=false}
 },[url,revision])
 return {value,err,refresh:()=>reload(n=>n+1)}
}
function List({ids,h}:{ids:string[],h:Hub}){
 const rs=ids.map(id=>h.library[id]).filter(Boolean)
 return <div className="lesson-list">{rs.map(r=><button key={r.id} onClick={()=>h.play(r.id)}>
 {r.youtube_id?<img loading="lazy" alt="" src={'https://i.ytimg.com/vi/'+r.youtube_id+'/mqdefault.jpg'}/>:<b>▤</b>}
 <span><strong>{r.title}</strong><small>{r.level} · {h.data.progress[r.id]||0}%</small></span>
 <b>{h.data.scores[r.id]?.score>=70?'✓':'▶'}</b></button>)}
 {!rs.length&&<p className="muted">Aucune ressource pour le moment.</p>}</div>
}
export function Smart({h}:{h:Hub}){
 const [query,set]=useState('')
 const {value,err}=useLoad(query?'/academy/search?q='+encodeURIComponent(query):'')
 return <details className="sheet"><summary>Recherche intelligente</summary>
 <form className="flexline" onSubmit={e=>{e.preventDefault();set(String(new FormData(e.currentTarget).get('q')).trim())}}>
 <input aria-label="Rechercher par notion" name="q" maxLength={150} required placeholder="IA, tableaux, بايثون…"/><button className="primary">Rechercher</button></form>
 {err}{value&&<List ids={value} h={h}/>}</details>
}
function Quiz({h,id,onLevel}:{h:Hub,id:string,onLevel?:(l:string)=>void}){
 const {value,err}=useLoad('/academy/lesson/'+id)
 const [result,setResult]=useState<any>()
 const [busy,setBusy]=useState(false)
 if(!value)return <p>{err||'Chargement…'}</p>
 return <form className="quiz" onSubmit={async e=>{
   e.preventDefault();setBusy(true)
   const fields=new FormData(e.currentTarget)
   const r=await h.act({kind:'quiz',target:id,answers:value.quiz.map((_:any,i:number)=>Number(fields.get('q'+i)))})
   if(r){setResult(r);if(r.level)onLevel?.(r.level)}
   setBusy(false)
 }}>
 <p className="muted">{value.source} · {value.quiz.length} questions</p>
 {value.quiz.map((q:any,i:number)=><fieldset key={i}><legend>{i+1}. {q.prompt}</legend>
 {q.choices.map((a:string,j:number)=><label key={j}><input name={'q'+i} type="radio" value={j} required onChange={()=>setResult(null)}/> {a}</label>)}
 {result&&<strong>✓ {result.corrections[i]}</strong>}</fieldset>)}
 <button disabled={busy} className="primary">Valider mes réponses</button>
 {result&&<p className="tint" role="status"><b>{result.score}% · {result.level||(result.score>=70?'Quiz validé':'Révision recommandée')}</b><br/>{result.misses.length?'À revoir · '+result.misses.join(', '):'Toutes les réponses sont correctes.'}</p>}
 </form>
}
function Profile({h}:{h:Hub}){
 const p=h.data.profile
 const [level,set]=useState(p.level||'Débutant')
 return <><details className="sheet"><summary>Test de positionnement</summary>{h.data.placement?.level&&<p>{h.data.placement.score}% · {h.data.placement.level}</p>}<Quiz id="position" h={h} onLevel={set}/></details>
 <form className="sheet stack" onSubmit={async e=>{
   e.preventDefault()
   const f=new FormData(e.currentTarget)
   const interests=String(f.get('interests')).split(',').map(s=>s.trim()).filter(Boolean)
   const done=await h.act({kind:'profile',name:f.get('name'),goal:f.get('goal'),minutes:Number(f.get('minutes')),level,interests,board:f.has('board')})
   if(done){h.saveProfile(interests);h.go('path')}
 }}>
 <label>Nom affiché sur le certificat et le classement<input name="name" defaultValue={p.name} maxLength={50} required/></label>
 <label>Mon objectif<select name="goal" defaultValue={p.goal}>{h.data.goals.map((g:string)=><option key={g}>{g}</option>)}</select></label>
 <label>Mon niveau<select value={level} onChange={e=>set(e.target.value)}>{['Débutant','Intermédiaire','Avancé'].map(l=><option key={l}>{l}</option>)}</select></label>
 <label>Centres d’intérêt<input name="interests" defaultValue={h.interests} placeholder="Python, SQL, React…"/></label>
 <label>Objectif quotidien en minutes<input name="minutes" type="number" min="1" max="480" required defaultValue={p.minutes||20}/></label>
 <label className="check"><input type="checkbox" name="board" defaultChecked={p.board}/> Afficher mon nom et mes XP dans le classement public</label>
 <button className="primary">Créer mon parcours</button></form></>
}
function Planner({h}:{h:Hub}){
 const [day,select]=useState(h.data.today)
 const [month,setMonth]=useState(day.slice(0,7))
 const [year,m]=month.split('-').map(Number)
 const first=(new Date(year,m-1,1).getDay()+6)%7
 const count=new Date(year,m,0).getDate()
 const plans=h.data.plans
 const shift=(n:number)=>setMonth(new Date(Date.UTC(year,m-1+n,1)).toISOString().slice(0,7))
 return <div className="split"><section className="sheet">
 <div className="flexline"><button className="secondary" onClick={()=>shift(-1)}>←</button><b>{month}</b><button className="secondary" onClick={()=>shift(1)}>→</button></div>
 <div className="month" dir="ltr">{'LMMJVSD'.split('').map((v,i)=><small key={i}>{v}</small>)}
 {Array.from({length:first},(_,i)=><span key={'space'+i}/>)}
 {Array.from({length:count},(_,i)=>{
 const date=month+'-'+String(i+1).padStart(2,'0')
 return <button key={date} aria-pressed={date===day} onClick={()=>select(date)}>{i+1}{plans.some((p:any)=>p.day===date)&&' •'}</button>
 })}</div></section>
 <section className="sheet"><h3>{day}</h3><form className="stack" onSubmit={async e=>{
 e.preventDefault();const form=e.currentTarget
 if(await h.act({kind:'plan',day,...Object.fromEntries(new FormData(form))}))form.reset()
 }}><input name="text" required placeholder="Sujet à réviser"/><input type="time" required defaultValue="18:00" name="hour"/>
 <select name="target"><option value="">Sans cours associé</option>{h.courses.map(c=><option key={c.id} value={c.id}>{c.title}</option>)}</select>
 <button className="primary">Planifier</button></form>
 {plans.filter((p:any)=>p.day===day).sort((a:any,b:any)=>a.hour.localeCompare(b.hour)).map((p:any)=><div className="tint" key={p.id}><b>{p.hour}</b> {p.text}
 {p.target&&<button className="text-button" onClick={()=>h.course(p.target)}>Cours</button>}
 <button className="text-button" onClick={()=>h.act({kind:'remove',target:p.id})}>Retirer</button></div>)}</section></div>
}

function Discussion({h,id}:{h:Hub,id:string}){
 const {value,err,refresh}=useLoad('/academy/discuss/'+id)
 const [parent,set]=useState('')
 return <div><h3>Discussion et questions</h3>
 {err}<button className="text-button" onClick={refresh}>Actualiser</button>
 {value?.map((x:any)=><div key={x.id} className="tint">
 <b>{x.author}</b> <small>{x.time.slice(0,10)}</small>
 {x.parent&&<blockquote>{value.find((p:any)=>p.id===x.parent)?.text||'Message précédent'}</blockquote>}
 <p>{x.text}</p><button className="text-button" onClick={()=>set(x.id)}>Répondre</button>
 {x.mine?<button className="text-button" onClick={async()=>{await h.act({kind:'remove',target:x.id});refresh()}}>Retirer</button>:<Report h={h} id={x.id}/>}</div>)}
 <form className="stack" onSubmit={async e=>{
 e.preventDefault();const form=e.currentTarget
 if(await h.act({kind:'post',target:id,text:new FormData(form).get('text'),parent})){set('');form.reset();refresh()}
 }}>{parent&&<button type="button" className="text-button" onClick={()=>set('')}>↳ {value?.find((p:any)=>p.id===parent)?.author} ×</button>}
 <textarea name="text" required maxLength={2000} placeholder="Poser une question ou partager une idée…"/><button className="primary">Publier</button></form></div>
}
function Report({h,id}:{h:Hub,id:string}){
 const [done,set]=useState(false)
 return <button className="text-button" disabled={done} onClick={async()=>{
 const text=prompt('Quel problème avez-vous rencontré ?')
 if(text&&await h.act({kind:'report',target:id,text}))set(true)
 }}>{done?'Signalé':'Signaler'}</button>
}
function Tutor({id}:{id:string}){
 const {value,err}=useLoad('/academy/lesson/'+id)
 const [chat,set]=useState<{q:string,a:string}[]>([])
 return <div className="stack"><h3>Résumé · {value?.source}</h3>
 {err}<ul>{value?.summary.map((s:string,i:number)=><li key={i}>{s}</li>)}</ul>
 <b>Assistant du cours</b><small>Réponses extraites des supports disponibles. Aucune transcription YouTube automatique.</small>
 {chat.map((x,i)=><div className="tint" key={i}><b>{x.q}</b><p>{x.a}</p></div>)}
 <form className="flexline" onSubmit={async e=>{e.preventDefault();const form=e.currentTarget;const q=String(new FormData(form).get('q'));form.reset()
 try{const response=await api('/academy/lesson/'+id+'?q='+encodeURIComponent(q))
 set(prev=>[...prev,{q,a:response.answer.join(' ')||'Je ne trouve pas cette notion dans le support. Essayez le forum du cours.'}])}catch(e){alert((e as Error).message)}
 }}><input required name="q" maxLength={400} placeholder="Posez une question…"/><button className="primary">Envoyer</button></form></div>
}
export function Lesson({h,r,control}:{h:Hub,r:Resource,control:any}){
 const [tab,set]=useState('Quiz')
 const d=h.data
 const {value}=useLoad('/academy/search?q=similar&source='+r.id)
 const notes=d.notes.filter((n:any)=>n.target===r.id)
 return <div className="lab">
 <div className="flexline">
 {['later','hide'].map((kind,i)=><button key={kind} className="secondary" onClick={()=>h.act({kind,target:r.id})}>
 {(i?d.hidden:d.later).includes(r.id)?(i?'Réafficher':'Retirer de ma liste'):(i?'Pas intéressé':'Regarder plus tard')}</button>)}
 <Report h={h} id={r.id}/></div>
 <div className="switches">{['Quiz','Notes','Assistant','Discussion','Similaires'].map(x=><button key={x} aria-pressed={x===tab} onClick={()=>set(x)}>{x}</button>)}</div>
 {tab==='Quiz'&&<><p>{d.scores[r.id]?'Dernier résultat · '+d.scores[r.id].score+'%':'Seuil de réussite · 70 %'}</p><Quiz h={h} id={r.id}/></>}
 {tab==='Notes'&&<><form className="stack" onSubmit={async e=>{
 e.preventDefault();const form=e.currentTarget
 if(await h.act({kind:'note',target:r.id,text:new FormData(form).get('text'),position:control.current.position()||0}))form.reset()
 }}><textarea name="text" maxLength={2000} required placeholder="Ma note privée…"/><button className="primary">Noter à cet instant</button></form>
 {notes.map((n:any)=><div className="tint" key={n.id}><button className="secondary" onClick={()=>control.current.seek?.(n.position)}>▶ {Math.floor(n.position/60)}:{String(Math.floor(n.position%60)).padStart(2,'0')}</button> {n.text} <button className="text-button" onClick={()=>h.act({kind:'remove',target:n.id})}>Retirer</button></div>)}</>}
 {tab==='Assistant'&&<Tutor id={r.id}/>}
 {tab==='Discussion'&&<Discussion h={h} id={r.id}/>}
 {tab==='Similaires'&&value&&<List ids={value} h={h}/>}
 </div>
}
export function CourseTools({h,c}:{h:Hub,c:Course}){
 const d=h.data,stats=d.courses[c.id]
 const [copied,set]=useState(false)
 return <div className="lab sheet">
 {stats&&<><b>{stats.done}/{stats.total} leçons terminées · {stats.passed} quiz validés</b>
 <progress max={stats.total} value={stats.done}/><p className="muted">Attestation après 90 % de chaque vidéo et au moins 70 % à chaque quiz. Ouvrez les PDF pour valider leur lecture.</p></>}
 <div className="flexline"><button className="primary" onClick={()=>h.act({kind:'enroll',target:c.id})}>{d.enrolled.includes(c.id)?'Me désinscrire':'M’inscrire au cours'}</button>
 {stats&&<button className="secondary" onClick={()=>h.play(stats.next)}>Continuer</button>}
 <button className="secondary" onClick={async()=>{const link=location.origin+'/#cours/'+encodeURIComponent(c.id);try{await navigator.clipboard.writeText(link);set(true)}catch{prompt('Lien à copier',link)}}}>{copied?'Lien copié':'Partager'}</button>
 {stats?.eligible&&<button className="primary" onClick={()=>download('/academy/certificate/'+c.id,'attestation.pdf')}>Certificat PDF</button>}<Report h={h} id={c.id}/></div>
 <details><summary>Forum du cours</summary><Discussion key={c.id} h={h} id={c.id}/></details></div>
}
function CourseList({h,ids}:{h:Hub,ids:string[]}){
 return <>{ids.map((id,i)=>{
 const c=h.courses.find(x=>x.id===id),s=h.data.courses[id]
 return c&&<button key={id} className="pathstep" onClick={()=>h.course(id)}>
 <b>{s?.eligible?'✓':String(i+1).padStart(2,'0')}</b><span><strong>{c.title}</strong><small>{c.level} · {s?.done||0}/{s?.total||0} leçons</small></span><progress value={s?.done||0} max={s?.total||1}/><span>→</span></button>
 })}{!ids.length&&<button className="secondary" onClick={()=>h.go('courses')}>Explorer les cours</button>}</>
}
export function Continue({h}:{h:Hub}){
 const d=h.data
 const id=d.history.find((x:string)=>(d.progress[x]||0)<90)
 return <div className="lab sheet">
 <div className="flexline"><b>{d.profile.goal||'Choisissez votre objectif'}</b><button className="secondary" onClick={()=>h.go('profile')}>{d.profile.goal?'Mon profil':'Personnaliser mon parcours'}</button></div>
 {id&&<><h3>Continuer à apprendre</h3><List ids={[id]} h={h}/></>}</div>
}
export function Academy({h,view}:{h:Hub,view:string}){
 const d=h.data,p=d.profile
 const [tab,set]=useState('Mes cours')
 const tabs=['Mes cours','Historique','À regarder','Mes notes','Masqués']
 return <div className="lab">
 <div className="labtop"><span className="eyebrow">LEARNING LAB</span><h1>{{profile:'Mon profil',path:'Mon parcours',library:'Ma bibliothèque',calendar:'Planning',awards:'Défis et badges',inbox:'Notifications'}[view]}</h1></div>
 {view==='profile'&&<Profile h={h}/>}
 {view==='path'&&<>
 <div className="stats">{[[p.level||'—','Niveau'],[d.minutes+'/'+(p.minutes||20),'Minutes aujourd’hui'],[d.streak,'Jours consécutifs'],[d.xp,'Points XP']].map(([n,label])=><div key={label}><b>{n}</b>{label}</div>)}</div>
 <section className="sheet"><div className="flexline"><h2>{p.goal||'Mon objectif'}</h2><button className="secondary" onClick={()=>h.go('profile')}>Modifier mon profil</button></div>
 {d.gaps.length>0&&<><h3>À revoir en priorité</h3>{d.gaps.map((g:any)=><button className="secondary" key={g.target} onClick={()=>h.play(g.review||g.target)}>{g.score}% · {g.misses.join(' / ')} →</button>)}</>}
 <CourseList h={h} ids={d.path}/></section>
 <section className="sheet"><h2>Apprécié par des profils similaires</h2>{d.peers.length?<List h={h} ids={d.peers}/>:<p>Notez quelques vidéos pour découvrir les suggestions de profils proches.</p>}</section></>}
 {view==='calendar'&&<Planner h={h}/>}
 {view==='library'&&<section className="sheet"><div className="switches">{tabs.map(t=><button key={t} aria-pressed={tab===t} onClick={()=>set(t)}>{t}</button>)}</div>
 {tab===tabs[0]?<CourseList h={h} ids={d.enrolled}/>:tab===tabs[3]?<>{d.notes.map((n:any)=><button className="pathstep" key={n.id} onClick={()=>h.play(n.target)}><b>{Math.floor(n.position)}s</b><span>{n.text}<small>{h.library[n.target]?.title}</small></span></button>)}{!d.notes.length&&<p>Aucune note.</p>}</>:<List h={h} ids={tab===tabs[1]?d.history:tab===tabs[2]?d.later:d.hidden}/>}</section>}
 {view==='awards'&&<><div className="stats">{[[d.rank,'Rang'],[d.xp,'Points XP'],[d.streak,'Jours consécutifs'],[d.week+'/4','Défi de la semaine']].map(([n,l])=><div key={l}><b>{n}</b>{l}</div>)}</div>
 <div className="sheet"><h2>Défi hebdomadaire</h2><p>Étudiez une minute ou passez un quiz sur quatre jours distincts cette semaine.</p><progress max={4} value={d.week}/>
 <h3>Mes badges</h3>{d.badges.map((b:string)=><span className="reward" key={b}>★ {b}</span>)}<p>+10 XP par leçon terminée et +20 XP par dernier quiz réussi. Les répétitions ne cumulent pas de points.</p></div>
 <section className="sheet"><h2>Classement volontaire</h2><p>Participation depuis Mon profil.</p>{d.leaders.map((x:any,i:number)=><div className="pathstep" key={i}><b>{i+1}</b><strong>{x.name}</strong><span>{x.xp} XP</span></div>)}</section></>}
 {view==='inbox'&&<section className="sheet">
 <p className="tint">{d.minutes>=(p.minutes||20)?'Objectif atteint !':'Objectif du jour · '+((p.minutes||20)-d.minutes)+' min restantes'}</p>
 {d.plans.filter((x:any)=>x.day===d.today).map((x:any)=><p className="tint" key={x.id}>{x.hour} · {x.text}</p>)}
 {d.gaps.map((x:any)=><button key={x.id} className="pathstep" onClick={()=>h.play(x.target)}>Réviser · {x.misses.join(', ')}</button>)}
 {d.history.length>0&&<button className="pathstep" onClick={()=>h.play(d.history[0])}>Continuer · {h.library[d.history[0]]?.title}</button>}{d.messages.map((x:any)=><button className="pathstep" key={x.id} onClick={()=>h.library[x.target]?h.play(x.target):h.course(x.target)}>{x.time>d.read?'● ':''}{x.text}</button>)}
 <button className="secondary" onClick={()=>h.act({kind:'read'})}>Tout marquer comme lu</button></section>}
 </div>
}

