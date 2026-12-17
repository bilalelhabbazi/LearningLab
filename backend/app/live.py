"""Committed interaction feed. One API process signals long polls; periodic
reconciliation also picks up database changes made outside that process."""
import asyncio
import os
from datetime import timezone
from uuid import uuid4
from fastapi import Depends, HTTPException, Response
from sqlalchemy import event, select
from sqlalchemy.orm import with_loader_criteria
from .db import User, LearningSession, Event, IngestionRecord, UiEvent, Feedback, Record, Resource, now
from .data_policy import policy, pseudonym

revision = uuid4().hex


def real_only():
    return os.getenv('REAL_ONLY','0')=='1'


def changed(session):
    global revision
    if not session.in_nested_transaction() and session.info.pop('live_changed',False):
        revision = uuid4().hex


def configure(db):
    def dirty(session, *_):
        if any(isinstance(row,(LearningSession,Event,UiEvent,Feedback,Record))
               for group in (session.new,session.dirty,session.deleted) for row in group):
            session.info['live_changed']=True
    event.listen(db,'before_flush',dirty)
    event.listen(db,'after_commit',changed)
    if real_only():
        # Isolate the historical simulated cohort, without deleting their records.
        real = select(User.id).where(User.simulated.is_(False))
        options=[with_loader_criteria(User,User.simulated.is_(False))]
        for model in (Event,UiEvent,LearningSession,Feedback,IngestionRecord):
            options.append(with_loader_criteria(model,model.user_id.in_(real)))
        def scope(state):
            if state.is_select:
                state.statement=state.statement.options(*options)
        event.listen(db,'do_orm_execute',scope)


def install(app,db_session,current_user):
    @app.get('/admin/live')
    async def recent(response:Response,after:str='',user=Depends(current_user),db=Depends(db_session)):
        if user.role!='admin':
            raise HTTPException(403,'Accès administrateur requis')
        response.headers['Cache-Control']='no-store'
        if after==revision:
            db.rollback()  # release pool connection while waiting
            for _ in range(60):
                await asyncio.sleep(.2)
                if revision!=after:
                    break
        version=revision
        key=policy(db).pseudonym_key
        entries=[]
        def add(uid,rid,stamp,kind,value=None):
            if stamp:
                entries.append(dict(participant=pseudonym(key,'participant',uid),resource=rid,
                    time=stamp.replace(tzinfo=timezone.utc).isoformat(),kind=kind,value=value))
        for e in db.scalars(select(Event).order_by(Event.received_at.desc()).limit(25)):
            add(e.user_id,e.resource_id,e.received_at,e.event_type,round(e.position_seconds,1))
        for e in db.scalars(select(UiEvent).order_by(UiEvent.created_at.desc()).limit(25)):
            add(e.user_id,e.resource_id,e.created_at,e.event_type,e.context)
        for e in db.scalars(select(LearningSession).where(LearningSession.created_at.is_not(None)).order_by(LearningSession.created_at.desc()).limit(25)):
            add(e.user_id,e.resource_id,e.created_at,'open')
        for e in db.scalars(select(Record).where(Record.kind.in_(['attempt','feedback_log'])).order_by(Record.updated.desc()).limit(25)):
            add(e.owner,e.target,e.updated,e.kind,e.data.get('score') if e.kind=='attempt' else e.data.get('label'))
        entries.sort(key=lambda x:x['time'],reverse=True)
        entries=entries[:25]
        titles=dict(db.execute(select(Resource.id,Resource.title).where(Resource.id.in_([e['resource'] for e in entries]))).all())
        for e in entries:
            e['title']=titles.get(e['resource'],'Ressource')
        return dict(version=version,real=real_only(),entries=entries,server_time=now().isoformat())

