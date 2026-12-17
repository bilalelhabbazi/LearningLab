"""Lot 10 : évaluation hors ligne et comparaison des algorithmes.

Protocole (reproductible, documenté dans docs/EVALUATION.md) :
1. Score d'intérêt r(u, i) pour chaque couple observé (interest.py).
   Une ressource est « pertinente » pour u si r(u, i) ≥ 0,3.
2. Découpage temporel par utilisateur : les ~30 % de ressources pertinentes les
   plus récentes (au moins 1) forment le test ; l'entraînement de u ne garde que
   ses interactions antérieures au premier élément de test.
   Les utilisateurs ayant moins de 2 ressources pertinentes sont exclus.
3. Chaque algorithme classe les ressources que u n'a pas vues pendant
   l'entraînement ; on retient les K premières.
4. Métriques : Precision@K, Recall@K, NDCG@K (pertinence binaire), couverture du
   catalogue, diversité intra-liste (1 − cosinus TF-IDF moyen entre paires).
"""
import math
import random
import uuid
from collections import defaultdict
from time import perf_counter

import numpy as np
import pandas as pd
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from .db import Course, EvaluationRun, Resource, User
from .recommenders.base import document
from .recommenders.interest import RELEVANCE_THRESHOLD, interest
from .recommenders.registry import REGISTRY
from .recommenders.service import recommend
from .recommenders.text_features import lexical_index
from .signals import InteractionData, collect

ALGORITHMS = ['random', 'popular', 'tfidf', 'tfidf_profile', 'interactions', 'hybrid']
LABELS = {'random': 'Aléatoire (référence)', 'popular': 'Popularité', 'tfidf': 'TF-IDF intérêts déclarés', 'tfidf_profile': 'Algo 1 · TF-IDF profil historique', 'interactions': 'Algo 2 · Interactions', 'hybrid': 'Algo 3 · Hybride'}
SEGMENTS = [('cold', 'Démarrage à froid (0–2 ressources appréciées)', 0, 2), ('warm', 'Historique moyen (3–5)', 3, 5), ('rich', 'Historique riche (6+)', 6, 10 ** 9)]


class EvaluationInput(BaseModel):
    k: int = Field(default=5, ge=1, le=20)
    alpha: float = Field(default=.5, ge=0, le=1)
    beta: float = Field(default=.5, ge=0, le=1)
    warmup: float = Field(default=5, ge=1, le=50)
    holdout: float = Field(default=.3, gt=0, lt=1)
    seed: int = Field(default=42, ge=0, le=10 ** 6)


def precision_recall_ndcg(ranked, relevant, k):
    hits = [1 if item in relevant else 0 for item in ranked[:k]]
    dcg = sum(h / math.log2(i + 2) for i, h in enumerate(hits))
    idcg = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return sum(hits) / k, sum(hits) / len(relevant) if relevant else 0, dcg / idcg if idcg else 0


def split(signals, holdout):
    by_user = defaultdict(dict)
    for (u, r), s in signals.items():
        by_user[u][r] = s
    training, tests = {}, {}
    for u, rows in by_user.items():
        relevant = sorted((r for r, s in rows.items() if interest(s)[0] >= RELEVANCE_THRESHOLD), key=lambda r: (rows[r].last_at is None, rows[r].last_at, r))
        if len(relevant) < 2:
            for r, s in rows.items():
                training[(u, r)] = s
            continue
        size = max(1, round(holdout * len(relevant)))
        test = relevant[-size:]
        cutoff = min(rows[r].last_at for r in test if rows[r].last_at) if any(rows[r].last_at for r in test) else None
        tests[u] = set(test)
        for r, s in rows.items():
            if r in tests[u]:
                continue
            if cutoff is not None and s.last_at is not None and s.last_at >= cutoff:
                continue
            training[(u, r)] = s
    return training, tests


def run_evaluation(db, params: EvaluationInput):
    started = perf_counter()
    categories = dict(db.execute(select(Course.id, Course.category)).all())
    archived = set(db.scalars(select(Course.id).where(Course.archived.is_(True))))
    resources = [r for r in db.scalars(select(Resource).where(Resource.archived.is_(False))) if (r.url or r.object_key) and r.course_id not in archived]
    for r in resources:
        r.category = categories.get(r.course_id, '')
    resources.sort(key=lambda r: r.id)
    ids = [r.id for r in resources]
    index = {r: i for i, r in enumerate(ids)}
    signals = {key: s for key, s in collect(db).items() if key[1] in index}
    training, tests = split(signals, params.holdout)
    data = InteractionData(training, ids)
    popularity = defaultdict(int)
    for (u, r) in training:
        popularity[r] += 1
    interests = dict(db.execute(select(User.id, User.interests)).all())
    _, matrix = lexical_index(tuple(document(r) for r in resources))
    similarity = (matrix @ matrix.T).toarray() if matrix is not None else np.zeros((len(ids), len(ids)))
    seen = defaultdict(set)
    for (u, r) in training:
        seen[u].add(r)
    rng = random.Random(params.seed)
    k = params.k
    algo_params = {'hybrid': {'alpha': params.alpha, 'beta': params.beta, 'warmup': params.warmup}}

    def ranking(algorithm, user, extra=None):
        if algorithm == 'random':
            candidates = [r for r in ids if r not in seen[user]]
            rng.shuffle(candidates)
            return candidates[:k]
        result = recommend(algorithm, resources, interests.get(user) or [], popularity, len(resources), {**algo_params.get(algorithm, {}), **(extra or {})}, history=data, user_id=user)
        return [r.id for r, _ in result['ranked'] if r.id not in seen[user]][:k]

    def history(user):
        return sum(1 for r in seen[user] if interest(training[(user, r)])[0] > 0)

    def measure(algorithm, extra=None):
        totals = defaultdict(list)
        by_segment = defaultdict(lambda: defaultdict(list))
        recommended = set()
        diversity = []
        for user, relevant in sorted(tests.items()):
            ranked = ranking(algorithm, user, extra)
            recommended.update(ranked)
            p, r, n = precision_recall_ndcg(ranked, relevant, k)
            totals['precision'].append(p)
            totals['recall'].append(r)
            totals['ndcg'].append(n)
            if len(ranked) > 1:
                rows = [index[i] for i in ranked]
                pairs = [(a, b) for x, a in enumerate(rows) for b in rows[x + 1:]]
                diversity.append(1 - sum(similarity[a, b] for a, b in pairs) / len(pairs))
            h = history(user)
            segment = next(s[0] for s in SEGMENTS if s[2] <= h <= s[3])
            for key, value in (('precision', p), ('recall', r), ('ndcg', n)):
                by_segment[segment][key].append(value)
        mean = lambda values: round(float(np.mean(values)), 4) if values else 0
        # Chaque participant contribue une fois à la moyenne de chaque métrique.
        frame = pd.DataFrame(totals, columns=['precision', 'recall', 'ndcg'], dtype=float)
        return {
            **frame.mean().fillna(0).round(4).to_dict(),
            'coverage': round(len(recommended) / len(ids), 4) if ids else 0, 'diversity': mean(diversity),
            'segments': {s: {'users': len(v['ndcg']), **{m: mean(v[m]) for m in ('precision', 'recall', 'ndcg')}} for s, v in by_segment.items()},
        }

    results = []
    for algorithm in ALGORITHMS:
        t = perf_counter()
        row = measure(algorithm)
        results.append({'algorithm': algorithm, 'label': LABELS[algorithm], 'family': REGISTRY[algorithm]['family'] if algorithm in REGISTRY else 'baselines', 'elapsed_ms': round((perf_counter() - t) * 1000, 1), **row})
    sensitivity = []
    for alpha in (0, .25, .5, .75, 1):
        row = measure('hybrid', {'alpha': alpha, 'beta': round(1 - alpha, 2)})
        sensitivity.append({'alpha': alpha, 'beta': round(1 - alpha, 2), 'precision': row['precision'], 'recall': row['recall'], 'ndcg': row['ndcg']})
    simulated = db.scalar(select(User.id).where(User.simulated.is_(True)).limit(1)) is not None
    return {
        'k': k, 'parameters': params.model_dump(), 'elapsed_ms': round((perf_counter() - started) * 1000, 1),
        'dataset': {'users_evaluated': len(tests), 'users_total': len({u for u, _ in signals}), 'resources': len(ids), 'interactions': len(signals), 'test_items': sum(len(v) for v in tests.values()), 'relevance_threshold': RELEVANCE_THRESHOLD, 'contains_simulated_data': simulated, 'density': round(len(signals) / max(1, len({u for u, _ in signals}) * len(ids)), 4)},
        'segments': [{'id': s[0], 'label': s[1]} for s in SEGMENTS],
        'results': results, 'sensitivity': sensitivity,
        'limitations': [
            'Les autres participants conservent leurs interactions postérieures : légère fuite temporelle, acceptable pour comparer les méthodes entre elles.',
            'Avec des données simulées, les écarts reflètent les hypothèses du simulateur (préférences par catégorie), pas une qualité pédagogique réelle.',
            'Peu d’utilisateurs : les différences de quelques points ne sont pas statistiquement significatives.',
            'Les ressources jamais exposées ne peuvent pas être jugées pertinentes : biais en faveur des contenus populaires.',
        ],
    }


def install_evaluation(app, db_session, current_user):
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Accès administrateur requis')
        return user

    @app.post('/admin/evaluation')
    def evaluate(data: EvaluationInput, user=Depends(admin), db=Depends(db_session)):
        result = run_evaluation(db, data)
        run = EvaluationRun(id=str(uuid.uuid4()), k=data.k, parameters=data.model_dump(), results=result)
        db.add(run)
        db.commit()
        return {'id': run.id, 'created_at': run.created_at.isoformat(), **result}

    @app.get('/admin/evaluation/runs')
    def runs(user=Depends(admin), db=Depends(db_session)):
        rows = list(db.scalars(select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(20)))
        return [{'id': r.id, 'created_at': r.created_at.isoformat(), 'k': r.k, 'parameters': r.parameters, 'best_ndcg': max((x['ndcg'] for x in r.results.get('results', [])), default=0)} for r in rows]

    @app.get('/admin/evaluation/runs/{id_}')
    def run_detail(id_: str, user=Depends(admin), db=Depends(db_session)):
        row = db.get(EvaluationRun, id_)
        if not row:
            raise HTTPException(404, 'Évaluation introuvable')
        return {'id': row.id, 'created_at': row.created_at.isoformat(), **row.results}
