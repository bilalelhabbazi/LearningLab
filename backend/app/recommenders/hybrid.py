"""Algorithme 3 : hybride contenu + interactions avec repli progressif.

personnel(i) = (α × contenu_norm(i) + β × interactions_norm(i)) / (α + β)
démarrage(i) = ½ popularité_norm(i) + ½ TF-IDF(intérêts déclarés)_norm(i)   (popularité seule sans intérêts)
confiance    = min(1, n / N)     n = ressources avec un intérêt positif, N = seuil de « préchauffage »
score(i)     = (1 − confiance) × démarrage(i) + confiance × personnel(i)

Les scores sont normalisés min-max sur le catalogue candidat pour être additionnables.
"""
import numpy as np

from .base import Ranking
from .collaborative import interaction_scores
from .content_profile import profile_scores
from .ranking import history_size, minmax, rank_unseen_first
from .text_features import lexical_features


class Hybrid:
    def rank(self, context, limit, parameters):
        alpha, beta, warmup = parameters['alpha'], parameters['beta'], parameters['warmup']
        n = history_size(context)
        confidence = min(1.0, n / warmup) if warmup else 1.0
        popularity = minmax(context.popularity)
        declared = minmax(lexical_features(context)[0]) if context.profile.strip() else None
        cold = popularity if declared is None or not declared.any() else .5 * popularity + .5 * declared
        content = minmax(profile_scores(context, {'declared_weight': parameters['declared_weight'], 'negative_weight': .5}))
        collaborative = minmax(interaction_scores(context, {'shrink': 2, 'own_weight': .3, 'prior_weight': .1})[0])
        personal = (alpha * content + beta * collaborative) / (alpha + beta) if alpha + beta > 0 else np.zeros(len(context.ids))
        scores = (1 - confidence) * cold + confidence * personal
        order = rank_unseen_first(context, scores, limit)
        consumed = context.consumed or (False,) * len(context.ids)
        if n == 0:
            effective, reason = 'cold_start', 'Nouveau profil : popularité' + (' et centres d’intérêt déclarés' if declared is not None and declared.any() else '') + ' en attendant votre historique'
        else:
            effective, reason = 'hybrid', f'Hybride α = {alpha:g} contenu, β = {beta:g} interactions · confiance historique {round(confidence * 100)} % ({n}/{warmup:g} ressources)'
        explanations = [{'content': round(float(content[i]), 3), 'interactions': round(float(collaborative[i]), 3), 'cold_start': round(float(cold[i]), 3), 'already_consumed': bool(consumed[i])} for i in order]
        return Ranking(order, [float(scores[i]) for i in order], effective, reason, {'confidence': round(confidence, 3), 'history_items': n, 'explanations': explanations})
