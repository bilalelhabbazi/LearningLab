"""Algorithme 1 : TF-IDF + cosinus avec un profil construit depuis l'historique.

profil(u) = w_d × TF-IDF(intérêts déclarés)
          + Σ_{i : intérêt(u,i) > 0} intérêt(u,i) × TF-IDF(i)
          − γ × Σ_{i : intérêt(u,i) < 0} |intérêt(u,i)| × TF-IDF(i)      (Rocchio)
score(u, i) = cosinus(profil(u), TF-IDF(i))
"""
import numpy as np

from .base import Ranking
from .popular import Popular
from .ranking import history_size, rank_unseen_first
from .text_features import lexical_features, lexical_index


def profile_scores(context, parameters):
    vectorizer, matrix = lexical_index(context.documents)
    if vectorizer is None:
        return np.zeros(len(context.ids))
    weights = np.asarray(context.user_scores or (0.0,) * len(context.ids), dtype=float)
    weights = np.where(weights > 0, weights, parameters['negative_weight'] * weights)
    profile = np.asarray(matrix.T @ weights).ravel()
    if context.profile.strip():
        profile = profile + parameters['declared_weight'] * vectorizer.transform([context.profile]).toarray().ravel()
    norm = np.linalg.norm(profile)
    if norm <= 1e-12:
        return np.zeros(len(context.ids))
    return np.asarray(matrix @ (profile / norm)).ravel()


class ContentProfile:
    def rank(self, context, limit, parameters):
        scores = profile_scores(context, parameters)
        if max(scores, default=0) <= 0:
            return Popular().rank(context, limit, parameters)
        order = rank_unseen_first(context, scores, limit)
        consumed = context.consumed or (False,) * len(context.ids)
        n = history_size(context)
        reason = f'Profil TF-IDF construit depuis {n} ressource(s) appréciée(s)' + (' et vos centres d’intérêt' if context.profile.strip() else '') if n else 'Profil TF-IDF construit depuis vos centres d’intérêt (pas encore d’historique)'
        return Ranking(order, [float(scores[i]) for i in order], 'tfidf_profile', reason, {'history_items': n, 'already_consumed': [bool(consumed[i]) for i in order]})
