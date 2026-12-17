import uuid

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from .data_policy import policy, pseudonym
from .db import Course, Event, Resource, User
from .signals import interaction_data
from .academy import adapt, get, GLOBAL, rows
from .recommenders.base import ModelUnavailable
from .recommenders.registry import FAMILIES, REGISTRY, describe
from .recommenders.semantic import encoder
from .recommenders.service import recommend


class Preview(BaseModel):
    interests: list[str] = Field(default_factory=list, max_length=12)
    limit: int = Field(default=6, ge=1, le=20)
    parameters: dict = Field(default_factory=dict)
    participant: str = Field(default='', max_length=100)  # pseudonyme : simuler l'historique d'un participant

    @field_validator('interests')
    @classmethod
    def valid_interests(cls, values):
        if any(len(v) > 80 or not v.strip() for v in values):
            raise ValueError('Centres d’intérêt invalides')
        return values


def install_recommenders(app, db_session, current_user, visible, public_resource):
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Accès administrateur requis')
        return user

    def run(id_, interests, limit, parameters, db, user_id=None):
        if id_ not in REGISTRY:
            raise HTTPException(404, 'Algorithme inconnu')
        resources = list(db.scalars(select(Resource).where(*visible()).limit(5001)))
        categories = dict(db.execute(select(Course.id, Course.category)).all())
        for r in resources:
            r.category = categories.get(r.course_id, '')  # attribut transitoire pour le texte TF-IDF
        counts = dict(db.execute(select(Event.resource_id, func.count(func.distinct(Event.user_id))).group_by(Event.resource_id)).all())
        history = interaction_data(db) if user_id else None
        try:
            result = recommend(id_, resources, interests, counts, limit, parameters, history=history, user_id=user_id)
        except ModelUnavailable as error:
            raise HTTPException(503, str(error))
        except ValueError as error:
            raise HTTPException(422, str(error))
        ranked = result.pop('ranked')
        explanations = result['metadata'].get('explanations') or [{}] * len(ranked)
        consumed = result['metadata'].get('already_consumed') or [e.get('already_consumed', False) for e in explanations]
        result['request_id'] = str(uuid.uuid4())
        result['items'] = [{**public_resource(r), 'score': score, 'reason': result['reason'], 'rank': rank, 'explanation': explanations[rank - 1], 'already_consumed': bool(consumed[rank - 1]) if rank - 1 < len(consumed) else False} for rank, (r, score) in enumerate(ranked, 1)]
        return result

    @app.get('/algorithms')
    def available(user=Depends(current_user)):
        return {'families': FAMILIES, 'algorithms': [describe(row) for row in REGISTRY.values()]}

    @app.get('/recommendations')
    def recommendations(algorithm: str = 'hybrid', limit: int = Query(6, ge=1, le=20), user=Depends(current_user), db=Depends(db_session)):
        params=get(db,GLOBAL,'parameters') if algorithm=='hybrid' else {}
        hidden={r.target for r in rows(db,user.id,'hide')}
        pool=limit
        if algorithm=='hybrid':
            pool=5000
        result=run(algorithm,user.interests,pool,params,db,user.id)
        if algorithm=='hybrid':
            mapping={item['id']:item for item in result['items']}
            resources={r.id:r for r in db.scalars(select(Resource).where(*visible()))}
            ranking={'ranked':[(resources[x['id']],x['score']) for x in result['items'] if x['id'] in resources], 'reason':result['reason']}
            selected=adapt(db,user.id,ranking,limit,interaction_data(db),user.interests)
            result['items']=[{**mapping[r.id],'rank':i,'reason':reason,'adaptive_score':round(score,4)} for i,(r,score,reason) in enumerate(selected,1)]
            if 'explanations' in result['metadata']:
                result['metadata']['explanations']=[x['explanation'] for x in result['items']]
        else:
            result['items']=[item for item in result['items'] if item['id'] not in hidden]
        return result

    @app.get('/admin/algorithms')
    def catalogue(user=Depends(admin)):
        return {'families': FAMILIES, 'algorithms': [describe(row) for row in REGISTRY.values()]}

    @app.get('/admin/algorithms/{id_}')
    def detail(id_: str, user=Depends(admin)):
        if id_ not in REGISTRY:
            raise HTTPException(404, 'Algorithme inconnu')
        return describe(REGISTRY[id_], include_source=True)

    @app.post('/admin/algorithms/{id_}/preview')
    def preview(id_: str, data: Preview, user=Depends(admin), db=Depends(db_session)):
        user_id = None
        interests = data.interests
        if data.participant:
            key = policy(db).pseudonym_key
            match = next((u for u in db.scalars(select(User).where(User.role == 'learner')) if pseudonym(key, 'participant', u.id) == data.participant), None)
            if not match:
                raise HTTPException(404, 'Participant introuvable')
            user_id = match.id
            interests = interests or match.interests
        return run(id_, interests, data.limit, data.parameters, db, user_id)

    @app.post('/admin/semantic-model/prepare')
    def prepare(user=Depends(admin)):
        try:
            return encoder.prepare()
        except ModelUnavailable as error:
            raise HTTPException(503, str(error))

    @app.get('/admin/semantic-model')
    def model_status(user=Depends(admin)):
        return encoder.status()
