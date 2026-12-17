"""Administration of educational material, users, insights and playlist refresh."""
import asyncio, io, csv, os, re, logging
from collections import defaultdict, Counter
from datetime import timedelta
import numpy as np
from fastapi import Depends, HTTPException, Response, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, func
from sqlalchemy.exc import IntegrityError
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.linear_model import LogisticRegression
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4,landscape
from openpyxl import Workbook
from .academy import rows, get, put, pack, GLOBAL, active, material
from .db import User,Resource,Course,Record,AuthSession,LearningSession,now,Feedback
from .signals import interaction_data
from .data_policy import policy,pseudonym
from .recommenders.service import recommend
from .recommenders.base import document
from .recommenders.text_features import lexical_index
from . import youtube


def download(data,mime,name):
    return Response(data,media_type=mime,headers={'Content-Disposition':f'attachment; filename="{name}"','Cache-Control':'no-store'})


def certificate_pdf(title,rec):
    buf=io.BytesIO()
    c=Canvas(buf,pagesize=landscape(A4))
    w,h=landscape(A4)
    c.setFillColorRGB(.97,.98,.94)
    c.rect(0,0,w,h,fill=1,stroke=0)
    c.setStrokeColorRGB(.16,.42,.34)
    c.rect(26,26,w-52,h-52)
    c.setFillColorRGB(.07,.26,.22)
    for y,text,size,font in [(502,'L E A R N I N G    L A B',15,'Helvetica-Bold'),(430,'Attestation de réussite',40,'Times-Bold'),
        (360,'Décernée à',15,'Helvetica'),(310,rec['name'],30,'Helvetica-Bold'),(259,'pour avoir validé toutes les leçons et les quiz du cours',14,'Helvetica'),
        (208,title,26,'Times-Bold'),(130,'Émise le '+rec['day']+'     /     '+rec['code'],13,'Helvetica'),(68,'Attestation pédagogique interne · Formation en ligne',11,'Helvetica')]:
        size=min(size,size*730/max(1,c.stringWidth(text,font,size)))
        c.setFont(font,size)
        c.drawCentredString(w/2,y,text)
    c.save()
    return download(buf.getvalue(),'application/pdf','attestation.pdf')


def export_table(table,fmt):
    header=['Participant','Ressource','Couverture %','Secondes','Clics','Note','Favori','Simulation']
    buf=io.BytesIO()
    if fmt=='xlsx':
        book=Workbook(write_only=True)
        sheet=book.create_sheet('Interactions')
        sheet.append(header)
        for r in table:
            sheet.append(r)
        book.save(buf)
        return download(buf.getvalue(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','interactions.xlsx')
    if fmt=='csv':
        out=io.StringIO()
        writer=csv.writer(out,delimiter=';')
        writer.writerow(header)
        writer.writerows(table)
        return download(out.getvalue().encode('utf-8-sig'),'text/csv','interactions.csv')
    if fmt!='pdf':
        raise HTTPException(400,'Format non reconnu')
    pdf=Canvas(buf,pagesize=landscape(A4))
    for start in range(0,max(1,len(table)),26):
        pdf.setFillColorRGB(.07,.26,.22)
        pdf.setFont('Helvetica-Bold',17)
        pdf.drawString(30,553,'Learning Lab   /   Interactions pseudonymisées')
        pdf.setFont('Helvetica',9)
        pdf.drawRightString(806,553,'Page '+str(start//26+1))
        for i,row in enumerate([header]+table[start:start+26]):
            pdf.setFont('Helvetica-Bold' if i==0 else 'Helvetica',8)
            for x,v in zip([30,171,456,536,608,654,699,750],row):
                pdf.drawString(x,515-18*i,str(v if v is not None else '-'))
        pdf.showPage()
    pdf.save()
    return download(buf.getvalue(),'application/pdf','interactions.pdf')


def risk_model(db):
    # Predict absence of a session over 14 days, not academic failure.
    dates=defaultdict(list)
    today=now().date()
    for u,d in db.execute(select(LearningSession.user_id,LearningSession.created_at)):
        if d:
            dates[u].append(d.date())
    def features(ds,cut):
        gaps=[(cut-d).days for d in ds if d<=cut]
        return [min(60,min(gaps,default=60)),sum(n<7 for n in gaps),sum(n<21 for n in gaps),len({n for n in gaps if n<21})]
    x,y=[],[]
    cut=today-timedelta(days=15)
    for ds in dates.values():
        if min(ds)<=cut:
            x.append(features(ds,cut))
            y.append(int(not any(cut<d<=cut+timedelta(days=14) for d in ds)))
    model=LogisticRegression(max_iter=300).fit(x,y) if min(Counter(y).values(),default=0)>=5 and len(set(y))==2 and len(x)>=30 else None
    def predict(u):
        if not dates[u]:
            return None
        values=features(dates[u],today)
        return round(float(model.predict_proba([values])[0,1])*100) if model else (85 if values[0]>=14 else 45 if values[0]>=7 else 15)
    return predict, 'Régression logistique' if model else 'Indice indicatif par récence'


def refresh(db,cid):
    course=active(db,Course,cid)
    if not cid.startswith('yt-'):
        raise HTTPException(422,'Choisissez une playlist YouTube.')
    desc=course.description.split(' · ')
    item=youtube.playlist_data(youtube.ImportRequest(playlist=cid[3:],category=course.category or 'Formation',level=course.level,lang=desc[1][:10] if len(desc)>1 else 'FR'))
    known=set(db.scalars(select(Resource.youtube_id).where(Resource.youtube_id.is_not(None))))
    n=youtube.insert_course(db,item,known)
    if n:
        for r in rows(db,kind='enroll',target=cid):
            put(db,r.owner,'notice',cid,{'text':f'{course.title} · {n} nouvelles vidéos'},True)
    put(db,GLOBAL,'syncLog',cid,{'added':n})
    db.commit()
    return n


def scheduled(sessions):
    if not os.getenv('YOUTUBE_API_KEY','').strip():
        return
    with sessions() as db:
        for row in rows(db,GLOBAL,'sync'):
            if not row.data.get('on'):
                continue
            last=rows(db,GLOBAL,'syncLog',row.target)
            if last and (now().date()-last[0].updated.date()).days<1:
                continue
            try:
                refresh(db,row.target)
            except Exception:
                db.rollback()
                logging.warning('Synchronisation YouTube indisponible pour %s',row.target)


async def sync_loop(sessions):
    while True:
        await asyncio.sleep(25)
        await asyncio.to_thread(scheduled,sessions)
        await asyncio.sleep(3600)


class Question(BaseModel):
    prompt:str=Field(min_length=1,max_length=1000)
    choices:list[str]=Field(min_length=2,max_length=6)
    answer:int=Field(ge=0,le=5)
    tip:str=Field(default='',max_length=300)


class Change(BaseModel):
    action:str
    target:str=Field(default='',max_length=140)
    name:str=Field(default='',max_length=100)
    parent:str=Field(default='',max_length=100)
    email:str=Field(default='',max_length=254)
    password:str=Field(default='',max_length=256)
    on:bool=False
    transcript:str=Field(default='',max_length=60000)
    quiz:list[Question]=Field(default_factory=list,max_length=20)
    alpha:float=Field(default=.5,ge=0,le=1)
    beta:float=Field(default=.5,ge=0,le=1)
    warmup:int=Field(default=5,ge=1,le=50)


def install(app,db_session,current_user,visible):
    def admin(user=Depends(current_user)):
        if user.role!='admin':
            raise HTTPException(403,'Accès administrateur requis')
        return user

    @app.get('/studio')
    def state(user=Depends(admin),db=Depends(db_session)):
        predict,model=risk_model(db)
        attempts=rows(db,kind='attempt')
        quizzes=defaultdict(list)
        for a in attempts:
            quizzes[a.owner].append(a.data['score'])
        people=[dict(id=u.id,email=u.email,role=u.role,blocked=bool(get(db,u.id,'blocked')),risk=predict(u.id),
            attempts=len(quizzes[u.id]),average=round(np.mean(quizzes[u.id])) if quizzes[u.id] else None)
            for u in db.scalars(select(User).where(User.simulated.is_(False)).order_by(User.email))]
        reports=[]
        for rec in rows(db,kind='report'):
            ref=db.get(Record,rec.target)
            resource=db.get(Resource,rec.target) or db.get(Course,rec.target)
            reports.append(dict(**pack(rec),content=ref.data['text'] if ref and ref.kind=='post' else resource.title if resource else 'Contenu retiré',post=bool(ref and ref.kind=='post')))
        rated=db.execute(select(Course.title,func.avg(Feedback.rating),func.count(Feedback.rating))
                .join(Resource,Resource.course_id==Course.id).join(Feedback,Feedback.resource_id==Resource.id)
                .where(Feedback.rating.is_not(None),Course.archived.is_(False),Resource.archived.is_(False))
                .group_by(Course.id,Course.title).order_by(func.avg(Feedback.rating).desc(),func.count(Feedback.rating).desc()).limit(15))
        ranking=[dict(title=t,mean=round(float(m),2),count=n) for t,m,n in rated]
        return dict(rated=ranking,users=people,model=model,simulated=bool(db.scalar(select(User.id).where(User.simulated.is_(True)).limit(1))),
            parameters=get(db,GLOBAL,'parameters',default=dict(alpha=.5,beta=.5,warmup=5)),
            categories=[pack(x) for x in rows(db,GLOBAL,'category')],reports=reports,posts=[pack(x) for x in rows(db,kind='post')][:100],
            sync=[x.target for x in rows(db,GLOBAL,'sync') if x.data.get('on')],logs=[pack(x) for x in rows(db,GLOBAL,'syncLog')],
            attempts=[dict(course=a.data['course'],score=a.data['score'],time=a.updated.isoformat(),misses=a.data['misses']) for a in attempts])

    @app.get('/studio/material/{rid}')
    def teaching(rid:str,user=Depends(admin),db=Depends(db_session)):
        r=active(db,Resource,rid)
        return dict(saved=get(db,GLOBAL,'material',rid),generated=material(db,r)[1])

    @app.post('/studio')
    def save(a:Change,user=Depends(admin),db=Depends(db_session)):
        k,t=a.action,a.target
        if k=='material':
            active(db,Resource,t)
            quiz=[]
            for q in a.quiz:
                if q.answer>=len(q.choices) or any(not x.strip() or len(x)>400 for x in q.choices) or len(set(q.choices))!=len(q.choices):
                    raise HTTPException(422,'Vérifiez les réponses et leur unicité')
                quiz.append({**q.model_dump(),'tip':q.tip or q.choices[q.answer]})
            put(db,GLOBAL,k,t,dict(transcript=a.transcript.strip(),quiz=quiz))
        elif k=='account':
            u=db.get(User,t)
            if not u or u.simulated or u.role!='learner':
                raise HTTPException(403,'Compte protégé')
            if db.scalar(select(User.id).where(User.id!=t,User.email==a.email.strip().lower())):
                raise HTTPException(409,'Adresse déjà utilisée')
            if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',a.email) or a.password and len(a.password)<12:
                raise HTTPException(422,'Adresse ou mot de passe invalide (12 caractères minimum)')
            if u.email==os.getenv('DEMO_EMAIL','').lower() and u.email!=a.email.lower():
                raise HTTPException(409,'Adresse du compte de démonstration réservée')
            u.email=a.email.strip().lower()
            if a.password:
                from .main import passwords
                u.password_hash=passwords.hash(a.password)
            with db.no_autoflush:
                put(db,t,'blocked','',{'blocked':True} if a.on else {})
            if a.on or a.password:
                with db.no_autoflush:
                    db.execute(delete(AuthSession).where(AuthSession.user_id==t))
        elif k=='parameters':
            if a.alpha+a.beta==0:
                raise HTTPException(422,'Au moins un poids doit être positif')
            put(db,GLOBAL,k,'',dict(alpha=a.alpha,beta=a.beta,warmup=a.warmup))
        elif k=='category':
            if not a.name.strip() or a.name==a.parent:
                raise HTTPException(422,'Nom de catégorie invalide')
            if a.parent and (not get(db,GLOBAL,k,a.parent) or get(db,GLOBAL,k,a.parent).get('parent') or any(c.data.get('parent')==a.name for c in rows(db,GLOBAL,k))):
                raise HTTPException(422,'Catégorie parente inconnue')
            put(db,GLOBAL,k,a.name,{'parent':a.parent})
        elif k=='uncategory':
            row=db.get(Record,t)
            if not row or row.kind!='category' or any(c.data['parent']==row.target for c in rows(db,GLOBAL,'category')):
                raise HTTPException(409,'Retirez les sous-catégories en premier')
            db.delete(row)
        elif k=='assign':
            c=active(db,Course,t)
            if not get(db,GLOBAL,'category',a.name):
                raise HTTPException(422,'Choisissez une catégorie')
            c.category=a.name
        elif k in ('moderate','resolve'):
            row=db.get(Record,t)
            if not row or row.kind!=('post' if k=='moderate' else 'report'):
                raise HTTPException(404,'Élément absent')
            if k=='moderate':
                row.data={**row.data,'hidden':a.on}
            else:
                db.delete(row)
        elif k=='sync':
            if not os.getenv('YOUTUBE_API_KEY','').strip():
                raise HTTPException(503,'Configurez YOUTUBE_API_KEY dans .env')
            if not t.startswith('yt-'):
                raise HTTPException(422,'Playlist attendue')
            put(db,GLOBAL,k,t,{'on':a.on})
            if a.on:
                return {'added':refresh(db,t)}
        elif k=='check':
            items=list(db.scalars(select(Resource).where(*visible(),Resource.youtube_id.is_not(None))))
            bad=[]
            for index in range(0,len(items),50):
                batch=items[index:index+50]
                videos=youtube.fetch('videos',part='status',id=','.join(x.youtube_id for x in batch))
                ids={v['id'] for v in videos['items'] if v['status'].get('embeddable') and v['status'].get('privacyStatus')=='public'}
                bad.extend(dict(id=x.id,title=x.title) for x in batch if x.youtube_id not in ids)
            return dict(checked=len(items),unavailable=bad)
        else:
            raise HTTPException(422,'Action inconnue')
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409,'Adresse déjà utilisée')
        return {'ok':True}

    @app.get('/studio/insights')
    def insights(course:str='',page:int=Query(0,ge=0),offset:int=Query(0,ge=0),user=Depends(admin),db=Depends(db_session)):
        hist=interaction_data(db)
        selected=[r for r in db.scalars(select(Resource).where(*visible()).order_by(Resource.id)) if not course or r.course_id==course]
        ids=[r.id for r in selected]
        m=hist.aligned(ids)
        order=np.argsort(-np.abs(m).sum(axis=1))
        ui=order[page*12:page*12+12]
        ri=np.argsort(-np.abs(m).sum(axis=0))[offset*12:offset*12+12]
        sub=m[ui,:][:,ri]
        sim=lambda x:cosine_similarity(np.maximum(0,x)).round(3).tolist() if x.shape[0] and x.shape[1] else []
        secret=policy(db).pseudonym_key
        selected_ids=set(ids)
        signals=[s for (u,r),s in hist.signals.items() if r in selected_ids and s.opens]
        return dict(users=[pseudonym(secret,'participant',hist.users[i]) for i in ui],resources=[selected[i].title for i in ri],
                    matrix=sub.round(3).tolist(),people=sim(m[ui,:]),videos=sim(m[:,ri].T),totalUsers=len(hist.users),totalResources=len(ids),
                    opened=len(signals),abandoned=sum(s.kind=='video' and s.coverage<.1 for s in signals),videoCount=sum(s.kind=='video' for s in signals))

    @app.get('/studio/compare/{uid}')
    def compare(uid:str,user=Depends(admin),db=Depends(db_session)):
        u=db.get(User,uid)
        if not u:
            raise HTTPException(404,'Compte inconnu')
        rs=list(db.scalars(select(Resource).where(*visible())))
        hist=interaction_data(db)
        counts=Counter(r for (_,r),s in hist.signals.items() if s.opens)
        params=get(db,GLOBAL,'parameters')
        def rank(h):
            return [r.title for r,_ in recommend('hybrid',rs,u.interests,counts,6,params,history=h,user_id=uid)['ranked']]
        return {'cold':rank(None),'warm':rank(hist)}

    @app.get('/studio/export/{fmt}')
    def export(fmt:str,user=Depends(admin),db=Depends(db_session)):
        h=interaction_data(db)
        secret=policy(db).pseudonym_key
        simusers=set(db.scalars(select(User.id).where(User.simulated.is_(True))))
        return export_table([[pseudonym(secret,'participant',u),r,round(s.coverage*100,1),round(s.played_seconds,1),
            s.clicks,s.rating,int(s.favorite),int(u in simusers)] for (u,r),s in sorted(h.signals.items())],fmt)

