import { queuePlayer, flushTracking, api, type Progress, type Resource } from './api'

// Collecte commune (lecteur YouTube) : même contrat d'événements que le lecteur MP4 (docs/EVENTS.md).
export function createCollector(resource: Resource, sessionId: string, setStatus: (s: string) => void, onProgress: (p: Progress) => void) {
  let sequence=0, dirty=false, disposed=false, busy=false
  const emit=(event_type:string,position:number,payload={})=>{
    dirty=true
    queuePlayer({ schema_version: 1, event_id: crypto.randomUUID(), session_id: sessionId, resource_id: resource.id, sequence: ++sequence, event_type, occurred_at: new Date().toISOString(), position_seconds: Math.max(0, Math.min(position, resource.duration)), payload })
  }
  const flush=async(keepalive=false)=>{
    if(!dirty||busy)return
    busy=true;dirty=false
    try{
      if(!await flushTracking(keepalive))throw Error()
      if(disposed)return
      const p=await api<Progress>('/resources/'+resource.id+'/progress')
      if(!disposed){onProgress(p);setStatus('Interactions enregistrées')}
    }catch{dirty=true;if(!disposed)setStatus('Synchronisation à vérifier')}
    finally{busy=false}
  }
  const timer=setInterval(()=>void flush(),1200)
  return {emit,flush,dispose:()=>{disposed=true;clearInterval(timer);void flushTracking(true)}}
}
