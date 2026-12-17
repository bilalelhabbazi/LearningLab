import math
import os
from collections import defaultdict
from datetime import timedelta

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from .analytics_metrics import heatmap, learner_metrics, quality, video_summary
from .data_policy import policy, pseudonym, purge
from .db import AuthSession, Course, Event, Feedback, IngestionRecord, LearningSession, Resource, UiEvent, User, now


class PolicyInput(BaseModel):
    retention_days: int = Field(ge=1, le=3650)
    enabled: bool


def install_analytics(app, db_session, current_user):
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Accès administrateur requis')
        return user

    def event_window(db, days, maximum=100000):
        end = now()
        start = end - timedelta(days=days)
        events = list(db.scalars(select(Event).where(Event.received_at >= start, Event.received_at <= end).order_by(Event.received_at, Event.event_id).limit(maximum + 1)))
        if len(events) > maximum:
            raise HTTPException(413, f'Plus de {maximum} événements : choisissez une période plus courte')
        return start, end, events

    @app.get('/admin/analytics')
    def overview(days: int = Query(30, ge=1, le=3650), user=Depends(admin), db=Depends(db_session)):
        start, end, events = event_window(db, days)
        sessions = list(db.scalars(select(LearningSession).where(LearningSession.created_at >= start, LearningSession.created_at <= end)))
        receipts = list(db.scalars(select(IngestionRecord).where(IngestionRecord.received_at >= start, IngestionRecord.received_at <= end)))
        by_resource, sessions_by_resource = defaultdict(list), defaultdict(list)
        for e in events:
            by_resource[e.resource_id].append(e)
        for session in sessions:
            sessions_by_resource[session.resource_id].append(session)
        resources = list(db.scalars(select(Resource).where(Resource.kind == 'video').order_by(Resource.title)))
        return {'from': start.isoformat(), 'to': end.isoformat(), 'videos': [video_summary(r, by_resource[r.id], sessions_by_resource[r.id]) for r in resources], 'quality': quality(events, receipts), 'definitions': {'completion_threshold': .9, 'time_basis': 'received_at', 'receipt_scope': 'Lots valides reçus depuis la version 0.3 ; erreurs HTTP 401/413/422 exclues'}}

    @app.get('/admin/analytics/videos/{id_}')
    def video(id_: str, days: int = Query(30, ge=1, le=3650), user=Depends(admin), db=Depends(db_session)):
        resource = db.get(Resource, id_)
        if not resource or resource.kind != 'video':
            raise HTTPException(404, 'Vidéo introuvable')
        # Restrict before loading, so a busy unrelated resource cannot block this view.
        start, end = now() - timedelta(days=days), now()
        events = list(db.scalars(select(Event).where(Event.resource_id == id_, Event.received_at >= start, Event.received_at <= end).order_by(Event.received_at, Event.event_id).limit(100001)))
        if len(events) > 100000:
            raise HTTPException(413, 'Choisissez une période plus courte')
        return {'resource_id': id_, 'title': resource.title, **heatmap(events, resource.duration)}

    @app.get('/admin/analytics/learners')
    def learners(days: int = Query(30, ge=1, le=3650), user=Depends(admin), db=Depends(db_session)):
        start, end, events = event_window(db, days)
        grouped = defaultdict(list)
        for event in events:
            grouped[event.user_id].append(event)
        key = policy(db).pseudonym_key
        simulated = set(db.scalars(select(User.id).where(User.simulated.is_(True))))
        db.commit()
        return [{'participant': pseudonym(key, 'participant', id_), 'simulated': id_ in simulated, 'events': len(rows), 'sessions': len({e.session_id for e in rows}), 'resources': len({e.resource_id for e in rows}), 'last_activity': max(e.received_at for e in rows).isoformat()} for id_, rows in sorted(grouped.items())]

    @app.get('/admin/analytics/learners/{participant}')
    def learner_detail(participant: str, days: int = Query(30, ge=1, le=3650), user=Depends(admin), db=Depends(db_session)):
        start, end, events = event_window(db, days)
        key = policy(db).pseudonym_key
        db.commit()
        selected = [e for e in events if pseudonym(key, 'participant', e.user_id) == participant]
        if not selected:
            raise HTTPException(404, 'Participant sans activité sur cette période')
        grouped = defaultdict(list)
        for event in selected:
            grouped[event.resource_id].append(event)
        resources = {r.id: r for r in db.scalars(select(Resource).where(Resource.id.in_(grouped)))}
        user_id = selected[0].user_id
        clicks = defaultdict(int)
        for resource_id in db.scalars(select(UiEvent.resource_id).where(UiEvent.user_id == user_id, UiEvent.event_type == 'click', UiEvent.created_at >= start)):
            clicks[resource_id] += 1
        feedback = {f.resource_id: f for f in db.scalars(select(Feedback).where(Feedback.user_id == user_id))}
        def extra(id_, rows):
            f = feedback.get(id_)
            return {'clicks': clicks[id_], 'pauses': sum(e.event_type == 'pause' for e in rows), 'plays': sum(e.event_type == 'play' for e in rows), 'favorite': bool(f and f.favorite), 'rating': f.rating if f else None, 'course_id': resources[id_].course_id}
        rows_out = [{'resource_id': id_, 'title': resources[id_].title, 'kind': resources[id_].kind, 'duration': resources[id_].duration, **learner_metrics(rows, resources[id_].duration), **extra(id_, rows), 'sessions': len({e.session_id for e in rows}), 'last_activity': max(e.received_at for e in rows).isoformat()} for id_, rows in grouped.items()]
        rows_out.sort(key=lambda r: r['last_activity'], reverse=True)
        videos = [r for r in rows_out if r['kind'] == 'video']
        summary = {'resources': len(rows_out), 'videos': len(videos), 'average_coverage': sum(r['coverage'] for r in videos) / len(videos) if videos else 0, 'played_seconds': sum(r['played_seconds'] for r in videos), 'replayed_seconds': sum(r['replayed_seconds'] for r in videos), 'clicks': sum(clicks.values()), 'favorites': sum(r['favorite'] for r in rows_out), 'completed': sum(r['completed'] for r in videos), 'simulated': bool(db.get(User, user_id).simulated)}
        return {'participant': participant, 'summary': summary, 'resources': rows_out, 'history': [{'type': e.event_type, 'resource_id': e.resource_id, 'position_seconds': e.position_seconds, 'received_at': e.received_at.isoformat()} for e in selected[-200:]], 'history_truncated': len(selected) > 200}

    @app.get('/admin/exports')
    def export(days: int = Query(30, ge=1, le=3650), user=Depends(admin), db=Depends(db_session)):
        """Export pseudonymisé : événements, résumé par (participant, ressource), favoris, notes, clics.

        Aucun e-mail, mot de passe, URL de fichier ni identifiant de session en clair.
        """
        from .signals import collect
        start, end, events = event_window(db, days, maximum=120000)
        key = policy(db).pseudonym_key
        resources = {r.id: r for r in db.scalars(select(Resource))}
        course_of = {id_: r.course_id for id_, r in resources.items()}
        simulated = set(db.scalars(select(User.id).where(User.simulated.is_(True))))
        def p(id_):
            return pseudonym(key, 'participant', id_)
        def safe_payload(payload):
            clean = {k: v for k, v in payload.items() if k in ('from_seconds', 'to_seconds', 'from_rate', 'to_rate') and type(v) in (int, float) and math.isfinite(v)}
            if type(payload.get('visible')) is bool:
                clean['visible'] = payload['visible']
            if payload.get('reason') in ('user', 'resume'):
                clean['reason'] = payload['reason']
            return clean
        def watched(e):
            a, b = e.payload.get('from_seconds'), e.payload.get('to_seconds')
            return round(b - a, 3) if e.event_type == 'heartbeat' and type(a) in (int, float) and type(b) in (int, float) and b >= a else None
        signals = collect(db, since=start)
        summary = [{'participant': p(u), 'course_id': course_of.get(r), 'resource_id': r, 'kind': s.kind, 'progress': round(s.coverage, 4), 'watched_seconds': round(s.played_seconds, 1), 'replayed_seconds': round(s.replayed_seconds, 1), 'opens': s.opens, 'clicks': s.clicks, 'pauses': s.pauses, 'backward_seeks': s.backward_seeks, 'favorite': s.favorite, 'rating': s.rating, 'last_interaction_at': s.last_at.isoformat() if s.last_at else None, 'simulated': u in simulated} for (u, r), s in sorted(signals.items(), key=lambda kv: (p(kv[0][0]), kv[0][1]))]
        feedback = [{'participant': p(f.user_id), 'course_id': course_of.get(f.resource_id), 'resource_id': f.resource_id, 'favorite': f.favorite, 'rating': f.rating, 'updated_at': f.updated_at.isoformat() if f.updated_at else None} for f in db.scalars(select(Feedback).where((Feedback.favorite.is_(True)) | Feedback.rating.is_not(None)).order_by(Feedback.updated_at))]
        clicks = [{'participant': p(e.user_id), 'course_id': course_of.get(e.resource_id), 'resource_id': e.resource_id, 'interaction_type': e.event_type, 'context': e.context, 'algorithm': e.algorithm, 'rank': e.rank, 'timestamp': e.created_at.isoformat()} for e in db.scalars(select(UiEvent).where(UiEvent.created_at >= start, UiEvent.created_at <= end).order_by(UiEvent.created_at).limit(50000))]
        used={e.resource_id for e in events} | {s['resource_id'] for s in summary} | {f['resource_id'] for f in feedback}
        data = {'schema_version': 2, 'from': start.isoformat(), 'to': end.isoformat(), 'time_basis': 'received_at', 'pseudonymization': 'HMAC-SHA256, key held in database; pseudonymized, not anonymous', 'contains_simulated_data': bool(simulated),
                'events': [{'event': pseudonym(key, 'event', e.event_id), 'participant': p(e.user_id), 'session': pseudonym(key, 'session', e.session_id), 'course_id': course_of.get(e.resource_id), 'resource_id': e.resource_id, 'sequence': e.sequence, 'event_type': e.event_type, 'occurred_at': e.occurred_at.isoformat(), 'received_at': e.received_at.isoformat(), 'position_seconds': e.position_seconds, 'watched_seconds': watched(e), 'payload': safe_payload(e.payload)} for e in events],
                'interactions_summary': summary, 'feedback': feedback, 'clicks': clicks,
                'resources': [{'resource_id': r.id, 'course_id': r.course_id, 'kind': r.kind, 'duration': r.duration, 'archived': r.archived} for r in resources.values() if r.id in used],
                'courses': [{'course_id': c.id, 'title': c.title, 'category': c.category, 'level': c.level} for c in db.scalars(select(Course))]}
        db.commit()
        from fastapi.responses import JSONResponse
        return JSONResponse(data)

    @app.get('/admin/data-policy')
    def get_policy(user=Depends(admin), db=Depends(db_session)):
        row = policy(db)
        result = {'retention_days': row.retention_days, 'enabled': row.enabled}
        db.commit()
        return result

    @app.put('/admin/data-policy')
    def update_policy(data: PolicyInput, user=Depends(admin), db=Depends(db_session)):
        row = policy(db)
        row.retention_days, row.enabled = data.retention_days, data.enabled
        db.commit()
        return data.model_dump()

    @app.get('/admin/data-policy/preview')
    def preview(user=Depends(admin), db=Depends(db_session)):
        row = policy(db)
        result = purge(db, row.retention_days)
        db.commit()
        return result

    @app.post('/admin/data-policy/purge')
    def purge_now(user=Depends(admin), db=Depends(db_session)):
        row = policy(db)
        result = purge(db, row.retention_days, execute=True)
        db.commit()
        return result

    @app.get('/admin/participants')
    def participants(user=Depends(admin), db=Depends(db_session)):
        key = policy(db).pseudonym_key
        rows = list(db.scalars(select(User).where(User.role == 'learner').order_by(User.email)))
        result = [{'id': row.id, 'email': row.email, 'participant': pseudonym(key, 'participant', row.id), 'bootstrap': row.email == os.getenv('DEMO_EMAIL', '').lower()} for row in rows]
        db.commit()
        return result

    @app.delete('/admin/participants/{id_}')
    def delete_participant(id_: str, user=Depends(admin), db=Depends(db_session)):
        row = db.get(User, id_)
        if not row:
            raise HTTPException(404, 'Compte introuvable')
        if row.role != 'learner':
            raise HTTPException(403, 'La suppression des administrateurs est exclue de cette action')
        if row.email == os.getenv('DEMO_EMAIL', '').lower():
            raise HTTPException(409, 'Retirez DEMO_EMAIL et DEMO_PASSWORD de la configuration avant de supprimer le compte de démonstration, pour éviter sa recréation')
        for model in (Event, Feedback, IngestionRecord, UiEvent, LearningSession, AuthSession):
            db.execute(delete(model).where(model.user_id == id_))
        from .db import Record
        db.execute(delete(Record).where(Record.owner==id_))
        db.delete(row)
        db.commit()
        return {'deleted': True}
