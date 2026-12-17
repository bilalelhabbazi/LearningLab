import {useEffect,useState,type Dispatch,type SetStateAction} from 'react'
import {api,clock} from './api'
const labels:Record<string,string>={open:'Ouverture',heartbeat:'Lecture',click:'Clic',impression:'Suggestion visible',attempt:'Quiz',feedback_log:'Avis',pause:'Pause',play:'Lecture',document_open:'Document ouvert',seek:'Déplacement',ended:'Fin',visibility_change:'Visibilité'}
type Feed={real:boolean,version:string,entries:{participant:string,title:string,time:string,kind:string,value:string|number|null}[]}
export default function LiveFeed({refresh}:{refresh:Dispatch<SetStateAction<number>>}){
 const [feed,setFeed]=useState<Feed>(),[offline,setOffline]=useState(false)
 useEffect(()=>{
  let last='',timer=0,update=0
  const controller=new AbortController()
  async function poll(){
   try{
    const data=await api<Feed>('/admin/live?after='+last,{signal:controller.signal})
    if(controller.signal.aborted)return
    setOffline(false);setFeed(data)
    if(last&&last!==data.version&&!update)update=window.setTimeout(()=>{refresh(x=>x+1);update=0},1500)
    last=data.version
   }catch{if(controller.signal.aborted)return;setOffline(true);timer=window.setTimeout(poll,3000);return}
   timer=window.setTimeout(poll,250)
  }
  void poll()
  return ()=>{controller.abort();clearTimeout(timer);clearTimeout(update)}
 },[refresh])
 return <details open className="detail" style={{marginBottom:20}}>
 <summary style={{cursor:'pointer',fontWeight:700,color:offline?'#a04b00':'#087568'}}>● {offline?'Reconnexion…':feed?'Activité en direct':'Connexion…'} {feed&&(feed.real?' · Comptes réels':' · Simulations possibles')}</summary>
 <div style={{overflow:'auto',maxHeight:210}}>
 {feed?.entries.length===0&&<p>En attente de la première interaction.</p>}
 {feed&&feed.entries.length>0&&<table style={{width:'100%',textAlign:'left',fontSize:13}}><thead><tr><th>Réception</th><th>Participant</th><th>Action</th><th>Ressource</th><th>Détail</th></tr></thead>
 <tbody>{feed.entries.map((e,i)=><tr key={i}><td>{new Date(e.time).toLocaleString('fr-FR')}</td><td>{e.participant.slice(-10)}</td><td>{labels[e.kind]||e.kind}</td><td>{e.title}</td><td>{typeof e.value==='number'&&e.kind!=='attempt'?clock(e.value):e.value}</td></tr>)}</tbody></table>}
 </div></details>
}
