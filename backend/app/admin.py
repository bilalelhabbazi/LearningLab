import re
import tempfile
import uuid
from urllib.parse import parse_qs, urlparse

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from .db import Course, Resource, User
from .storage import get_storage


class CourseInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default='', max_length=5000)
    category: str = Field(default='', max_length=100)
    level: str = Field(default='', max_length=100)
    archived: bool = False


YOUTUBE_ID = re.compile(r'^[A-Za-z0-9_-]{11}$')


def youtube_id(url):
    """Identifiant YouTube depuis watch?v=, youtu.be/, /embed/, /shorts/ ou /live/. None si invalide."""
    url = (url or '').strip()
    if YOUTUBE_ID.match(url):
        return url
    try:
        parsed = urlparse(url if '://' in url else 'https://' + url)
    except ValueError:
        return None
    host = (parsed.hostname or '').lower().removeprefix('www.').removeprefix('m.')
    candidate = None
    if host == 'youtu.be':
        candidate = parsed.path.strip('/').split('/')[0]
    elif host in ('youtube.com', 'youtube-nocookie.com', 'music.youtube.com'):
        parts = [p for p in parsed.path.split('/') if p]
        if parts[:1] == ['watch']:
            candidate = parse_qs(parsed.query).get('v', [None])[0]
        elif len(parts) >= 2 and parts[0] in ('embed', 'shorts', 'live', 'v'):
            candidate = parts[1]
    return candidate if candidate and YOUTUBE_ID.match(candidate) else None


class ResourceInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default='', max_length=5000)
    topic: str = Field(min_length=1, max_length=100)
    level: str = Field(min_length=1, max_length=100)
    kind: str = Field(pattern='^(video|file)$')
    duration: float = Field(ge=0, le=86400)
    tags: list[str] = Field(default_factory=list, max_length=20)
    course_id: str
    archived: bool = False
    youtube_url: str | None = Field(default=None, max_length=300)


class LearnerInput(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
    password: str = Field(min_length=12, max_length=256)


def install_admin(app, db_session, current_user):
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Accès administrateur requis')
        return user

    def course(db, id_):
        row = db.get(Course, id_)
        if not row:
            raise HTTPException(404, 'Cours introuvable')
        return row

    def resource(db, id_):
        row = db.get(Resource, id_)
        if not row:
            raise HTTPException(404, 'Ressource introuvable')
        return row

    def course_json(row):
        return {k: getattr(row, k) for k in ('id', 'title', 'description', 'category', 'level', 'archived')}

    def resource_json(row):
        return {**{k: getattr(row, k) for k in ('id', 'title', 'description', 'topic', 'level', 'kind', 'duration', 'tags', 'course_id', 'archived', 'youtube_id')}, 'source': 'youtube' if row.youtube_id else 'minio' if row.object_key else 'url' if row.url else 'draft', 'youtube_url': row.url if row.youtube_id else None, 'ready': bool(row.url or row.object_key)}

    @app.get('/admin/courses')
    def courses(user=Depends(admin), db=Depends(db_session)):
        return [course_json(c) for c in db.scalars(select(Course).order_by(Course.title))]

    @app.post('/admin/courses', status_code=201)
    def create_course(data: CourseInput, user=Depends(admin), db=Depends(db_session)):
        row = Course(id=str(uuid.uuid4()), **data.model_dump())
        db.add(row)
        db.commit()
        return course_json(row)

    @app.put('/admin/courses/{id_}')
    def update_course(id_: str, data: CourseInput, user=Depends(admin), db=Depends(db_session)):
        row = course(db, id_)
        for k, v in data.model_dump().items():
            setattr(row, k, v)
        db.commit()
        return course_json(row)

    @app.post('/admin/learners', status_code=201)
    def create_learner(data: LearnerInput, user=Depends(admin), db=Depends(db_session)):
        from .main import passwords
        from sqlalchemy.exc import IntegrityError
        row = User(id=str(uuid.uuid4()), email=data.email.lower(), password_hash=passwords.hash(data.password), interests=[], role='learner')
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, 'Ce compte existe déjà')
        return {'id': row.id, 'email': row.email, 'role': row.role}

    @app.get('/admin/resources')
    def resources(user=Depends(admin), db=Depends(db_session)):
        return [resource_json(r) for r in db.scalars(select(Resource).order_by(Resource.title))]

    def validate_resource(data, db):
        c = course(db, data.course_id)
        if c.archived and not data.archived:
            raise HTTPException(422, 'Choisissez un cours actif')
        if data.kind == 'video' and data.duration <= 0:
            raise HTTPException(422, 'La durée vidéo est obligatoire')
        if any(len(tag) > 80 for tag in data.tags):
            raise HTTPException(422, 'Mot-clé trop long')
        if data.youtube_url:
            if data.kind != 'video':
                raise HTTPException(422, 'Un lien YouTube correspond au format vidéo')
            if not youtube_id(data.youtube_url):
                raise HTTPException(422, 'Lien YouTube invalide : utilisez youtube.com/watch?v=…, youtu.be/… ou /embed/…')

    def fields(data):
        values = data.model_dump()
        values.pop('youtube_url', None)
        return values

    def apply_youtube(row, data):
        if data.youtube_url:
            id_ = youtube_id(data.youtube_url)
            row.youtube_id, row.url = id_, f'https://www.youtube.com/watch?v={id_}'

    @app.post('/admin/resources', status_code=201)
    def create_resource(data: ResourceInput, user=Depends(admin), db=Depends(db_session)):
        validate_resource(data, db)
        row = Resource(id=str(uuid.uuid4()), url='', **fields(data))
        apply_youtube(row, data)
        db.add(row)
        db.commit()
        return resource_json(row)

    @app.put('/admin/resources/{id_}')
    def update_resource(id_: str, data: ResourceInput, user=Depends(admin), db=Depends(db_session)):
        row = resource(db, id_)
        validate_resource(data, db)
        if (row.object_key or row.url) and (row.kind != data.kind or row.duration != data.duration):
            raise HTTPException(409, 'Type et durée immuables après import pour préserver la progression')
        if data.youtube_url and row.object_key:
            raise HTTPException(409, 'Ressource déjà importée dans MinIO ; créez une nouvelle ressource YouTube')
        if data.youtube_url and row.url and not row.youtube_id:
            raise HTTPException(409, 'Ressource déjà associée à un lien ; créez une nouvelle ressource YouTube')
        if row.youtube_id and data.youtube_url and youtube_id(data.youtube_url) != row.youtube_id:
            raise HTTPException(409, 'Vidéo YouTube immuable pour préserver la progression ; créez une nouvelle ressource')
        for k, v in fields(data).items():
            setattr(row, k, v)
        apply_youtube(row, data)
        db.commit()
        return resource_json(row)

    @app.put('/admin/resources/{id_}/content')
    async def upload(id_: str, request: Request, user=Depends(admin), db=Depends(db_session)):
        row = resource(db, id_)
        if row.object_key or row.url:
            raise HTTPException(409, 'Contenu déjà importé ; créez une nouvelle ressource pour le remplacer')
        expected = 'video/mp4' if row.kind == 'video' else 'application/pdf'
        if request.headers.get('content-type', '').split(';')[0] != expected:
            raise HTTPException(415, 'Importer un MP4 ou PDF correspondant au type choisi')
        maximum = 200 * 1024 * 1024
        size = 0
        # Streaming to a temporary file: no 200 MB allocation in API memory.
        with tempfile.TemporaryFile() as file:
            async for chunk in request.stream():
                size += len(chunk)
                if size > maximum:
                    raise HTTPException(413, 'Fichier limité à 200 Mo')
                await run_in_threadpool(file.write, chunk)
            file.seek(0)
            header = file.read(32)
            if (row.kind == 'file' and not header.startswith(b'%PDF-')) or (row.kind == 'video' and header[4:8] != b'ftyp'):
                raise HTTPException(415, 'Signature de fichier invalide')
            file.seek(0)
            key = f'resources/{row.id}/{uuid.uuid4()}'
            try:
                await run_in_threadpool(get_storage().upload, file, key, expected)
            except Exception as error:
                import logging
                logging.getLogger(__name__).error('Stockage indisponible : %s', type(error).__name__)
                raise HTTPException(503, 'Stockage indisponible ; réessayez cet import')
        row.object_key = key
        db.commit()
        return resource_json(row)
