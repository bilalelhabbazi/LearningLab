"""Personal learning, assessment, discussion and recommendation extensions."""
from collections import Counter, defaultdict
from functools import lru_cache
from sklearn.decomposition import TruncatedSVD
from sklearn.metrics.pairwise import cosine_similarity
from datetime import timedelta,date
from hashlib import sha256
import uuid, re, random
import numpy as np
from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, func
from .db import Record, Course, Resource, User, Event, LearningSession, now
from .knowledge import facts, questions, sentences, excerpt, LEVELS
from .signals import interaction_data
from .data_policy import policy, pseudonym
from .recommenders.text_features import lexical_index
from .recommenders.base import document

ROUTES = {
    'Data Scientist':['Python pour le machine learning','Analyse de données en Python','Bases des statistiques','Fondamentaux du machine learning','Modèles avec scikit-learn','Deep learning en Python'],
    'Développeur web':['HTML et structure des pages','CSS moderne','JavaScript moderne','TypeScript','React et composants','SQL et bases relationnelles','Développement PHP'],
    'Ingénieur IA':['Premiers programmes en Python','Algèbre linéaire','Calcul différentiel et intégral','Comprendre les réseaux de neurones','PyTorch et descente de gradient'],
    'Data Analyst':['SQL et bases relationnelles','Premiers programmes en Python','Analyse de données en Python','Bases des statistiques','Maximum de vraisemblance'],
    'Web بالعربية':['HTML en arabe','CSS en arabe','JavaScript moderne'],
}
GLOBAL='@'
def rows(db, owner=None, kind=None, target=None):
    q=select(Record)
    for col,v in [(Record.owner,owner),(Record.kind,kind),(Record.target,target)]:
        if v is not None:
            q=q.where(col==v)
    return list(db.scalars(q.order_by(Record.updated.desc())))


def key(owner,kind,target):
    return sha256(repr((owner,kind,target)).encode()).hexdigest()


def get(db,owner,kind,target='',default=None):
    r=db.get(Record,key(owner,kind,target))
    return r.data if r else (default if default is not None else {})


def put(db,owner,kind,target,data,many=False):
    rid=str(uuid.uuid4()) if many else key(owner,kind,target)
    row=db.get(Record,rid)
    if row is None:
        row=Record(id=rid,owner=owner,kind=kind,target=target)
        db.add(row)
    row.data=data
    row.updated=now()
    return row


def pack(row):
    return dict(**row.data,id=row.id,target=row.target,time=row.updated.isoformat())


def active(db,cls,rid):
    row=db.get(cls,rid)
    if not row or row.archived or (cls is Resource and (not (row.url or row.object_key) or (row.course_id and db.get(Course,row.course_id).archived))):
        raise HTTPException(404,'Contenu indisponible')
    return row


def material(db,r):
    c=db.get(Course,r.course_id) if r.course_id else None
    info=get(db,GLOBAL,'material',r.id)
    title=c.title if c else r.title
    lines=sentences(info.get('transcript',''))
    support=lines or facts(title) or [r.description or r.title]
    quiz=questions(title,r.id,info.get('transcript',''),info.get('quiz'))
    return support,quiz,('Transcription fournie' if lines else 'Notions du cours' if facts(title) else 'Description')


def learning(db,uid,visible):
    history=interaction_data(db)
    records=rows(db,uid)
    group=defaultdict(list)
    for rec in records:
        group[rec.kind].append(pack(rec))
    profile=get(db,uid,'profile')
    scores={}
    for x in group['attempt']:
        scores.setdefault(x['target'],x)
    courses={c.id:c for c in db.scalars(select(Course).where(Course.archived.is_(False)))}
    res=list(db.scalars(select(Resource).where(*visible()).order_by(Resource.id)))
    pct={}
    by_course=defaultdict(list)
    for r in res:
        sig=history.signals.get((uid,r.id))
        ratio=(sig.coverage if r.kind=='video' else int(bool(sig.document_opens))) if sig else 0
        pct[r.id]=min(100,int(100*ratio))
        if r.course_id:
            by_course[r.course_id].append(r.id)
    complete={i for i,v in pct.items() if v>=90}
    passed={i for i,x in scores.items() if x['score']>=70}
    courses_state={}
    for cid,ids in by_course.items():
        done=sum(i in complete for i in ids)
        validated=sum(i in passed for i in ids)
        courses_state[cid]=dict(done=done,total=len(ids),passed=validated,eligible=done==validated==len(ids),
            next=next((i for i in ids if i not in complete or i not in passed),ids[0]))
    names=ROUTES.get(profile.get('goal'),[])
    ordered=[c for name in names for c in courses.values() if c.title==name and c.id in courses_state]
    enrolled=[x['target'] for x in group['enroll'] if x['target'] in courses]
    path=[c.id for c in ordered]
    if profile.get('level') in LEVELS[1:]:
        # Keep dependencies in order and skip only the introductory prefix.
        start=next((n for n,c in enumerate(ordered) if c.level==profile['level']),0)
        path=path[start:]
    path=list(dict.fromkeys(path+enrolled))
    gaps=[x for x in scores.values() if x['score']<70 and x['target'] in pct]
    # Put remediation first and attach a related lesson by missed notion.
    for gap in gaps:
        cid=gap.get('course')
        if cid in courses_state:
            path=[cid]+[k for k in path if k!=cid]
            courses_state[cid]['next']=gap['target']
            words=[w.lower() for term in gap['misses'] for w in re.findall(r'\w{3,}',term)]
            matches=[r for r in res if r.course_id==cid and r.id!=gap['target'] and any(w in r.title.lower() for w in words)]
            gap['review']=matches[0].id if matches else by_course[cid][0]
    recent=list(dict.fromkeys(db.scalars(select(LearningSession.resource_id).where(LearningSession.user_id==uid).order_by(LearningSession.created_at.desc()))))
    today=now().date()
    minutes=Counter()
    for when,payload in db.execute(select(Event.received_at,Event.payload).where(Event.user_id==uid,Event.event_type=='heartbeat')):
        minutes[when.date()]+=max(0,payload['to_seconds']-payload['from_seconds'])/60
    days={d for d,m in minutes.items() if m>=1} | {date.fromisoformat(x['time'][:10]) for x in group['attempt']}
    start=today if today in days else today-timedelta(days=1)
    streak=0
    while start-timedelta(days=streak) in days:
        streak+=1
    week=sum(d>=today-timedelta(days=today.weekday()) for d in days)
    xp=10*len(complete)+20*len(passed.intersection(pct))
    rank=['Bronze','Silver','Gold','Platinum'][sum(xp>=v for v in [100,300,750])]
    badges=[t for t,ok in [('Premier quiz réussi',passed),('Première leçon',complete),('Série de 3 jours',streak>=3),('Défi hebdomadaire',week>=4),('Premier cours validé',any(x['eligible'] for x in courses_state.values()))] if ok]
    return dict(placement=get(db,uid,'placement'),profile=profile,goals=list(ROUTES),scores=scores,progress={k:v for k,v in pct.items() if v},courses=courses_state,
        path=path,enrolled=enrolled,history=[i for i in recent if i in pct],gaps=gaps,
        notes=group['note'],later=[x['target'] for x in group['later']],hidden=[x['target'] for x in group['hide']],
        plans=group['plan'],messages=group['notice'][:40],xp=xp,rank=rank,streak=streak,week=week,badges=badges,
        minutes=int(minutes[today]),today=str(today),read=get(db,uid,'read').get('at',''))


def similar_people(db,uid,limit=6):
    hist=interaction_data(db)
    if uid not in hist.user_index:
        return []
    m=np.maximum(hist.matrix,0)
    ix=hist.user_index[uid]
    norm=np.linalg.norm(m,axis=1)
    sims=(m @ m[ix])/np.maximum(norm*norm[ix],1e-10)
    sims[ix]=0
    ids=np.argsort(-sims)[:20]
    pred=sims[ids] @ m[ids]
    pred[hist.matrix[ix]!=0]=0
    return [hist.resource_ids[i] for i in np.argsort(-pred) if pred[i]>0][:limit]


def adapt(db,uid,result,limit,history,interests):
    profile=get(db,uid,'profile')
    hidden={x.target for x in rows(db,uid,'hide')}
    latest={}
    for row in rows(db,uid,'attempt'):
        latest.setdefault(row.target,row.data)
    weak={x.get('course') for x in latest.values() if x['score']<70}
    terms={w.lower() for x in latest.values() if x['score']<70 for t in x['misses'] for w in re.findall(r'\w{3,}',t)}
    neighbours=set(similar_people(db,uid,24))
    candidates=[]
    for r,score in result['ranked']:
        if r.id in hidden:
            continue
        reasons=[]
        s=float(score)
        if r.course_id in weak and r.course_id:
            s+=.23
            reasons.append('Révision après un quiz à reprendre')
        if terms and any(w in r.title.lower() for w in terms):
            s+=.31
            reasons.append('Notion à consolider')
        if r.id in latest and latest[r.id]['score']<70:
            s+=.45
            reasons.append('Notions à revoir')
        if r.level==profile.get('level') or weak and r.level=='Débutant':
            s+=.10
            reasons.append('Niveau adapté')
        if r.topic in ROUTES.get(profile.get('goal'),[]):
            s+=.17
            reasons.append('Objectif '+profile['goal'])
        if r.id in neighbours:
            s+=.12
            reasons.append('Apprécié par des profils proches')
        if any(word.lower() in document(r).lower() for word in interests):
            reasons.append('Lié à vos centres d’intérêt')
        sig=history.signals.get((uid,r.id))
        if sig and sig.coverage>=.9 and r.course_id not in weak:
            s-=.65
        candidates.append((s,r,reasons))
    chosen=[]
    counts=Counter()
    for _ in range(min(limit,len(candidates))):
        best=max(range(len(candidates)),key=lambda i:candidates[i][0]-.22*counts[candidates[i][1].course_id])
        score,r,reasons=candidates.pop(best)
        counts[r.course_id]+=1
        chosen.append((r,score,' · '.join(reasons) or result['reason']))
    return chosen


class Action(BaseModel):
    kind:str
    target:str=Field(default='',max_length=140)
    text:str=Field(default='',max_length=2000)
    parent:str=Field(default='',max_length=100)
    position:float=Field(default=0,ge=0,le=86400)
    day:date|None=None
    hour:str=Field(default='18:00',pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    minutes:int=Field(default=20,ge=1,le=480)
    name:str=Field(default='',max_length=50)
    level:str=Field(default='Débutant',max_length=30)
    goal:str=Field(default='',max_length=100)
    interests:list[str]=Field(default_factory=list,max_length=12)
    board:bool=False
    answers:list[int]=Field(default_factory=list,max_length=30)


@lru_cache(maxsize=1)
def latent_space(documents):
    # Latent semantic indexing on catalog metadata. No external inference service.
    _, matrix = lexical_index(documents)
    model = TruncatedSVD(n_components=min(48, min(matrix.shape)-1),random_state=42,n_iter=5)
    return model, model.fit_transform(matrix)


def initial_categories(db):
    if get(db,GLOBAL,'directory'):
        return
    for name in db.scalars(select(Course.category).distinct()):
        if name:
            put(db,GLOBAL,'category',name,dict(parent=''))
    put(db,GLOBAL,'directory','',{'initialized':True})
    db.commit()


def install(app,db_session,current_user,visible,public):
    @app.get('/academy')
    def overview(user=Depends(current_user),db=Depends(db_session)):
        data=learning(db,user.id,visible)
        winners=[]
        history=interaction_data(db)
        for row in rows(db,kind='profile'):
            if not row.data.get('board'):
                continue
            uid=row.owner
            done=sum(1 for (u,r),sig in history.signals.items() if u==uid and (sig.coverage>=.9 or sig.document_opens))
            scores={}
            for a in rows(db,uid,'attempt'):
                scores.setdefault(a.target,a.data['score'])
            winners.append(dict(name=row.data.get('name') or 'Anonyme',xp=10*done+20*sum(s>=70 for s in scores.values())))
        return {**data,'leaders':sorted(winners,key=lambda w:-w['xp'])[:20],
            'peers':[i for i in similar_people(db,user.id,12) if i not in data['hidden']][:5],
            'categories':[pack(r) for r in rows(db,GLOBAL,'category')]}

    @app.get('/academy/library')
    def library(user=Depends(current_user),db=Depends(db_session)):
        return [dict(id=r.id,title=r.title,course_id=r.course_id,kind=r.kind,level=r.level,youtube_id=r.youtube_id)
                for r in db.scalars(select(Resource).where(*visible()).order_by(Resource.id))]

    @app.get('/academy/content/{rid}')
    def details(rid:str,user=Depends(current_user),db=Depends(db_session)):
        return public(active(db,Resource,rid))

    @app.get('/academy/search')
    def search(q:str=Query(min_length=1,max_length=150),source:str='',user=Depends(current_user),db=Depends(db_session)):
        resources=list(db.scalars(select(Resource).where(*visible())))
        if not resources:
            return []
        terms={'ia':'intelligence artificielle machine learning deep learning','ai':'machine learning neural networks',
          'web':'html css javascript react','tableaux':'pandas dataframe','données':'data sql analyse','data':'analyse données',
          'bd':'sql bases de données','stats':'statistiques probabilités','بايثون':'python','ذكاء':'machine learning','مواقع':'html css',
          'prediction':'régression classification','prédiction':'régression classification','apprentissage':'machine learning'}
        extra=' '.join(terms.get(w,'') for w in q.lower().split())
        query=document(active(db,Resource,source)) if source else q+' '+extra
        vec,m=lexical_index(tuple(document(r) for r in resources))
        if vec is None:
            return []
        vector=vec.transform([query])
        scores=(m @ vector.T).toarray().ravel()
        if min(m.shape)>5 and vector.nnz:
            model,basis=latent_space(tuple(document(r) for r in resources))
            semantic=cosine_similarity(basis,model.transform(vector)).ravel()
            scores=.7*scores+.3*np.where(semantic>.25,semantic,0)
        hidden={x.target for x in rows(db,user.id,'hide')}
        return [resources[i].id for i in np.argsort(-scores) if scores[i]>0 and resources[i].id not in hidden|{source}][:6 if source else 40]

    @app.get('/academy/lesson/{rid}')
    def lesson(rid:str,q:str=Query(default='',max_length=400),user=Depends(current_user),db=Depends(db_session)):
        if rid=='position':
            source='Positionnement'
            quiz=questions('','position')
            lines=[]
        else:
            r=active(db,Resource,rid)
            lines,quiz,source=material(db,r)
        return dict(summary=excerpt(lines),answer=excerpt(lines,q,2) if q else [],source=source,
                    quiz=[dict(prompt=x['prompt'],choices=x['choices']) for x in quiz])

    @app.get('/academy/discuss/{target}')
    def discussion(target:str,user=Depends(current_user),db=Depends(db_session)):
        return [dict(**pack(r),mine=user.id==r.owner) for r in rows(db,kind='post',target=target) if not r.data.get('hidden')][:200]

    @app.post('/academy')
    def action(a:Action,user=Depends(current_user),db=Depends(db_session)):
        uid=user.id
        t,k=a.target,a.kind
        output={}
        if k=='profile':
            if a.level not in LEVELS or a.goal not in ROUTES or any(len(i)>80 for i in a.interests):
                raise HTTPException(422,'Profil invalide')
            user.interests=a.interests
            put(db,uid,k,'',dict(name=a.name.strip(),goal=a.goal,level=a.level,minutes=a.minutes,board=a.board))
        elif k in ['later','hide','enroll']:
            active(db,Course if k=='enroll' else Resource,t)
            old=db.get(Record,key(uid,k,t))
            if old:
                db.delete(old)
            else:
                put(db,uid,k,t,{})
        elif k=='read':
            put(db,uid,k,'',{'at':now().isoformat()})
        elif k=='remove':
            row=db.get(Record,t)
            if not row or row.owner!=uid or row.kind not in ['plan','note','post']:
                raise HTTPException(403,'Action impossible')
            db.delete(row)
        elif k=='quiz':
            if t=='position':
                qs=questions('',t)
                cid=''
            else:
                resource=active(db,Resource,t)
                cid=resource.course_id
                qs=material(db,resource)[1]
            if len(a.answers)!=len(qs):
                raise HTTPException(422,'Répondez à toutes les questions')
            misses=[x['tip'] for x,v in zip(qs,a.answers) if x['answer']!=v]
            score=round(100*(1-len(misses)/len(qs)))
            data=dict(score=score,misses=misses,course=cid)
            if t=='position':
                data['level']=LEVELS[int(score>=50)+int(score>=83)]
                put(db,uid,'placement','',data)
                profile=get(db,uid,'profile')
                put(db,uid,'profile','',{**profile,'level':data['level']})
            else:
                put(db,uid,'attempt',t,data,True)
            output={**data,'corrections':[x['choices'][x['answer']] for x in qs]}
        elif k in ['note','plan','report','post']:
            if not a.text.strip():
                raise HTTPException(422,'Texte requis')
            data={'text':a.text.strip()}
            if k=='plan':
                if not a.day:
                    raise HTTPException(422,'Choisissez une date')
                data.update(day=str(a.day),hour=a.hour)
                if t:
                    active(db,Course,t)
            elif k=='note':
                r=active(db,Resource,t)
                data['position']=min(a.position,r.duration)
            elif k=='post':
                if not db.get(Course,t):
                    active(db,Resource,t)
                data['author']=get(db,uid,'profile').get('name') or pseudonym(policy(db).pseudonym_key,'participant',uid)[-7:]
                data['parent']=a.parent
                if a.parent:
                    parent=db.get(Record,a.parent)
                    if not parent or parent.kind!='post' or parent.target!=t or parent.data.get('hidden'):
                        raise HTTPException(422,'Discussion indisponible')
                    if parent.owner!=uid:
                        put(db,parent.owner,'notice',t,{'text':'Nouvelle réponse · '+data['text'][:90]},True)
            else:
                ref=db.get(Record,t)
                if not db.get(Resource,t) and not db.get(Course,t) and not (ref and ref.kind=='post'):
                    raise HTTPException(404,'Contenu inconnu')
            put(db,uid,k,t,data,True)
        else:
            raise HTTPException(422,'Action inconnue')
        db.commit()
        return output

    @app.get('/academy/certificate/{cid}')
    def certificate(cid:str,user=Depends(current_user),db=Depends(db_session)):
        from .studio import certificate_pdf
        course=active(db,Course,cid)
        data=learning(db,user.id,visible)
        if not data['courses'].get(cid,{}).get('eligible'):
            raise HTTPException(403,'Terminez chaque leçon et validez ses quiz.')
        rec=get(db,user.id,'certificate',cid)
        if not rec:
            rec=dict(code=uuid.uuid4().hex[:16].upper(),day=str(now().date()),name=data['profile'].get('name') or user.email)
            put(db,user.id,'certificate',cid,rec)
            db.commit()
        return certificate_pdf(course.title,rec)

