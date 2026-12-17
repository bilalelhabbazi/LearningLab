"""Jeu de données de DÉMONSTRATION (simulé) pour rendre l'évaluation significative.

Tout ce qui est créé ici est clairement identifiable :
- comptes `sim-XXX@simulation.local` avec users.simulated = true (connexion impossible) ;
- cours et ressources dont l'identifiant commence par `demo-`.
Les vidéos sont des médias libres de démonstration (Blender Foundation) : leur
contenu ne correspond pas aux titres pédagogiques, seules les métadonnées comptent.

Modèle de simulation (documenté dans docs/EVALUATION.md) : chaque participant
simulé a une préférence forte pour 1 ou 2 catégories ; chaque ressource a une
« qualité » propre. L'affinité = préférence × qualité + bruit décide du
comportement : visionnage complet, favori et bonne note ; visionnage partiel avec
retours en arrière (difficulté) ; ou abandon rapide et note basse.
"""
import os
import random
import secrets
import uuid
from datetime import timedelta

from fastapi import Depends, HTTPException
from pwdlib import PasswordHash
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, insert, select

from .db import AuthSession, Course, Event, Feedback, IngestionRecord, LearningSession, Resource, UiEvent, User, now

V = {
    'bunny': ('https://storage.googleapis.com/gtv-videos-bucket/sample/BigBuckBunny.mp4', 596.5),
    'dream': ('https://storage.googleapis.com/gtv-videos-bucket/sample/ElephantsDream.mp4', 653.8),
    'sintel': ('https://storage.googleapis.com/gtv-videos-bucket/sample/Sintel.mp4', 888.0),
    'tears': ('https://storage.googleapis.com/gtv-videos-bucket/sample/TearsOfSteel.mp4', 734.0),
}

COURSES = [
    ('demo-course-bigdata', 'Fondamentaux du Big Data', 'Stockage et traitement distribués de grands volumes de données.', 'Big Data', 'Débutant', [
        ('video', 'bunny', 'Introduction au Big Data et aux 5 V', 'Volume, vélocité, variété, véracité, valeur : pourquoi les outils classiques ne suffisent plus.', 'Big Data', ['big data', 'volume', 'introduction']),
        ('video', 'dream', 'Hadoop, HDFS et MapReduce', 'Système de fichiers distribué, découpage en blocs et modèle de calcul MapReduce.', 'Big Data', ['hadoop', 'hdfs', 'mapreduce', 'distribué']),
        ('video', 'sintel', 'Apache Spark et les RDD', 'Calcul distribué en mémoire, transformations paresseuses et DataFrames Spark.', 'Big Data', ['spark', 'rdd', 'dataframe', 'distribué']),
        ('video', 'tears', 'Bases NoSQL : clé-valeur, documents, colonnes', 'Choisir entre MongoDB, Cassandra et Redis selon le modèle d’accès.', 'Bases de données', ['nosql', 'mongodb', 'cassandra']),
        ('video', 'bunny', 'Pipelines de données et streaming avec Kafka', 'Ingestion en flux, partitions, consommateurs et traitement en temps réel.', 'Big Data', ['kafka', 'streaming', 'pipeline']),
    ]),
    ('demo-course-ml', 'Apprentissage automatique', 'Modèles supervisés, validation et optimisation.', 'Intelligence artificielle', 'Intermédiaire', [
        ('video', 'dream', 'Régression linéaire et descente de gradient', 'Fonction de coût, gradient et taux d’apprentissage.', 'Apprentissage automatique', ['régression', 'gradient', 'optimisation']),
        ('video', 'sintel', 'Arbres de décision et forêts aléatoires', 'Critère de Gini, sur-apprentissage et bagging avec scikit-learn.', 'Apprentissage automatique', ['arbres', 'random forest', 'scikit-learn']),
        ('video', 'tears', 'Validation croisée et choix des hyperparamètres', 'K-fold, grille de recherche et fuite de données.', 'Apprentissage automatique', ['validation croisée', 'hyperparamètres', 'évaluation']),
        ('file', 'https://arxiv.org/pdf/1412.6980', 'Article : Adam, une méthode d’optimisation stochastique', 'Article de référence (anglais) sur l’optimiseur Adam.', 'Apprentissage profond', ['adam', 'optimisation', 'réseaux de neurones']),
        ('file', 'https://arxiv.org/pdf/1512.03385', 'Article : réseaux résiduels profonds (ResNet)', 'Article de référence (anglais) sur les connexions résiduelles.', 'Apprentissage profond', ['resnet', 'vision', 'réseaux de neurones']),
    ]),
    ('demo-course-nlp', 'Traitement automatique du langage', 'Représenter le texte : de TF-IDF aux Transformers.', 'Intelligence artificielle', 'Avancé', [
        ('video', 'bunny', 'Représentation du texte : sac de mots et TF-IDF', 'Tokenisation, pondération TF-IDF et similarité cosinus.', 'Traitement du langage', ['tf-idf', 'cosinus', 'texte']),
        ('file', 'https://arxiv.org/pdf/1301.3781', 'Article : word2vec, représentations vectorielles des mots', 'Article de référence (anglais) sur les plongements lexicaux.', 'Traitement du langage', ['word2vec', 'embeddings', 'texte']),
        ('file', 'https://arxiv.org/pdf/1706.03762', 'Article : Attention Is All You Need (Transformers)', 'Article fondateur (anglais) de l’architecture Transformer.', 'Traitement du langage', ['transformer', 'attention', 'deep learning']),
        ('file', 'https://arxiv.org/pdf/1908.10084', 'Article : Sentence-BERT, plongements de phrases', 'Article (anglais) à l’origine des embeddings sémantiques utilisés dans la plateforme.', 'Traitement du langage', ['embeddings', 'bert', 'similarité sémantique']),
        ('video', 'dream', 'Embeddings sémantiques et recherche par similarité', 'Encoder des phrases, index vectoriel et recherche des plus proches voisins.', 'Traitement du langage', ['embeddings', 'similarité sémantique', 'recherche']),
    ]),
    ('demo-course-recsys', 'Systèmes de recommandation', 'Contenu, filtrage collaboratif, hybridation et évaluation.', 'Recommandation', 'Intermédiaire', [
        ('video', 'sintel', 'Recommandation basée sur le contenu', 'Profil utilisateur, TF-IDF et similarité cosinus entre ressources.', 'Recommandation', ['recommandation', 'contenu', 'tf-idf']),
        ('video', 'tears', 'Filtrage collaboratif utilisateur et item', 'Matrice d’interactions, voisinage et similarité entre items.', 'Recommandation', ['recommandation', 'collaboratif', 'matrice']),
        ('file', 'https://arxiv.org/pdf/1708.05031', 'Article : Neural Collaborative Filtering', 'Article (anglais) sur le filtrage collaboratif neuronal.', 'Recommandation', ['collaboratif', 'réseaux de neurones', 'recommandation']),
        ('video', 'bunny', 'Évaluer un recommandeur : Precision@K, NDCG', 'Découpage temporel, métriques de classement, couverture et diversité.', 'Recommandation', ['évaluation', 'ndcg', 'precision']),
        ('video', 'dream', 'Démarrage à froid et systèmes hybrides', 'Popularité, intérêts déclarés et bascule progressive vers l’hybride.', 'Recommandation', ['démarrage à froid', 'hybride', 'popularité']),
    ]),
    ('demo-course-stats', 'Statistiques pour la data science', 'Décrire, modéliser et tester.', 'Statistiques', 'Débutant', [
        ('video', 'sintel', 'Statistiques descriptives', 'Moyenne, médiane, variance, quantiles et boîtes à moustaches.', 'Statistiques', ['statistiques', 'descriptives', 'variance']),
        ('video', 'tears', 'Probabilités et lois usuelles', 'Loi normale, binomiale, de Poisson et théorème central limite.', 'Statistiques', ['probabilités', 'loi normale']),
        ('video', 'bunny', 'Tests d’hypothèses et p-valeurs', 'Test t, khi-deux, risque de première espèce.', 'Statistiques', ['tests', 'p-valeur', 'hypothèses']),
        ('video', 'dream', 'Corrélation et régression avec pandas', 'Coefficient de Pearson, régression et analyse des résidus avec pandas.', 'Statistiques', ['corrélation', 'pandas', 'régression']),
    ]),
    ('demo-course-viz', 'Visualisation de données', 'Graphiques lisibles et tableaux de bord.', 'Visualisation', 'Débutant', [
        ('video', 'sintel', 'Choisir le bon graphique', 'Barres, lignes, nuages de points et cartes de chaleur selon la question.', 'Visualisation', ['graphiques', 'visualisation']),
        ('video', 'tears', 'Concevoir un tableau de bord', 'Indicateurs clés, hiérarchie visuelle et filtres.', 'Visualisation', ['dashboard', 'indicateurs', 'visualisation']),
        ('video', 'bunny', 'Couleurs et accessibilité des graphiques', 'Palettes séquentielles, divergentes et daltonisme.', 'Visualisation', ['couleurs', 'accessibilité']),
    ]),
]


def ensure_catalogue(db):
    for course_id, title, description, category, level, items in COURSES:
        if not db.get(Course, course_id):
            db.add(Course(id=course_id, title=title, description=description, category=category, level=level, archived=False))
        db.flush()
        for n, (kind, media, rtitle, rdescription, topic, tags) in enumerate(items, 1):
            rid = f'{course_id.replace("demo-course-", "demo-")}-{n}'
            if db.get(Resource, rid):
                continue
            url, duration = V[media] if kind == 'video' else (media, 0)
            db.add(Resource(id=rid, title=rtitle, description=rdescription + ' (ressource de démonstration)', topic=topic, level=level, kind=kind, duration=duration, url=url, tags=tags, course_id=course_id, archived=False))
    db.flush()


def remove(db):
    ids = list(db.scalars(select(User.id).where(User.simulated.is_(True))))
    if ids:
        for model in (Event, Feedback, IngestionRecord, UiEvent, LearningSession, AuthSession):
            db.execute(delete(model).where(model.user_id.in_(ids)))
        db.execute(delete(User).where(User.id.in_(ids)))
    db.commit()
    return len(ids)


def generate(db, users=60, seed=42, days=60):
    remove(db)
    if os.getenv("YOUTUBE_CATALOG") != "1":
        ensure_catalogue(db)
    rng = random.Random(seed)
    resources = [r for r in db.scalars(select(Resource).where(Resource.archived.is_(False))) if r.url or r.object_key]
    categories = dict(db.execute(select(Course.id, Course.category)).all())
    category_of = {r.id: categories.get(r.course_id) or r.topic for r in resources}
    all_categories = sorted(set(category_of.values()))
    quality = {r.id: rng.uniform(.45, 1) for r in resources}
    unusable = PasswordHash.recommended().hash(secrets.token_urlsafe(32))
    end = now()
    rows = {'users': [], 'sessions': [], 'events': [], 'feedback': [], 'ui': []}
    for n in range(1, users + 1):
        user_id = str(uuid.uuid4())
        liked = rng.sample(all_categories, k=min(len(all_categories), rng.choice((1, 2, 2))))
        preference = {c: .15 for c in all_categories}
        for rank, c in enumerate(liked):
            preference[c] = 1.0 if rank == 0 else .7
        tags = sorted({t for r in resources if category_of[r.id] in liked for t in r.tags})
        declared = rng.sample(tags, k=min(3, len(tags))) if tags and rng.random() < .6 else []
        rows['users'].append({'id': user_id, 'email': f'sim-{n:03d}@simulation.local', 'password_hash': unusable, 'interests': declared, 'role': 'learner', 'simulated': True})
        count = rng.choice((1, 2, 3, 4, 5, 6, 8, 10, 12, 14))
        if os.getenv("YOUTUBE_CATALOG") == "1":
            count = rng.randint(10, 24)
            preference = {k: (v if k in liked else .01) for k,v in preference.items()}
        weights = [preference[category_of[r.id]] * quality[r.id] + (.003 if os.getenv("YOUTUBE_CATALOG") == "1" else .05) for r in resources]
        chosen = []
        pool = list(zip(resources, weights))
        while pool and len(chosen) < count:
            pick = rng.choices(range(len(pool)), weights=[w for _, w in pool])[0]
            chosen.append(pool.pop(pick)[0])
        start = end - timedelta(days=rng.uniform(5, days))
        times = sorted(start + timedelta(seconds=rng.uniform(0, (end - start).total_seconds() - 3600)) for _ in chosen)
        for resource, t in zip(chosen, times):
            affinity = preference[category_of[resource.id]] * quality[resource.id] + rng.gauss(0, .12)
            session_id = str(uuid.uuid4())
            rows['sessions'].append({'id': session_id, 'user_id': user_id, 'resource_id': resource.id, 'created_at': t})
            context = rng.choice(('catalogue', 'catalogue', 'recommendations', 'course'))
            rows['ui'].append({'id': str(uuid.uuid4()), 'user_id': user_id, 'resource_id': resource.id, 'event_type': 'click', 'context': context, 'request_id': None, 'algorithm': 'hybrid' if context == 'recommendations' else None, 'rank': rng.randint(1, 6) if context == 'recommendations' else None, 'created_at': t - timedelta(seconds=2)})
            sequence = 0
            clock = t

            def emit(kind, position, payload=None, advance=1.0):
                nonlocal sequence, clock
                sequence += 1
                clock += timedelta(seconds=advance)
                rows['events'].append({'event_id': str(uuid.uuid4()), 'user_id': user_id, 'resource_id': resource.id, 'session_id': session_id, 'sequence': sequence, 'event_type': kind, 'occurred_at': clock, 'received_at': clock, 'position_seconds': position, 'payload': payload or {}})

            def watch(a, b):
                position = a
                while position < b - .01:
                    step = min(60.0, b - position)
                    emit('heartbeat', position + step, {'from_seconds': round(position, 2), 'to_seconds': round(position + step, 2)}, step)
                    position += step

            favorite, rating = False, None
            if resource.kind == 'video':
                d = resource.duration
                if affinity > .6:
                    cover = rng.uniform(.88, 1)
                    favorite = rng.random() < .5
                    rating = rng.choice((4, 5, 5)) if rng.random() < .65 else None
                elif affinity > .35:
                    cover = rng.uniform(.35, .85)
                    rating = rng.choice((3, 3, 4)) if rng.random() < .35 else None
                else:
                    cover = rng.uniform(.02, .09)
                    rating = rng.choice((1, 2)) if rng.random() < .35 else None
                emit('play', 0)
                emit('playing', 0)
                stop = cover * d
                pauses = rng.randint(0, 3)
                cuts = sorted(rng.uniform(0, stop) for _ in range(pauses))
                position = 0
                for cut in cuts:
                    watch(position, cut)
                    emit('pause', cut, advance=rng.uniform(2, 60))
                    emit('play', cut)
                    position = cut
                watch(position, stop)
                struggling = .35 < affinity <= .6 and rng.random() < .5
                if (affinity > .6 and rng.random() < .3) or struggling:
                    for _ in range(rng.randint(1, 3) if struggling else 1):
                        back = max(0, stop - rng.uniform(20, 90))
                        emit('seek', back, {'from_seconds': round(stop, 2), 'to_seconds': round(back, 2), 'reason': 'user'})
                        watch(back, stop)
                if cover >= .98:
                    emit('ended', d)
                else:
                    emit('pause', stop)
            else:
                emit('document_open', 0)
                if affinity > .6:
                    favorite = rng.random() < .4
                    rating = rng.choice((4, 5)) if rng.random() < .6 else None
                elif affinity < .35:
                    rating = rng.choice((1, 2, 3)) if rng.random() < .3 else None
            if favorite or rating is not None:
                rows['feedback'].append({'user_id': user_id, 'resource_id': resource.id, 'useful': None, 'favorite': favorite, 'rating': rating, 'updated_at': clock + timedelta(seconds=5)})
        for _ in range(rng.randint(0, 6)):
            r = rng.choice(resources)
            rows['ui'].append({'id': str(uuid.uuid4()), 'user_id': user_id, 'resource_id': r.id, 'event_type': 'impression', 'context': 'recommendations', 'request_id': None, 'algorithm': 'hybrid', 'rank': rng.randint(1, 6), 'created_at': end - timedelta(days=rng.uniform(0, days))})
    for table, model in (('users', User), ('sessions', LearningSession), ('events', Event), ('feedback', Feedback), ('ui', UiEvent)):
        for chunk in range(0, len(rows[table]), 2000):
            db.execute(insert(model), rows[table][chunk:chunk + 2000])
    db.commit()
    return {'users': len(rows['users']), 'sessions': len(rows['sessions']), 'events': len(rows['events']), 'feedback': len(rows['feedback']), 'ui_events': len(rows['ui']), 'seed': seed}


def auto_generate(db):
    """Au démarrage : crée le jeu simulé si DEMO_DATASET=true et qu'il n'existe pas encore."""
    if os.getenv('DEMO_DATASET', 'false').lower() not in ('1', 'true', 'yes'):
        return None
    if db.scalar(select(User.id).where(User.simulated.is_(True)).limit(1)):
        return None
    return generate(db, users=int(os.getenv('DEMO_DATASET_USERS', '60')), seed=int(os.getenv('DEMO_DATASET_SEED', '42')))


class DemoInput(BaseModel):
    users: int = Field(default=60, ge=5, le=300)
    seed: int = Field(default=42, ge=0, le=10 ** 6)


def install_demo(app, db_session, current_user):
    from .live import real_only
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Accès administrateur requis')
        return user

    @app.get('/admin/demo-data')
    def status(user=Depends(admin), db=Depends(db_session)):
        ids = list(db.scalars(select(User.id).where(User.simulated.is_(True))))
        events = db.scalar(select(func.count()).select_from(Event).where(Event.user_id.in_(ids))) if ids else 0
        return {'real_only': real_only(), 'simulated_users': len(ids), 'simulated_events': events, 'demo_resources': db.scalar(select(func.count()).select_from(Resource).where(Resource.archived.is_(False), (Resource.url != '') | Resource.object_key.is_not(None))) if os.getenv('YOUTUBE_CATALOG') == '1' else len(list(db.scalars(select(Resource.id).where(Resource.id.like('demo-%')))))}

    @app.post('/admin/demo-data')
    def create(data: DemoInput, user=Depends(admin), db=Depends(db_session)):
        if real_only():
            raise HTTPException(409,'Simulation désactivée en mode réel')
        return generate(db, data.users, data.seed)

    @app.delete('/admin/demo-data')
    def clear(user=Depends(admin), db=Depends(db_session)):
        if real_only():
            raise HTTPException(409,'Simulation isolée en mode réel')
        return {'removed_users': remove(db)}
