let token = ''
export function setToken(value: string) { token = value; if (!value) owner='' }
export function authHeader(): Record<string, string> { return token ? { Authorization: `Bearer ${token}` } : {} }
export async function api<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch('/api' + path, { ...options, headers: { ...(options.body instanceof Blob ? {} : { 'Content-Type': 'application/json' }), ...authHeader(), ...options.headers } })
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(typeof data.detail === 'string' ? data.detail : `Erreur ${response.status}`)
  }
  return response.status === 204 ? undefined as T : response.json()
}
export type Resource = { id: string; title: string; description: string; topic: string; level: string; kind: 'video' | 'file'; duration: number; url: string; tags: string[]; course_id?: string | null; source?: 'minio' | 'youtube' | 'url'; youtube_id?: string | null; average_rating?: number | null; rating_count?: number; reason?: string; rank?: number; score?: number; explanation?: Record<string, number | boolean>; already_consumed?: boolean }
export type Progress = { position_seconds: number; coverage: number; covered_seconds: number; event_count: number; intervals?: [number, number][]; played_seconds?: number; replayed_seconds?: number }
export type Course = { cover?: string; id: string; title: string; description: string; category: string; level: string; resource_count: number | null }
export type Feedback = { favorite: boolean; useful: boolean | null; rating: number | null }

// Clics et impressions (catalogue, favoris, cours, recommandations) : file bornée, envoi groupé, idempotent.
type UiEvent = { id: string; resource_id: string; event_type: 'click' | 'impression'; context: 'catalogue' | 'recommendations' | 'favorites' | 'course'; request_id?: string; algorithm?: string; rank?: number }

type Item={id?:string,event_id?:string,[key:string]:unknown}
let owner=''
const memory=new Map<string,Item>()
const sending=new Map<string,Promise<boolean>>()
export function bindTracking(id:string){
  if(!id)throw Error('Compte introuvable')
  owner='learninglab:v2:'+id+':'
  try{
    for(const key of Object.keys(localStorage))if(key.startsWith(owner)){
      try{memory.set(key,JSON.parse(localStorage.getItem(key)!))}catch{}
    }
  }catch{}
  void flushTracking()
}
function enqueue(item:Item){
  if(!owner)return
  const key=owner+(item.event_id||item.id)
  memory.set(key,item)
  try{localStorage.setItem(key,JSON.stringify(item))}catch{console.warn('Stockage local indisponible')}
}
export function track(event: Omit<UiEvent,'id'>){enqueue({...event,id:crypto.randomUUID()})}
export function queuePlayer(event:Item){enqueue(event)}
async function drain(prefix:string,keepalive:boolean){
  let ok=true
  try{
    for(const player of [true,false]){
      while(owner===prefix && token){
        const events=Array.from(memory).filter(([k,v])=>k.startsWith(prefix)&&!!v.event_id===player).slice(0,20).map(([,v])=>v)
        if(!events.length)break
        const response=await api(player?'/events/batch':'/ui-events',{method:'POST',body:JSON.stringify({events}),keepalive})
        let count=0
        for(const r of response.results){
          const id=r.event_id||r.id
          if(!events.some(v=>(v.event_id||v.id)===id))continue
          if(r.status==='rejected'){ok=false;console.warn('Interaction refusée',r.reason)}
          else if(!['accepted','duplicate'].includes(r.status))continue
          memory.delete(prefix+id);count++
          try{localStorage.removeItem(prefix+id)}catch{}
        }
        if(count!==events.length)return false
        if(keepalive)break
      }
    }
    return ok
  }catch{return false}
}
export function flushTracking(keepalive=false):Promise<boolean>{
  const prefix=owner
  if(!prefix||!token)return Promise.resolve(false)
  const active=sending.get(prefix)
  if(active)return active
  const job=drain(prefix,keepalive).finally(()=>sending.delete(prefix))
  sending.set(prefix,job)
  return job
}
window.setInterval(()=>{if(memory.size&&owner)void flushTracking()},1200)
window.addEventListener('online',()=>void flushTracking())
window.addEventListener('pagehide',()=>void flushTracking(true))
export const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`
