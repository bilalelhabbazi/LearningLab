from test_api import client
from test_v06 import promote
from app import youtube
from app.db import Resource
from sqlalchemy import select

def test_library(client):
    with client.app.state.sessions() as db:
        youtube.seed_catalog(db)
        youtube.seed_catalog(db)
        ids = list(db.scalars(select(Resource.youtube_id).where(Resource.youtube_id.is_not(None))))
        assert len(ids) == len(set(ids)) == 563
    courses = client.get('/courses').json()
    assert len(courses) == 26
    assert all(c['cover'] for c in courses)
    assert len(client.get('/resources?offset=500&limit=24').json()) == 24
    assert client.get('/resources?q=Elzero').json()

def test_youtube_import(client,monkeypatch):
    url='/admin/youtube'
    body={'playlist':'https://www.youtube.com/playlist?list=PL1234567890012','category':'Web'}
    assert client.post(url,json=body).status_code==403
    promote(client)
    monkeypatch.delenv('YOUTUBE_API_KEY', raising=False)
    assert client.post(url,json=body).status_code==503
    assert client.post(url,json={**body,'playlist':'bad'}).status_code==422
    def fetch(endpoint,**kwargs):
        if endpoint=='playlists':
            return {'items':[{'snippet':{'title':'Test','channelTitle':'Test Channel'}}]}
        if endpoint=='playlistItems':
            if 'pageToken' in kwargs:
                return {'items':[{'contentDetails':{'videoId':'AAAAAAAAAAB'}}]}
            return {'items':[{'contentDetails':{'videoId':'AAAAAAAAAAA'}}],'nextPageToken':'second'}
        return {'items':[{'id':kwargs['id'],'status':{'embeddable':kwargs['id'].endswith('A'),'privacyStatus':'public'},'snippet':{'title':'Test'},'contentDetails':{'duration':'PT1H2M3S'}}]}
    monkeypatch.setattr(youtube,'fetch',fetch)
    assert client.post(url,json=body).json()['added']==1
    assert client.post(url,json=body).json()['duplicates']==1
    row=client.get('/courses/yt-PL1234567890012').json()['resources'][0]
    assert row['duration']==3723 and row['youtube_id']=='AAAAAAAAAAA'
