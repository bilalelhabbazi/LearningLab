from test_api import client, make_event, create_app, TestClient
from test_v06 import promote
from app.db import User
from sqlalchemy import select

def test_live(client, monkeypatch, tmp_path):
    monkeypatch.setenv('REAL_ONLY','1')
    assert client.get('/admin/live').status_code==403
    promote(client)
    before=client.get('/admin/live').json()
    session=client.post('/resources/video-1/sessions').json()['session_id']
    event=make_event(session,0,7)
    for status in ('accepted','duplicate'):
        assert client.post('/events/batch',json={'events':[event]}).json()['results'][0]['status']==status
    assert client.put('/resources/video-1/feedback',json={'favorite':True}).is_success
    feed=client.get('/admin/live?after='+before['version']).json()
    assert feed['version']!=before['version']
    assert {'heartbeat','open','feedback_log'} <= {r['kind'] for r in feed['entries']}
    for url in ('/admin/dashboard','/admin/analytics','/admin/analytics/learners'):
        assert client.get(url).is_success
    client.post('/auth/logout')
    with TestClient(create_app('sqlite:///'+str(tmp_path/'test.db'))) as other:
        auth=other.post('/auth/login',json=dict(email='demo@example.com',password='test-password-long-enough')).json()
        other.headers['Authorization']='Bearer '+auth['access_token']
        assert other.get('/resources/video-1/progress').json()['covered_seconds']==7
        assert other.get('/resources/video-1/feedback').json()['favorite']

