import numpy as np


def minmax(values):
    values = np.asarray(values, dtype=float)
    if not len(values):
        return values
    low, high = float(values.min()), float(values.max())
    return np.zeros_like(values) if high - low < 1e-12 else (values - low) / (high - low)


def rank_unseen_first(context, scores, limit):
    """Ressources non consommées d'abord (par score), puis consommées pour compléter la liste."""
    consumed = context.consumed or (False,) * len(context.ids)
    return sorted(range(len(context.ids)), key=lambda i: (bool(consumed[i]), -float(scores[i]), context.ids[i]))[:limit]


def history_size(context):
    return int(sum(1 for value in context.user_scores if value > 0))
