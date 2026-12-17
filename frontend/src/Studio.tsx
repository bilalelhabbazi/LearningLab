import {useEffect,useState} from 'react'
import {api} from './api'
import {useLoad,download} from './Academy'

function Grid({values,x,y}:{values:number[][],x:string[],y:string[]}){
 const [info,set]=useState('')
 return <><div className="matrix"><table><thead><tr><th>↓ / →</th>{x.map((v,i)=><th key={i} title={v}>{v.slice(0,10)}</th>)}</tr></thead>
 <tbody>{values.map((row,i)=><tr key={i}><th title={y[i]}>{y[i].slice(0,14)}</th>{row.map((v,j)=><td key={j}><button title={y[i]+' × '+x[j]} onClick={()=>set(y[i]+' × '+x[j]+' = '+v)} style={{background:v<0?'#ffcfbb':'rgba(73,178,133,'+Math.abs(v)+')'}}>{v.toFixed(2)}</button></td>)}</tr>)}</tbody></table></div>
 <p role="status">{info||'Sélectionnez une cellule pour afficher le détail.'}</p></>
}
function Matrix({courses}:{courses:any[]}){
 const [course,choose]=useState('')
 const [page,set]=useState(0), [offset,shift]=useState(0),[tab,change]=useState('Interactions')
 const {value:d,err}=useLoad('/studio/insights?course='+course+'&page='+page+'&offset='+offset)
 const names=['Interactions','Profils similaires','Vidéos similaires']
 return <section className="sheet stack"><select aria-label="Cours" onChange={e=>{choose(e.target.value);set(0);shift(0)}}><option value="">Tous les cours</option>{courses.map(c=><option key={c.id} value={c.id}>{c.title}</option>)}</select>
 {err||!d?<p>{err||'Chargement…'}</p>:<>
 <h3>Abandons précoces · {d.videoCount?Math.round(d.abandoned/d.videoCount*100)+'%':'—'}</h3><p>{d.abandoned} sur {d.videoCount} couples participant-vidéo ouverts avec moins de 10 % de couverture. Indicateur descriptif, données simulées incluses le cas échéant.</p>
 <div className="switches">{names.map(n=><button key={n} aria-pressed={tab===n} onClick={()=>change(n)}>{n}</button>)}</div>
 <p>Scores d’intérêt de −1 à 1 ou similarité cosinus des scores positifs sur toute la sélection.</p>
 {d.users.length>0&&d.resources.length>0?<Grid key={tab+page+offset+course} values={tab===names[0]?d.matrix:tab===names[1]?d.people:d.videos}
 x={tab===names[1]?d.users.map((s:string)=>s.slice(-8)):d.resources} y={tab===names[2]?d.resources:d.users.map((s:string)=>s.slice(-8))}/>:<p>Aucune interaction.</p>}
 <div className="flexline"><button disabled={!page} onClick={()=>set(page-1)}>←</button> Profils {page+1}/{Math.ceil(d.totalUsers/12)} <button disabled={(page+1)*12>=d.totalUsers} onClick={()=>set(page+1)}>→</button>
 <button disabled={!offset} onClick={()=>shift(offset-1)}>←</button> Ressources {offset+1}/{Math.ceil(d.totalResources/12)} <button disabled={(offset+1)*12>=d.totalResources} onClick={()=>shift(offset+1)}>→</button></div></>}
 </section>
}
function Editor({rid,save}:{rid:string,save:any}){
 const {value:v,err}=useLoad('/studio/material/'+rid)
 const [questions,set]=useState<any[]>([])
 useEffect(()=>{set(v?.saved.quiz||[])},[v])
 if(!v)return <p>{err||'Chargement…'}</p>
 function patch(i:number,key:string,val:any){set(questions.map((q,j)=>j===i?{...q,[key]:val}:q))}
 return <form className="sheet stack" onSubmit={e=>{e.preventDefault();save({action:'material',target:rid,quiz:questions,transcript:new FormData(e.currentTarget).get('transcript')})}}>
 <label>Transcription ou fiche autorisée<textarea maxLength={60000} rows={7} name="transcript" defaultValue={v.saved.transcript} placeholder="Ajoutez plusieurs phrases complètes. Le résumé et les questions sont calculés localement."/></label>
 <p>Sans questions manuelles, la plateforme génère un quiz à partir du texte enregistré ou des notions du cours.</p>
 <details><summary>Quiz actuellement publié</summary>{v.generated.map((q:any,i:number)=><p key={i}>{q.prompt} → {q.choices[q.answer]}</p>)}</details>
 {!questions.length&&<button className="secondary" type="button" onClick={()=>set(v.generated)}>Modifier le quiz publié</button>}
 {questions.map((q,i)=><fieldset key={i} className="stack"><legend>Question {i+1}</legend><input required placeholder="Énoncé" value={q.prompt} onChange={e=>patch(i,'prompt',e.target.value)}/>
 <small>Cocher la bonne réponse</small>
 {q.choices.map((c:string,j:number)=><div className="flexline" key={j}><input type="radio" aria-label="Réponse correcte" checked={q.answer===j} onChange={()=>patch(i,'answer',j)}/><input required value={c} onChange={e=>patch(i,'choices',q.choices.map((v:string,k:number)=>k===j?e.target.value:v))}/></div>)}
 <input placeholder="Notion à revoir" value={q.tip} onChange={e=>patch(i,'tip',e.target.value)}/><button type="button" className="text-button" onClick={()=>set(questions.filter((_,j)=>j!==i))}>Retirer</button></fieldset>)}
 <div className="flexline"><button type="button" className="secondary" disabled={questions.length>=20} onClick={()=>set([...questions,{prompt:'',choices:['','',''],answer:0,tip:''}])}>+ Question</button><button className="primary">Publier</button></div></form>
}

export function Studio({onChange}:{onChange:()=>void}){
 const tabs=['Suivi','Quiz','Matrices','Recommandations','Catégories','Modération','Synchronisation','Exports']
 const [tab,set]=useState(tabs[0])
 const {value:d,err,refresh}=useLoad('/studio')
 const {value:courses=[]}=useLoad('/courses')
 const {value:library=[]}=useLoad('/academy/library')
 const [cid,choose]=useState(''),[rid,pick]=useState(''),[uid,person]=useState('')
 const {value:comparison,err:compareErr}=useLoad(uid?'/studio/compare/'+uid:'')
 const [notice,say]=useState(''),[busy,wait]=useState(false),[check,report]=useState<any>()
 async function save(payload:any){
  say('');wait(true)
  try{
   const r=await api('/studio',{method:'POST',body:JSON.stringify(payload)})
   if(payload.action==='check')report(r)
   say(r.added!==undefined?r.added+' vidéos ajoutées':'Enregistré')
   person('');refresh();onChange()
  }catch(e){say((e as Error).message)}finally{wait(false)}
 }
 if(!d)return <p>{err||'Chargement…'}</p>
 const selectCourse=<select aria-label="Sélection du cours" value={cid} onChange={e=>{choose(e.target.value);pick('')}}><option value="">Choisir un cours</option>{courses.map((c:any)=><option key={c.id} value={c.id}>{c.title}</option>)}</select>
 const current=d.attempts.filter((a:any)=>!cid||a.course===cid)
 const averages=current.reduce((n:number,x:any)=>n+x.score,0)
 const pre=d.parameters
 return <div className="lab"><div className="labtop"><span className="eyebrow">ADMINISTRATION</span><h1>Atelier pédagogique</h1></div>
 <div className="switches">{tabs.map(t=><button key={t} aria-pressed={t===tab} onClick={()=>{set(t);say('')}}>{t}</button>)}</div>
 {(notice||busy)&&<p className="tint" role="status">{busy?'Traitement…':notice}</p>}
 {tab===tabs[0]&&<section className="sheet"><h2>Suivi des comptes</h2><p>{d.model} · Indicateur d’absence de nouvelle séance dans les 14 prochains jours. {d.simulated&&'Les données incluent des simulations.'} À interpréter avec prudence.</p>
 {d.users.map((u:any)=><details key={u.id}><summary>{u.email} · {u.role} {u.blocked?'· Suspendu':''}</summary>
 <p>{u.attempts} tentatives · Moyenne {u.average??'—'} % · Risque indicatif {u.risk??'—'} %</p>
 {u.role==='learner'&&<form className="stack" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);save({action:'account',target:u.id,email:f.get('email'),password:f.get('password'),on:f.has('block')})}}>
 <input type="email" name="email" required defaultValue={u.email}/><input type="password" minLength={12} name="password" autoComplete="new-password" placeholder="Nouveau mot de passe facultatif"/>
 <label className="check"><input type="checkbox" name="block" defaultChecked={u.blocked}/> Suspendre le compte</label><button className="primary">Enregistrer</button></form>}</details>)}
 <p>Création dans Contenus et comptes. Suppression dans Interactions.</p>
 <h2>Cours les mieux notés</h2>{d.rated.map((r:any,i:number)=><div className="pathstep" key={i}><b>{i+1}</b><strong>{r.title}</strong><progress value={r.mean} max={5}/><span>{r.mean} / 5 · {r.count} avis</span></div>)}</section>}
 {tab===tabs[1]&&<><div className="sheet stack">{selectCourse}
 <h3>{current.length} tentatives · {current.length?Math.round(averages/current.length)+' % de moyenne':'Aucune note'}</h3>
 {current.length>0&&<><p>{current.filter((x:any)=>x.score>=70).length} réussites · Notions à revoir</p><p>{Array.from(new Set(current.flatMap((x:any)=>x.misses))).slice(0,25).join(' · ')||'—'}</p></>}
 <select value={rid} onChange={e=>pick(e.target.value)}><option value="">Choisir la leçon</option>{library.filter((r:any)=>!cid||r.course_id===cid).map((r:any)=><option key={r.id} value={r.id}>{r.title}</option>)}</select></div>
 {rid&&<Editor key={rid} rid={rid} save={save}/>}</>}
 {tab===tabs[2]&&<Matrix courses={courses}/>}
 {tab===tabs[3]&&<><form className="sheet stack" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);save({action:'parameters',alpha:Number(f.get('alpha')),beta:Number(f.get('beta')),warmup:Number(f.get('warmup'))})}}>
 <h2>Hybride en production</h2><p>Ces paramètres s’appliquent aux prochaines suggestions. La comparaison ci-dessous isole l’effet de l’historique avant adaptation du parcours.</p>
 {['alpha','beta','warmup'].map((k,i)=><label key={k}>{['α · Contenu','β · Interactions','Seuil de personnalisation'][i]}<input name={k} type="number" required min={i===2?1:0} max={i===2?50:1} step={i===2?1:.01} defaultValue={pre[k]}/></label>)}<button className="primary">Appliquer</button></form>
 <section className="sheet"><select value={uid} onChange={e=>person(e.target.value)}><option value="">Comparer pour un compte</option>{d.users.map((u:any)=><option key={u.id} value={u.id}>{u.email}</option>)}</select>{compareErr}
 {comparison&&<div className="split">{['cold','warm'].map((k,i)=><section key={k}><h3>{i?'Avec historique':'Sans historique'}</h3><ol>{comparison[k].map((title:string,n:number)=><li key={n}>{title}</li>)}</ol></section>)}</div>}</section></>}
 {tab===tabs[4]&&<section className="sheet stack"><h2>Catégories et sous-catégories</h2><form className="stack" onSubmit={e=>{e.preventDefault();save({action:'category',...Object.fromEntries(new FormData(e.currentTarget))})}}>
 <input name="name" required maxLength={80} placeholder="Nom à créer ou reclasser"/><select name="parent"><option value="">Catégorie principale</option>{d.categories.filter((x:any)=>!x.parent).map((x:any)=><option key={x.id}>{x.target}</option>)}</select><button className="primary">Enregistrer</button></form>
 {d.categories.map((x:any)=><div key={x.id}>{x.parent&&x.parent+' → '}{x.target} <button className="text-button" onClick={()=>save({action:'uncategory',target:x.id})}>Retirer du répertoire</button></div>)}
 <h3>Affecter un cours</h3>{selectCourse}<form className="stack" onSubmit={e=>{e.preventDefault();save({action:'assign',target:cid,name:new FormData(e.currentTarget).get('name')})}}><select name="name">{d.categories.map((x:any)=><option key={x.id}>{x.target}</option>)}</select><button disabled={!cid||!d.categories.length} className="primary">Affecter</button></form></section>}
 {tab===tabs[5]&&<section className="sheet"><h2>Signalements · {d.reports.length}</h2>
 {d.reports.map((r:any)=><div className="tint" key={r.id}><b>{r.content}</b><p>{r.text}</p>{r.post&&<button className="secondary" onClick={()=>save({action:'moderate',target:r.target,on:true})}>Masquer</button>} <button className="secondary" onClick={()=>save({action:'resolve',target:r.id})}>Traité</button></div>)}
 <h3>Discussions récentes</h3>{d.posts.map((x:any)=><div className="tint" key={x.id}><b>{x.author}</b> {x.text} <button className="text-button" onClick={()=>save({action:'moderate',target:x.id,on:!x.hidden})}>{x.hidden?'Rétablir':'Masquer'}</button></div>)}</section>}
 {tab===tabs[6]&&<section className="sheet stack"><h2>Actualisation YouTube</h2><p>Nécessite YOUTUBE_API_KEY. Les playlists activées sont vérifiées quotidiennement quand le serveur fonctionne. Les nouvelles vidéos sont ajoutées sans supprimer les anciennes.</p>{selectCourse}
 {cid&&<button className="primary" disabled={busy} onClick={()=>save({action:'sync',target:cid,on:!d.sync.includes(cid)})}>{d.sync.includes(cid)?'Désactiver la synchronisation':'Importer et activer la synchronisation'}</button>}
 {d.logs.map((x:any)=><p key={x.id}>{courses.find((c:any)=>c.id===x.target)?.title} · {x.time.slice(0,10)} · {x.added} ajouts</p>)}
 <button className="secondary" disabled={busy} onClick={()=>save({action:'check'})}>Détecter les vidéos indisponibles</button>
 {check&&<><p>{check.checked} contrôlées · {check.unavailable.length} indisponibles</p>{check.unavailable.map((x:any)=><div key={x.id}>{x.title}</div>)}</>}</section>}
 {tab===tabs[7]&&<section className="sheet"><h2>Exporter les interactions</h2><p>Synthèse pseudonymisée par participant et ressource sur les données conservées. Le JSON détaillé couvre les 30 derniers jours.</p>
 <div className="flexline">{['xlsx','csv','pdf','json'].map(f=><button key={f} className="secondary" onClick={()=>download(f==='json'?'/admin/exports':'/studio/export/'+f,'interactions.'+f)}>{f.toUpperCase()}</button>)}</div></section>}
 </div>
}

