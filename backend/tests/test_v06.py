"""Tests des lots 1 à 10 (v0.6) : notes, favoris, PDF, YouTube, clics, algorithmes 2 et 3,
cours, tableau de bord, export, jeu de démonstration et évaluation."""
import io
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.admin import youtube_id
from app.db import Course, Resource, User
from app.recommenders.interest import Signals, interest
from test_api import client, make_event


def promote(client):
    with client.app.state.sessions() as db:
        db.scalar(select(User).where(User.email == 'demo@example.com')).role = 'admin'
        db.commit()


def add_learner(client, email='learner@example.com', password='learner-password-long'):
    promote(client)
    assert client.post('/admin/learners', json={'email': email, 'password': password}).status_code == 201
    return 'Bearer ' + client.post('/auth/login', json={'email': email, 'password': password}).json()['access_token']


def test_rating_partial_update_and_favorites_page(client):
    assert client.put('/resources/video-1/feedback', json={'rating': 6}).status_code == 422
    assert client.put('/resources/video-1/feedback', json={'rating': 0}).status_code == 422
    assert client.put('/resources/video-1/feedback', json={'favorite': True}).json() == {'useful': None, 'favorite': True, 'rating': None}
    # Une note n'efface pas le favori (mise à jour partielle)
    assert client.put('/resources/video-1/feedback', json={'rating': 4}).json() == {'useful': None, 'favorite': True, 'rating': 4}
    assert client.get('/resources/video-1/feedback').json()['rating'] == 4
    favorites = client.get('/me/favorites').json()
    assert [f['id'] for f in favorites] == ['video-1']
    assert favorites[0]['average_rating'] == 4 and favorites[0]['rating_count'] == 1
    assert client.put('/resources/video-1/feedback', json={'favorite': False, 'rating': None}).json()['rating'] is None
    assert client.get('/me/favorites').json() == []
    catalogue = {r['id']: r for r in client.get('/resources').json()}
    assert catalogue['video-1']['average_rating'] is None


def test_youtube_links_validation_and_access():
    assert youtube_id('https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10s') == 'dQw4w9WgXcQ'
    assert youtube_id('https://youtu.be/dQw4w9WgXcQ?si=abc') == 'dQw4w9WgXcQ'
    assert youtube_id('youtube.com/embed/dQw4w9WgXcQ') == 'dQw4w9WgXcQ'
    assert youtube_id('https://m.youtube.com/shorts/dQw4w9WgXcQ') == 'dQw4w9WgXcQ'
    for bad in ('https://vimeo.com/123', 'https://www.youtube.com/watch?v=short', 'javascript:alert(1)', 'https://evil.com/watch?v=dQw4w9WgXcQ', ''):
        assert youtube_id(bad) is None


def test_admin_youtube_resource_and_course_detail(client):
    promote(client)
    course = client.post('/admin/courses', json={'title': 'IA', 'description': 'Cours', 'category': 'Intelligence artificielle', 'level': 'Avancé'}).json()
    assert course['category'] == 'Intelligence artificielle' and course['level'] == 'Avancé'
    base = {'title': 'Vidéo YouTube', 'topic': 'IA', 'description': '', 'level': 'Avancé', 'kind': 'video', 'duration': 212, 'course_id': course['id'], 'tags': []}
    assert client.post('/admin/resources', json={**base, 'youtube_url': 'https://vimeo.com/1'}).status_code == 422
    assert client.post('/admin/resources', json={**base, 'kind': 'file', 'duration': 0, 'youtube_url': 'https://youtu.be/dQw4w9WgXcQ'}).status_code == 422
    created = client.post('/admin/resources', json={**base, 'youtube_url': 'https://youtu.be/dQw4w9WgXcQ'}).json()
    assert created['ready'] and created['source'] == 'youtube' and created['youtube_id'] == 'dQw4w9WgXcQ'
    assert client.put(f"/admin/resources/{created['id']}/content", content=b'....ftyp', headers={'Content-Type': 'video/mp4'}).status_code == 409
    assert client.put(f"/admin/resources/{created['id']}", json={**base, 'youtube_url': 'https://youtu.be/aaaaaaaaaaa'}).status_code == 409
    access = client.get(f"/resources/{created['id']}/access-url").json()
    assert access['source'] == 'youtube' and access['youtube_id'] == 'dQw4w9WgXcQ'
    detail = client.get('/courses/' + course['id']).json()
    assert detail['category'] == 'Intelligence artificielle' and [r['id'] for r in detail['resources']] == [created['id']]
    assert detail['resources'][0]['source'] == 'youtube'
    assert next(c for c in client.get('/courses').json() if c['id'] == course['id'])['resource_count'] == 1
    assert client.get('/resources?level=Avancé').json()[0]['id'] == created['id']
    # Événements YouTube : même contrat que le MP4
    session = client.post(f"/resources/{created['id']}/sessions").json()['session_id']
    result = client.post('/events/batch', json={'events': [make_event(session, 0, 30, resource_id=created['id'])]}).json()
    assert result['results'][0]['status'] == 'accepted'
    client.put('/admin/courses/' + course['id'], json={**course, 'archived': True})
    assert client.get('/courses/' + course['id']).status_code == 404


def test_pdf_streamed_inline_without_new_tab(client, monkeypatch):
    from app import admin, main
    promote(client)
    class Body:
        def __init__(self, data):
            self.data = data
        def iter_chunks(self, size):
            yield self.data
    class Storage:
        files = {}
        def upload(self, file, key, content_type):
            Storage.files[key] = file.read()
        def open(self, key):
            return Body(Storage.files[key])
        def access_url(self, key):
            return 'https://signed.example/' + key
    monkeypatch.setattr(admin, 'get_storage', Storage)
    monkeypatch.setattr(main, 'get_storage', Storage)
    course = client.post('/admin/courses', json={'title': 'Docs'}).json()
    resource = client.post('/admin/resources', json={'title': 'PDF', 'topic': 'x', 'level': 'Débutant', 'kind': 'file', 'duration': 0, 'course_id': course['id']}).json()
    client.put(f"/admin/resources/{resource['id']}/content", content=b'%PDF-1.7 test', headers={'Content-Type': 'application/pdf'})
    response = client.get(f"/resources/{resource['id']}/document")
    assert response.status_code == 200
    assert response.headers['content-type'] == 'application/pdf'
    assert response.headers['content-disposition'] == 'inline'
    assert response.content == b'%PDF-1.7 test'
    assert client.get('/resources/video-1/document').status_code == 404
    listed = next(r for r in client.get('/resources').json() if r['id'] == resource['id'])
    assert listed['url'] == '' and listed['source'] == 'minio'
    session = client.post(f"/resources/{resource['id']}/sessions").json()['session_id']
    event = make_event(session, resource_id=resource['id'], event_type='document_open', position_seconds=0, payload={})
    assert client.post('/events/batch', json={'events': [event]}).json()['results'][0]['status'] == 'accepted'


def test_ui_events_idempotent_and_validated(client):
    event = {'id': str(uuid4()), 'resource_id': 'video-1', 'event_type': 'click', 'context': 'recommendations', 'request_id': str(uuid4()), 'algorithm': 'hybrid', 'rank': 1}
    assert client.post('/ui-events', json={'events': [event]}).json()['results'][0]['status'] == 'accepted'
    assert client.post('/ui-events', json={'events': [event]}).json()['results'][0]['status'] == 'duplicate'
    assert client.post('/ui-events', json={'events': [{**event, 'id': str(uuid4()), 'resource_id': 'missing'}]}).json()['results'][0]['status'] == 'rejected'
    assert client.post('/ui-events', json={'events': [{**event, 'event_type': 'hover'}]}).status_code == 422
    assert client.post('/ui-events', json={'events': [{**event, 'user_id': 'victim'}]}).status_code == 422


def test_progress_returns_viewed_passages(client):
    session = client.post('/resources/video-1/sessions').json()['session_id']
    client.post('/events/batch', json={'events': [make_event(session, 0, 30), make_event(session, 90, 120, sequence=2), make_event(session, 100, 120, sequence=3)]})
    progress = client.get('/resources/video-1/progress').json()
    assert progress['intervals'] == [[0, 30], [90, 120]]
    assert progress['played_seconds'] == 80 and progress['replayed_seconds'] == 20


def test_interest_weighting_rules():
    base = dict(kind='video', duration=600, opens=1)
    full = interest(Signals(coverage=1, **base))[0]
    # Durée longue et retours arrière ne sont pas un signal d'intérêt en soi
    assert interest(Signals(coverage=.5, played_seconds=5000, backward_seeks=30, **base))[0] == interest(Signals(coverage=.5, **base))[0]
    # Revisionnage compté seulement avec un signal positif
    assert interest(Signals(coverage=.5, replayed_seconds=300, **base))[0] == interest(Signals(coverage=.5, **base))[0]
    assert interest(Signals(coverage=1, replayed_seconds=300, **base))[0] > full
    # Note basse et abandon rapide pénalisent
    assert interest(Signals(coverage=1, rating=1, **base))[0] < full
    assert interest(Signals(coverage=.03, **base))[0] < 0
    assert interest(Signals(coverage=.03, favorite=True, **base))[0] > 0
    assert interest(Signals(kind='file', document_opens=1, favorite=True, rating=5))[0] > interest(Signals(kind='file', document_opens=1))[0] > 0
    assert -1 <= interest(Signals(coverage=.01, rating=1, **base))[0] <= 1


def seed_catalogue(db):
    db.add(Course(id='c-rec', title='Recommandation', description='', category='Recommandation', level='Débutant'))
    db.add(Course(id='c-stat', title='Statistiques', description='', category='Statistiques', level='Débutant'))
    db.flush()
    for n in range(1, 5):
        db.add(Resource(id=f'rec-{n}', title=f'Filtrage collaboratif {n}', description='recommandation matrice', topic='Recommandation', level='Débutant', kind='file', duration=0, url='https://example.com/a.pdf', tags=['recommandation'], course_id='c-rec'))
        db.add(Resource(id=f'stat-{n}', title=f'Probabilités {n}', description='loi normale variance', topic='Statistiques', level='Débutant', kind='file', duration=0, url='https://example.com/b.pdf', tags=['statistiques'], course_id='c-stat'))
    db.commit()


def test_recommendations_cold_start_then_change_with_behaviour(client):
    with client.app.state.sessions() as db:
        seed_catalogue(db)
        others = [User(id=f'peer-{n}', email=f'peer{n}@example.com', password_hash='x', interests=[]) for n in range(3)]
        db.add_all(others)
        db.commit()
    first = client.get('/recommendations').json()
    assert first['algorithm'] == 'hybrid' and first['effective_algorithm'] == 'cold_start' and first['fallback']
    assert first['request_id'] and first['items'][0]['rank'] == 1
    # Des pairs aiment rec-1 + rec-2 + rec-3 ; l'utilisateur aime rec-1
    for peer in ('peer-0', 'peer-1', 'peer-2'):
        for rid in ('rec-1', 'rec-2', 'rec-3'):
            with client.app.state.sessions() as db:
                from app.db import Feedback
                db.add(Feedback(user_id=peer, resource_id=rid, favorite=True, rating=5))
                db.commit()
    client.put('/resources/rec-1/feedback', json={'favorite': True, 'rating': 5})
    after = client.get('/recommendations').json()
    assert after['effective_algorithm'] == 'hybrid' and not after['fallback']
    ids = [i['id'] for i in after['items']]
    assert ids[0] in ('rec-2', 'rec-3') and 'rec-1' not in ids[:3]
    assert ids != [i['id'] for i in first['items']]
    assert set(after['items'][0]['explanation']) >= {'content', 'interactions', 'cold_start'}
    interactions = client.get('/recommendations?algorithm=interactions').json()
    assert interactions['effective_algorithm'] == 'interactions' and interactions['items'][0]['id'] in ('rec-2', 'rec-3')
    profile = client.get('/recommendations?algorithm=tfidf_profile').json()
    assert profile['effective_algorithm'] == 'tfidf_profile' and profile['items'][0]['id'].startswith('rec-')
    assert profile['profile_source'] == 'history_and_declared_interests'
    # Une note basse éloigne les contenus similaires
    client.put('/resources/rec-1/feedback', json={'favorite': False, 'rating': 1})
    disliked = client.get('/recommendations?algorithm=tfidf_profile').json()
    assert disliked['items'][0]['id'].startswith('stat-') or disliked['fallback']


def test_hybrid_parameters_validated(client):
    promote(client)
    assert client.post('/admin/algorithms/hybrid/preview', json={'parameters': {'alpha': 2}}).status_code == 422
    assert client.post('/admin/algorithms/hybrid/preview', json={'parameters': {'alpha': True}}).status_code == 422
    ok = client.post('/admin/algorithms/hybrid/preview', json={'parameters': {'alpha': .2, 'beta': .8, 'warmup': 3}})
    assert ok.status_code == 200 and ok.json()['parameters']['beta'] == .8
    assert client.post('/admin/algorithms/hybrid/preview', json={'participant': 'participant_unknown'}).status_code == 404
    families = {a['id']: a['family'] for a in client.get('/admin/algorithms').json()['algorithms']}
    assert families['interactions'] == 'collaborative' and families['hybrid'] == 'hybrid'
    detail = client.get('/admin/algorithms/hybrid').json()
    assert {'app/recommenders/hybrid.py', 'app/recommenders/interest.py'} <= {s['path'] for s in detail['sources']}


def test_demo_dataset_dashboard_export_and_evaluation(client):
    promote(client)
    created = client.post('/admin/demo-data', json={'users': 30, 'seed': 7}).json()
    assert created['users'] == 30 and created['events'] > 100
    status = client.get('/admin/demo-data').json()
    assert status['simulated_users'] == 30 and status['demo_resources'] >= 25
    # Comptes simulés : jamais de connexion possible
    assert client.post('/auth/login', json={'email': 'sim-001@simulation.local', 'password': 'anything-long-enough'}).status_code == 401
    # Régénération déterministe : même graine → mêmes volumes
    again = client.post('/admin/demo-data', json={'users': 30, 'seed': 7}).json()
    assert again == created
    dashboard = client.get('/admin/dashboard?days=90').json()
    totals = dashboard['totals']
    for key in ('learners', 'courses', 'resources', 'consultations', 'clicks', 'favorites', 'ratings', 'videos_viewed', 'average_progress', 'average_watch_seconds'):
        assert key in totals
    assert totals['learners'] >= 30 and totals['consultations'] > 0 and totals['videos_viewed'] > 0 and 0 < totals['average_progress'] <= 1
    assert dashboard['popular_resources'] and dashboard['top_courses'] and dashboard['top_viewed_segments'] and dashboard['activity']
    assert sum(r['count'] for r in dashboard['rating_distribution']) == totals['ratings']
    learners = client.get('/admin/analytics/learners?days=90').json()
    assert any(l['simulated'] for l in learners)
    detail = client.get('/admin/analytics/learners/' + learners[0]['participant'] + '?days=90').json()
    assert {'clicks', 'favorite', 'rating', 'played_seconds', 'coverage', 'replayed_seconds'} <= set(detail['resources'][0])
    assert detail['summary']['simulated']
    exported = client.get('/admin/exports?days=90').json()
    text = json.dumps(exported)
    assert '@' not in text and 'password' not in text and 'simulation.local' not in text
    assert exported['schema_version'] == 2 and exported['contains_simulated_data']
    assert all('course_id' in e for e in exported['events'][:20])
    assert exported['feedback'] and exported['clicks'] and exported['interactions_summary']
    assert {'participant', 'course_id', 'resource_id', 'progress', 'watched_seconds', 'favorite', 'rating'} <= set(exported['interactions_summary'][0])
    result = client.post('/admin/evaluation', json={'k': 5}).json()
    assert result['dataset']['users_evaluated'] > 5 and result['dataset']['contains_simulated_data']
    rows = {r['algorithm']: r for r in result['results']}
    assert set(rows) == {'random', 'popular', 'tfidf', 'tfidf_profile', 'interactions', 'hybrid'}
    for row in rows.values():
        for metric in ('precision', 'recall', 'ndcg', 'coverage', 'diversity'):
            assert 0 <= row[metric] <= 1
    # Sur données simulées par catégorie, les méthodes personnalisées battent l'aléatoire
    assert rows['hybrid']['ndcg'] > rows['random']['ndcg']
    assert rows['tfidf_profile']['ndcg'] > rows['random']['ndcg']
    assert len(result['sensitivity']) == 5
    runs = client.get('/admin/evaluation/runs').json()
    assert runs[0]['id'] == result['id']
    assert client.get('/admin/evaluation/runs/' + result['id']).json()['k'] == 5
    assert client.delete('/admin/demo-data').json()['removed_users'] == 30
    assert client.get('/admin/demo-data').json()['simulated_users'] == 0


def test_new_admin_routes_are_protected(client):
    for path in ('/admin/dashboard', '/admin/evaluation/runs', '/admin/demo-data'):
        assert client.get(path).status_code == 403
    assert client.post('/admin/evaluation', json={}).status_code == 403
    assert client.post('/admin/demo-data', json={}).status_code == 403
    assert client.delete('/admin/demo-data').status_code == 403


def test_metric_formulas():
    from app.evaluation import precision_recall_ndcg
    p, r, n = precision_recall_ndcg(['a', 'b', 'c'], {'a', 'c'}, 3)
    assert p == pytest.approx(2 / 3) and r == 1
    import math
    assert n == pytest.approx((1 + 1 / math.log2(4)) / (1 + 1 / math.log2(3)))
    assert precision_recall_ndcg(['x', 'y'], {'a'}, 2) == (0, 0, 0)


def test_short_admin_password_tolerated_for_existing_account(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import create_app
    monkeypatch.setenv('ADMIN_EMAIL', 'boss@example.com')
    monkeypatch.setenv('ADMIN_PASSWORD', 'long-enough-password')
    url = 'sqlite:///' + str(tmp_path / 'a.db')
    with TestClient(create_app(url)):
        pass
    monkeypatch.setenv('ADMIN_PASSWORD', 'short')
    with TestClient(create_app(url)) as c:  # compte existant : démarrage normal
        assert c.post('/auth/login', json={'email': 'boss@example.com', 'password': 'long-enough-password'}).status_code == 200
    monkeypatch.setenv('ADMIN_EMAIL', 'new@example.com')
    with pytest.raises(ValueError):
        with TestClient(create_app('sqlite:///' + str(tmp_path / 'b.db'))):
            pass


def test_local_pdf_round_trip(client, monkeypatch, tmp_path):
    promote(client)
    monkeypatch.setenv('LAB_MEDIA', str(tmp_path))
    course = client.post('/admin/courses', json={'title': 'Docs'}).json()
    resource = client.post('/admin/resources', json={'title': 'PDF', 'topic': 'x', 'level': 'Débutant', 'kind': 'file', 'duration': 0, 'course_id': course['id']}).json()
    data = b'%PDF-1.7' + b'x' * 130000
    client.put(f"/admin/resources/{resource['id']}/content", content=data, headers={'Content-Type': 'application/pdf'}).raise_for_status()
    assert client.get(f"/resources/{resource['id']}/document").content == data
