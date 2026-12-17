"""Algorithme 2 : recommandation par interactions (filtrage collaboratif item-item).

1. Score d'intérêt r(u, i) ∈ [−1, 1] par utilisateur et ressource (interest.py).
2. Similarité entre ressources : cosinus des colonnes de max(R, 0), avec
   rétrécissement n_communs / (n_communs + s) pour ne pas sur-croire 1 ou 2 avis.
3. score(u, i) = Σ_j sim(i, j) × r(u, j) / Σ_j |sim(i, j)|          (j avec r(u, j) ≠ 0)
             + w_own × r(u, i)                                      (reprendre une ressource commencée)
             + w_prior × intérêt moyen positif de i chez les autres  (départage)
"""
import numpy as np

from .base import Ranking
from .popular import Popular
from .ranking import history_size, rank_unseen_first


def item_similarity(matrix, shrink):
    positive = np.clip(matrix, 0, None)
    norms = np.linalg.norm(positive, axis=0)
    norms[norms == 0] = 1
    similarity = (positive.T @ positive) / np.outer(norms, norms)
    support = (positive > 0).astype(float)
    common = support.T @ support
    similarity *= common / (common + shrink)
    np.fill_diagonal(similarity, 0)
    return similarity


def interaction_scores(context, parameters):
    n = len(context.ids)
    user = np.asarray(context.user_scores or (0.0,) * n, dtype=float)
    matrix = context.interactions if context.interactions is not None and len(context.interactions) else np.zeros((0, n))
    if not np.any(user):
        return np.zeros(n), np.zeros(n)
    # Only compute columns for items in the current profile, not the entire square matrix.
    active = user != 0
    positive = np.clip(matrix, 0, None)
    norms = np.linalg.norm(positive, axis=0)
    norms[norms == 0] = 1
    similarity = (positive.T @ positive[:, active]) / np.outer(norms, norms[active])
    support = (positive > 0).astype(float)
    common = support.T @ support[:, active]
    similarity *= common / (common + parameters['shrink'])
    similarity[np.flatnonzero(active), np.arange(active.sum())] = 0
    numerator = similarity @ user[active]
    denominator = np.abs(similarity).sum(axis=1)
    neighbours = np.divide(numerator, denominator, out=np.zeros(n), where=denominator > 1e-12)
    positive = np.clip(matrix, 0, None)
    counts = (positive > 0).sum(axis=0) if len(matrix) else np.zeros(n)
    prior = np.divide(positive.sum(axis=0), counts, out=np.zeros(n), where=counts > 0) if len(matrix) else np.zeros(n)
    scores = neighbours + parameters['own_weight'] * user + parameters['prior_weight'] * prior
    return scores, neighbours


class Interactions:
    def rank(self, context, limit, parameters):
        scores, neighbours = interaction_scores(context, parameters)
        if not any(context.user_scores or ()):
            return Popular().rank(context, limit, parameters)
        order = rank_unseen_first(context, scores, limit)
        consumed = context.consumed or (False,) * len(context.ids)
        return Ranking(order, [float(scores[i]) for i in order], 'interactions', f'Ressources appréciées par les participants qui ont aimé les mêmes contenus que vous ({history_size(context)} ressource(s) dans votre historique)', {'neighbour_scores': [round(float(neighbours[i]), 4) for i in order], 'already_consumed': [bool(consumed[i]) for i in order]})
