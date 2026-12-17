import asyncio
import hashlib
import math
import secrets
import uuid
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pwdlib import PasswordHash
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from .db import AuthSession, Course, Event, Feedback, IngestionRecord, LearningSession, Resource, UiEvent, User, database, now
from .metrics import coverage
from .seed import seed
from . import youtube, academy, studio, live
from .migrate import migrate
from .admin import install_admin
from .storage import get_storage
from .analytics import install_analytics
from .recommender_routes import install_recommenders
from .data_policy import policy, retention_loop
from .dashboard import install_dashboard
from .evaluation import install_evaluation
from .demo_data import auto_generate, install_demo

passwords = PasswordHash.recommended()
dummy_hash = passwords.hash('invalid-password-placeholder')


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class Profile(BaseModel):
    interests: list[str] = Field(max_length=12)

    @field_validator('interests')
    @classmethod
    def clean(cls, values):
        if any(not v.strip() or len(v) > 80 for v in values):
            raise ValueError('Centres d’intérêt invalides')
        return list(dict.fromkeys(v.strip() for v in values))


class InputEvent(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    schema_version: Literal[1] = 1
    event_id: uuid.UUID
    session_id: uuid.UUID
    sequence: int = Field(ge=1)
    resource_id: str = Field(max_length=100)
    event_type: Literal['play', 'playing', 'pause', 'seek', 'rate_change', 'heartbeat', 'waiting', 'visibility_change', 'ended', 'resource_download', 'document_open']
    occurred_at: datetime
    position_seconds: float = Field(ge=0)
    payload: dict = Field(default_factory=dict)

    @field_validator('occurred_at')
    @classmethod
    def timezone_required(cls, value):
        if value.tzinfo is None:
            raise ValueError('Fuseau horaire requis')
        return value


class Batch(BaseModel):
    events: list[InputEvent] = Field(min_length=1, max_length=100)


class FeedbackInput(BaseModel):
    """Mise à jour partielle : seuls les champs transmis sont modifiés."""
    useful: bool | None = None
    favorite: bool = False
    rating: int | None = Field(default=None, ge=1, le=5)


class InputUiEvent(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: uuid.UUID
    resource_id: str = Field(max_length=100)
    event_type: Literal['click', 'impression']
    context: Literal['catalogue', 'recommendations', 'favorites', 'course']
    request_id: uuid.UUID | None = None
    algorithm: str | None = Field(default=None, max_length=50)
    rank: int | None = Field(default=None, ge=1, le=100)


class UiBatch(BaseModel):
    events: list[InputUiEvent] = Field(min_length=1, max_length=50)


def resource_source(r):
    return 'youtube' if getattr(r, 'youtube_id', None) else 'minio' if r.object_key else 'url'


def public_resource(r):
    data = {key: getattr(r, key) for key in ['id', 'title', 'description', 'topic', 'level', 'kind', 'duration', 'url', 'tags', 'course_id', 'archived']}
    data['source'] = resource_source(r)
    data['youtube_id'] = r.youtube_id
    if data['source'] == 'minio':
        data['url'] = ''  # jamais de clé ni d'URL interne : passer par /access-url
    return data


def create_app(database_url=None):
    engine, sessions = database(database_url)

    @asynccontextmanager
    async def lifespan(app):
        migrate(engine)
        with sessions() as db:
            seed(db)
            if youtube.enabled():
                youtube.seed_catalog(db)
            policy(db)
            db.commit()
            if not live.real_only():
                auto_generate(db)
            academy.initial_categories(db)
        sync = asyncio.create_task(studio.sync_loop(sessions))
        task = asyncio.create_task(retention_loop(sessions))
        try:
            yield
        finally:
            sync.cancel()
            with suppress(asyncio.CancelledError):
                await sync
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            engine.dispose()

    app = FastAPI(title='Learning Recsys Lab', lifespan=lifespan)
    app.state.sessions = sessions

    @app.middleware('http')
    async def body_limit(request, call_next):
        if request.method in ('POST', 'PUT', 'PATCH') and not (request.method == 'PUT' and request.url.path.endswith('/content')):
            # Read a bounded stream, including requests without Content-Length.
            chunks, size = [], 0
            async for chunk in request.stream():
                size += len(chunk)
                if size > 262144:
                    from starlette.responses import JSONResponse
                    return JSONResponse({'detail': 'Requête trop volumineuse'}, status_code=413)
                chunks.append(chunk)
            request._body = b''.join(chunks)
        return await call_next(request)

    def db_session():
        with sessions() as db:
            live.configure(db)
            yield db

    def current_user(credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer(auto_error=False)), db=Depends(db_session)):
        if not credentials:
            raise HTTPException(401, 'Connexion requise')
        auth = db.get(AuthSession, hashlib.sha256(credentials.credentials.encode()).hexdigest())
        if not auth or auth.expires_at.replace(tzinfo=timezone.utc) <= now():
            raise HTTPException(401, 'Session expirée')
        user = db.get(User, auth.user_id)
        if not user:
            raise HTTPException(401, 'Compte indisponible')
        return user

    @app.get('/health')
    def health():
        return {'status': 'ok'}

    @app.post('/auth/login')
    def login(data: Login, db=Depends(db_session)):
        user = db.scalar(select(User).where(User.email == data.email.strip().lower()))
        valid = passwords.verify(data.password, user.password_hash if user else dummy_hash)
        if not user or not valid or user.simulated or academy.get(db,user.id,'blocked'):
            raise HTTPException(401, 'Identifiants incorrects')
        token = secrets.token_urlsafe(32)
        db.add(AuthSession(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id=user.id, expires_at=now() + timedelta(hours=8)))
        db.commit()
        return {'access_token': token, 'token_type': 'bearer'}

    @app.post('/auth/logout', status_code=204)
    def logout(credentials=Depends(HTTPBearer()), user=Depends(current_user), db=Depends(db_session)):
        auth = db.get(AuthSession, hashlib.sha256(credentials.credentials.encode()).hexdigest())
        if auth:
            db.delete(auth)
            db.commit()

    @app.get('/me')
    def me(user=Depends(current_user)):
        return {'id': user.id, 'email': user.email, 'interests': user.interests, 'role': user.role}

    @app.patch('/me/profile')
    def profile(data: Profile, user=Depends(current_user), db=Depends(db_session)):
        user.interests = data.interests
        db.commit()
        return {'interests': user.interests}

    def visible():
        return (Resource.archived.is_(False), (Resource.url != '') | Resource.object_key.is_not(None), Resource.course_id.is_(None) | Resource.course_id.in_(select(Course.id).where(Course.archived.is_(False))))

    def ratings(db, ids=None):
        query = select(Feedback.resource_id, func.avg(Feedback.rating), func.count(Feedback.rating)).where(Feedback.rating.is_not(None)).group_by(Feedback.resource_id)
        if ids is not None:
            query = query.where(Feedback.resource_id.in_(ids))
        return {id_: (round(float(avg), 2), count) for id_, avg, count in db.execute(query)}

    def with_ratings(db, rows):
        stats = ratings(db, [r.id for r in rows])
        return [{**public_resource(r), 'average_rating': stats.get(r.id, (None, 0))[0], 'rating_count': stats.get(r.id, (None, 0))[1]} for r in rows]

    def course_json(c, count=None):
        return {'id': c.id, 'title': c.title, 'description': c.description, 'category': c.category, 'level': c.level, 'resource_count': count}

    @app.get('/courses')
    def courses(user=Depends(current_user), db=Depends(db_session)):
        counts = dict(db.execute(select(Resource.course_id, func.count()).where(*visible()).group_by(Resource.course_id)).all())
        covers = {}
        for cid, vid in db.execute(select(Resource.course_id, Resource.youtube_id).where(*visible(), Resource.youtube_id.is_not(None)).order_by(Resource.id)):
            covers.setdefault(cid,vid)
        return [dict(course_json(c, counts.get(c.id, 0)), cover=covers.get(c.id)) for c in db.scalars(select(Course).where(Course.archived.is_(False)).order_by(Course.title))]

    @app.get('/courses/{id_}')
    def course_detail(id_: str, user=Depends(current_user), db=Depends(db_session)):
        c = db.get(Course, id_)
        if not c or c.archived:
            raise HTTPException(404, 'Cours introuvable')
        rows = list(db.scalars(select(Resource).where(*visible(), Resource.course_id == id_).order_by(Resource.id if id_.startswith("yt-") else Resource.title)))
        return {**course_json(c, len(rows)), 'resources': with_ratings(db, rows)}

    @app.get('/me/favorites')
    def favorites(user=Depends(current_user), db=Depends(db_session)):
        ids = list(db.scalars(select(Feedback.resource_id).where(Feedback.user_id == user.id, Feedback.favorite.is_(True)).order_by(Feedback.updated_at.desc())))
        rows = {r.id: r for r in db.scalars(select(Resource).where(*visible(), Resource.id.in_(ids)))}
        return with_ratings(db, [rows[i] for i in ids if i in rows])

    @app.post('/ui-events')
    def ui_events(data: UiBatch, user=Depends(current_user), db=Depends(db_session)):
        results = []
        for event in data.events:
            id_ = str(event.id)
            if db.get(UiEvent, id_):
                results.append({'id': id_, 'status': 'duplicate'})
                continue
            if not db.get(Resource, event.resource_id):
                results.append({'id': id_, 'status': 'rejected'})
                continue
            try:
                with db.begin_nested():
                    db.add(UiEvent(id=id_, user_id=user.id, resource_id=event.resource_id, event_type=event.event_type, context=event.context, request_id=str(event.request_id) if event.request_id else None, algorithm=event.algorithm, rank=event.rank))
                    db.flush()
                    results.append({'id': id_, 'status': 'accepted'})
            except IntegrityError:
                results.append({'id': id_, 'status': 'duplicate'})
        db.commit()
        return {'results': results}

    @app.get('/resources')
    def resources(q: str = '', topic: str = '', kind: str = '', course_id: str = '', level: str = '', offset: int = 0, limit: int = Query(20, ge=1, le=100), user=Depends(current_user), db=Depends(db_session)):
        query = select(Resource).where(*visible())
        if level:
            query = query.where(Resource.level == level)
        if q:
            term = '%' + q[:100] + '%'
            query = query.where(Resource.title.ilike(term) | Resource.topic.ilike(term) | Resource.description.ilike(term))
        if topic:
            query = query.where(Resource.topic == topic)
        if course_id:
            query = query.where(Resource.course_id == course_id)
        if kind:
            query = query.where(Resource.kind == kind)
        return with_ratings(db, list(db.scalars(query.order_by(Resource.id).offset(max(0, offset)).limit(limit))))

    def resource_or_404(db, id_):
        resource = db.get(Resource, id_)
        if not resource or resource.archived or (not resource.url and not resource.object_key) or (resource.course_id and db.get(Course, resource.course_id).archived):
            raise HTTPException(404, 'Ressource introuvable')
        return resource

    @app.get('/resources/{id_}/access-url')
    def access_url(id_: str, user=Depends(current_user), db=Depends(db_session)):
        resource = resource_or_404(db, id_)
        if resource.youtube_id:
            return {'url': resource.url, 'youtube_id': resource.youtube_id, 'source': 'youtube', 'expires_in': None}
        return {'url': get_storage().access_url(resource.object_key) if resource.object_key else resource.url, 'source': resource_source(resource), 'expires_in': 300 if resource.object_key else None}

    @app.get('/resources/{id_}/document')
    def document(id_: str, user=Depends(current_user), db=Depends(db_session)):
        """PDF relayé par l'API pour l'afficher dans la page (iframe), MinIO ou lien public."""
        resource = resource_or_404(db, id_)
        if resource.kind != 'file':
            raise HTTPException(404, 'Document introuvable')
        headers = {'Content-Disposition': 'inline', 'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'}
        if resource.object_key:
            try:
                body = get_storage().open(resource.object_key)
            except Exception:
                raise HTTPException(503, 'Stockage indisponible')
            def chunks():
                try:
                    if hasattr(body, 'iter_chunks'):
                        yield from body.iter_chunks(65536)
                        return
                    while block := body.read(65536):
                        yield block
                finally:
                    if hasattr(body, 'close'):
                        body.close()
            return StreamingResponse(chunks(), media_type='application/pdf', headers=headers)
        import urllib.request
        if not resource.url.startswith(('https://', 'http://')):
            raise HTTPException(404, 'Document introuvable')
        try:
            remote = urllib.request.urlopen(urllib.request.Request(resource.url, headers={'User-Agent': 'learning-lab'}), timeout=20)
        except Exception:
            raise HTTPException(502, 'Document externe indisponible')
        def stream(limit=200 * 1024 * 1024):
            size = 0
            with remote:
                while chunk := remote.read(65536):
                    size += len(chunk)
                    if size > limit:
                        break
                    yield chunk
        return StreamingResponse(stream(), media_type='application/pdf', headers=headers)

    @app.post('/resources/{id_}/sessions')
    def start_session(id_: str, user=Depends(current_user), db=Depends(db_session)):
        resource_or_404(db, id_)
        session = LearningSession(id=str(uuid.uuid4()), user_id=user.id, resource_id=id_)
        db.add(session)
        db.commit()
        return {'session_id': session.id}

    @app.get('/resources/{id_}/progress')
    def progress(id_: str, user=Depends(current_user), db=Depends(db_session)):
        resource = resource_or_404(db, id_)
        events = list(db.scalars(select(Event).where(Event.user_id == user.id, Event.resource_id == id_).order_by(Event.occurred_at, Event.sequence)))
        intervals = [(e.payload['from_seconds'], e.payload['to_seconds']) for e in events if e.event_type == 'heartbeat']
        result = coverage(intervals, resource.duration)
        merged = []
        for a, b in sorted(intervals):
            a, b = max(0, a), min(resource.duration, b)
            if b <= a:
                continue
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        played = sum(max(0, min(b, resource.duration) - max(a, 0)) for a, b in intervals)
        return {**result, 'position_seconds': events[-1].position_seconds if events else 0, 'event_count': len(events), 'intervals': merged, 'played_seconds': played, 'replayed_seconds': max(0, played - result['covered_seconds'])}

    @app.post('/events/batch')
    def ingest(data: Batch, user=Depends(current_user), db=Depends(db_session)):
        results = []
        for event in data.events:
            id_ = str(event.event_id)
            session = db.get(LearningSession, str(event.session_id))
            resource = db.get(Resource, event.resource_id)
            if not session or session.user_id != user.id or session.resource_id != event.resource_id or not resource:
                results.append({'event_id': id_, 'status': 'rejected', 'reason': 'Session ou ressource inaccessible'})
                continue
            if db.get(Event, id_):
                results.append({'event_id': id_, 'status': 'duplicate'})
                continue
            error = None
            if event.position_seconds > resource.duration + 2:
                error = 'Position hors limites'
            p = event.payload
            if event.event_type in ('heartbeat', 'seek'):
                a, b = p.get('from_seconds'), p.get('to_seconds')
                if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 or v > resource.duration + 2 for v in (a, b)):
                    error = 'Intervalle invalide'
                elif event.event_type == 'heartbeat' and (b < a or b - a > 60):
                    error = 'Intervalle de lecture invalide'
            if event.event_type == 'rate_change' and any(type(p.get(k)) not in (int, float) or not math.isfinite(p[k]) or not 0.25 <= p[k] <= 4 for k in ('from_rate', 'to_rate')):
                error = 'Vitesse invalide'
            if error:
                results.append({'event_id': id_, 'status': 'rejected', 'reason': error})
                continue
            try:
                with db.begin_nested():
                    db.add(Event(event_id=id_, user_id=user.id, resource_id=event.resource_id, session_id=str(event.session_id), sequence=event.sequence, event_type=event.event_type, occurred_at=event.occurred_at, position_seconds=event.position_seconds, payload=p))
                    db.flush()
                status = 'accepted'
            except IntegrityError:
                status = 'duplicate'
            results.append({'event_id': id_, 'status': status})
        db.add(IngestionRecord(user_id=user.id, accepted=sum(r['status'] == 'accepted' for r in results), duplicate=sum(r['status'] == 'duplicate' for r in results), rejected=sum(r['status'] == 'rejected' for r in results)))
        db.commit()
        return {'results': results}

    @app.put('/resources/{id_}/feedback')
    def feedback(id_: str, data: FeedbackInput, user=Depends(current_user), db=Depends(db_session)):
        resource_or_404(db, id_)
        row = db.scalar(select(Feedback).where(Feedback.user_id == user.id, Feedback.resource_id == id_))
        if not row:
            row = Feedback(user_id=user.id, resource_id=id_)
            db.add(row)
        for field in data.model_fields_set:
            setattr(row, field, getattr(data, field))
        if row.favorite is None:
            row.favorite = False
        changes=[]
        if 'favorite' in data.model_fields_set:
            changes.append('Favori ajouté' if row.favorite else 'Favori retiré')
        if 'rating' in data.model_fields_set:
            changes.append(f'Note {row.rating}/5' if row.rating else 'Note retirée')
        if changes:
            academy.put(db,user.id,'feedback_log',id_,{'label':' · '.join(changes)},True)
        row.updated_at = now()
        db.commit()
        return {'useful': row.useful, 'favorite': row.favorite, 'rating': row.rating}

    @app.get('/resources/{id_}/feedback')
    def get_feedback(id_: str, user=Depends(current_user), db=Depends(db_session)):
        resource_or_404(db, id_)
        row = db.scalar(select(Feedback).where(Feedback.user_id == user.id, Feedback.resource_id == id_))
        return {'useful': row.useful if row else None, 'favorite': row.favorite if row else False, 'rating': row.rating if row else None}

    live.install(app, db_session, current_user)
    academy.install(app, db_session, current_user, visible, public_resource)
    studio.install(app, db_session, current_user, visible)
    install_recommenders(app, db_session, current_user, visible, public_resource)
    youtube.install_youtube(app, db_session, current_user)
    install_admin(app, db_session, current_user)
    install_analytics(app, db_session, current_user)
    install_dashboard(app, db_session, current_user)
    install_evaluation(app, db_session, current_user)
    install_demo(app, db_session, current_user)
    return app


app = create_app()


