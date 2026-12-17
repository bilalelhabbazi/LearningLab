"""Agrégation des interactions brutes en signaux par (utilisateur, ressource).

Lecture en colonnes (pas d'objets ORM) pour rester rapide avec des dizaines de
milliers d'événements. Résultat mis en cache tant que les tables ne changent pas.
"""
import math
import threading
from collections import defaultdict
from datetime import timezone

import numpy as np
from sqlalchemy import func, select

from .db import Event, Feedback, LearningSession, Resource, UiEvent, User
from .metrics import coverage
from .recommenders.interest import Signals, consumed, interest

_cache = {}
_lock = threading.Lock()


def _aware(value):
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def fingerprint(db):
    from .live import real_only
    parts = [real_only()]
    for model, column in ((Event, Event.received_at), (Feedback, Feedback.updated_at), (UiEvent, UiEvent.created_at)):
        count, latest = db.execute(select(func.count(), func.max(column)).select_from(model)).one()
        parts.append((count, str(latest)))
    parts.append(db.scalar(select(func.count()).select_from(LearningSession)))
    parts.append(tuple(db.execute(select(Resource.id, Resource.duration, Resource.kind).order_by(Resource.id)).all()))
    return tuple(parts)


def collect(db, until=None, since=None, simulated=None):
    """dict[(user_id, resource_id)] -> Signals. `until`/`since` bornent le temps (évaluation, tableau de bord)."""
    resources = {r.id: (r.kind, r.duration) for r in db.execute(select(Resource.id, Resource.kind, Resource.duration))}
    signals = {}
    members = select(User.id).where(User.simulated.is_(simulated)) if simulated is not None else None

    def get(user, resource):
        key = (user, resource)
        if key not in signals:
            kind, duration = resources.get(resource, ('video', 0))
            signals[key] = Signals(kind=kind, duration=duration or 0)
        return signals[key]

    def touch(s, when):
        when = _aware(when)
        if when and (s.last_at is None or when > s.last_at):
            s.last_at = when

    query = select(Event.user_id, Event.resource_id, Event.event_type, Event.payload, Event.received_at)
    if members is not None:
        query = query.where(Event.user_id.in_(members))
    if until is not None:
        query = query.where(Event.received_at <= until)
    if since is not None:
        query = query.where(Event.received_at >= since)
    for user, resource, kind, payload, received in db.execute(query):
        s = get(user, resource)
        touch(s, received)
        payload = payload or {}
        if kind == 'heartbeat':
            a, b = payload.get('from_seconds'), payload.get('to_seconds')
            if all(type(v) in (int, float) and math.isfinite(v) for v in (a, b)) and 0 <= a < b:
                s.intervals.append((a, b))
        elif kind == 'pause':
            s.pauses += 1
        elif kind == 'seek' and payload.get('reason') != 'resume' and payload.get('to_seconds', 0) < payload.get('from_seconds', 0):
            s.backward_seeks += 1
        elif kind in ('resource_download', 'document_open'):
            s.document_opens += 1
    query = select(LearningSession.user_id, LearningSession.resource_id, LearningSession.created_at)
    if members is not None:
        query = query.where(LearningSession.user_id.in_(members))
    if until is not None:
        query = query.where(LearningSession.created_at <= until)
    if since is not None:
        query = query.where(LearningSession.created_at >= since)
    for user, resource, created in db.execute(query):
        s = get(user, resource)
        s.opens += 1
        touch(s, created)
    query = select(UiEvent.user_id, UiEvent.resource_id, UiEvent.created_at).where(UiEvent.event_type == 'click')
    if members is not None:
        query = query.where(UiEvent.user_id.in_(members))
    if until is not None:
        query = query.where(UiEvent.created_at <= until)
    if since is not None:
        query = query.where(UiEvent.created_at >= since)
    for user, resource, created in db.execute(query):
        s = get(user, resource)
        s.clicks += 1
        touch(s, created)
    query = select(Feedback.user_id, Feedback.resource_id, Feedback.favorite, Feedback.rating, Feedback.updated_at)
    if members is not None:
        query = query.where(Feedback.user_id.in_(members))
    if until is not None:
        query = query.where(Feedback.updated_at <= until)
    if since is not None:
        query = query.where(Feedback.updated_at >= since)
    for user, resource, favorite, rating, updated in db.execute(query):
        if not favorite and rating is None:
            continue
        s = get(user, resource)
        s.favorite, s.rating = bool(favorite), rating
        touch(s, updated)
    for s in signals.values():
        if s.kind == 'video' and s.duration:
            c = coverage(s.intervals, s.duration)
            s.coverage = c['coverage']
            s.played_seconds = sum(max(0, min(b, s.duration) - max(a, 0)) for a, b in s.intervals)
            s.replayed_seconds = max(0, s.played_seconds - c['covered_seconds'])
    return signals


class InteractionData:
    """Matrice utilisateurs × ressources des scores d'intérêt."""

    def __init__(self, signals, resource_ids=None):
        self.signals = signals
        self.users = sorted({u for u, _ in signals})
        self.user_index = {u: i for i, u in enumerate(self.users)}
        self.resource_ids = sorted(resource_ids if resource_ids is not None else {r for _, r in signals})
        self.resource_index = {r: j for j, r in enumerate(self.resource_ids)}
        self.matrix = np.zeros((len(self.users), len(self.resource_ids)))
        self.consumed = np.zeros_like(self.matrix, dtype=bool)
        self.breakdown = {}
        for (u, r), s in signals.items():
            if r not in self.resource_index:
                continue
            score, parts = interest(s)
            i, j = self.user_index[u], self.resource_index[r]
            self.matrix[i, j] = score
            self.consumed[i, j] = consumed(s)
            self.breakdown[(u, r)] = parts

    def row(self, user_id, ids):
        """Scores et consommation de `user_id`, alignés sur la liste `ids`."""
        i = self.user_index.get(user_id)
        scores = np.zeros(len(ids))
        seen = np.zeros(len(ids), dtype=bool)
        if i is not None:
            for k, r in enumerate(ids):
                j = self.resource_index.get(r)
                if j is not None:
                    scores[k], seen[k] = self.matrix[i, j], self.consumed[i, j]
        return scores, seen

    def aligned(self, ids):
        """Matrice (utilisateurs × ids) pour les algorithmes collaboratifs."""
        out = np.zeros((len(self.users), len(ids)))
        for k, r in enumerate(ids):
            j = self.resource_index.get(r)
            if j is not None:
                out[:, k] = self.matrix[:, j]
        return out


_simulation = {}


def interaction_data(db):
    # The simulated corpus is constant between generations/purges. Real learners
    # should not pay the cost of decoding every simulated interval on each click.
    key = (db.get_bind(), fingerprint(db))
    with _lock:
        if key in _cache:
            return _cache[key]
        sims = tuple(db.scalars(select(User.id).where(User.simulated.is_(True)).order_by(User.id)))
        if sims:
            counts = tuple(db.scalar(select(func.count()).select_from(m).where(m.user_id.in_(sims)))
                           for m in (Event, LearningSession, Feedback, UiEvent))
            sim_key = (db.get_bind(), sims, counts, key[1][-1])
            if sim_key not in _simulation:
                _simulation.clear()
                _simulation[sim_key] = collect(db, simulated=True)
            signals = {**_simulation[sim_key], **collect(db, simulated=False)}
        else:
            signals = collect(db)
        data = InteractionData(signals)
        _cache.clear()
        _cache[key] = data
        return data
