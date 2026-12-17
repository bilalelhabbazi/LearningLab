from test_api import client
from test_v06 import promote
from app.db import User,Resource,Course,Event,LearningSession
from app.knowledge import questions,LESSONS,excerpt
from app.academy import material
from app.studio import certificate_pdf
from sqlalchemy import select
from uuid import uuid4


def test_path_quiz_and_later(client):
    assert client.get('/studio').status_code==403
    assert client.post('/academy',json={'kind':'profile','goal':'Data Scientist','interests':['Python'],'board':True,'name':'Learner'}).status_code==200
    for kind in ['note','later','hide','plan','post','report']:
        assert client.post('/academy',json={'kind':kind,'target':'video-1' if kind!='plan' else '', 'day':'2026-12-25','text':'Bonjour','position':25}).status_code==200
    data=client.get('/academy').json()
    assert data['notes'][0]['position']==25 and data['later']==['video-1']
    assert data['leaders'][0]['name']=='Learner'
    assert 'video-1' not in [r['id'] for r in client.get('/recommendations').json()['items']]
    assert client.get('/academy/discuss/video-1').json()[0]['text']=='Bonjour'
    assert client.get('/academy/lesson/position').json()['quiz'][0].get('answer') is None
    ans=[x['answer'] for x in questions('','position')]
    assert client.post('/academy',json={'kind':'quiz','target':'position','answers':ans}).json()['level']=='Avancé'
    assert client.get('/academy').json()['profile']['level']=='Avancé'
    assert client.get('/academy/search?q=vidéo').status_code==200
    assert client.get('/academy/content/video-1').json()['kind']=='video'


def test_validation_and_pdf(client):
    with client.app.state.sessions() as db:
        uid=db.scalar(select(User.id).where(User.email=='demo@example.com'))
        db.add(Course(id='c',title='SQL et bases relationnelles',description='SQL'))
        db.flush()
        r=db.get(Resource,'video-1')
        r.course_id='c'
        sid=str(uuid4())
        db.add(LearningSession(id=sid,user_id=uid,resource_id=r.id))
        db.flush()
        db.add(Event(event_id=str(uuid4()),session_id=sid,user_id=uid,resource_id=r.id,sequence=1,event_type='heartbeat',occurred_at=__import__('app.db',fromlist=['now']).now(),position_seconds=590,payload={'from_seconds':0,'to_seconds':590}))
        db.commit()
        sols=[q['answer'] for q in material(db,r)[1]]
    assert client.post('/academy',json={'kind':'enroll','target':'c'}).is_success
    assert client.get('/academy/certificate/c').status_code==403
    assert client.post('/academy',json={'kind':'quiz','target':'video-1','answers':[(v+1)%3 for v in sols]}).json()['score']==0
    assert client.get('/academy').json()['gaps']
    assert client.post('/academy',json={'kind':'quiz','target':'video-1','answers':sols}).json()['score']==100
    assert client.get('/academy/certificate/c').content.startswith(b'%PDF')
    data=client.get('/academy').json()
    assert data['courses']['c']['eligible'] and data['xp']==30 and not data['gaps']


def test_admin_tools(client):
    promote(client)
    uid=client.get('/me').json()['id']
    assert client.get('/studio').is_success
    for action in [dict(action='category',name='Tech'),dict(action='category',name='Web',parent='Tech'),dict(action='parameters',alpha=.7,beta=.3),dict(action='material',target='video-1',transcript='Les modèles permettent de classer plusieurs exemples. Chaque prédiction utilise les variables disponibles. La validation mesure les performances sur des observations indépendantes.')]:
        assert client.post('/studio',json=action).is_success
    assert client.get('/studio/material/video-1').is_success
    assert len(client.get('/academy/lesson/video-1?q=validation').json()['quiz'])==3
    assert client.get('/academy/lesson/video-1?q=validation').json()['answer']
    assert client.get('/studio/insights').is_success
    assert client.get('/studio/compare/'+uid).is_success
    assert client.get('/recommendations').json()['parameters']['alpha']==.7
    assert client.post('/studio',json={'action':'parameters','alpha':0,'beta':0}).status_code==422
    for ext,prefix in [('xlsx',b'PK'),('pdf',b'%PDF'),('csv',b'\xef\xbb\xbf')]:
        assert client.get('/studio/export/'+ext).content.startswith(prefix)


def test_discussion_and_privacy(client):
    promote(client)
    admin=client.headers['Authorization']
    user=client.post('/admin/learners',json={'email':'second@example.com','password':'abcdefghijklm'}).json()
    client.post('/academy',json=dict(kind='post',text='My question',target='video-1'))
    client.post('/academy',json=dict(kind='note',text='My private note',target='video-1'))
    client.headers['Authorization']='Bearer '+client.post('/auth/login',json={'email':user['email'],'password':'abcdefghijklm'}).json()['access_token']
    assert not client.get('/academy').json()['notes']
    parent=client.get('/academy/discuss/video-1').json()[0]['id']
    assert client.post('/academy',json=dict(kind='post',target='video-1',text='My answer',parent=parent)).is_success
    assert client.post('/academy',json=dict(kind='remove',target=parent)).status_code==403
    client.headers['Authorization']=admin
    assert client.get('/academy').json()['messages']
    assert client.post('/studio',json=dict(action='moderate',target=parent,on=True)).is_success
    assert len(client.get('/academy/discuss/video-1').json())==1
    assert client.post('/studio',json=dict(action='account',target=user['id'],email=user['email'],on=True)).is_success
    assert client.post('/auth/login',json={'email':user['email'],'password':'abcdefghijklm'}).status_code==401

