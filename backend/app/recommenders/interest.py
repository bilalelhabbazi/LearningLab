"""Algorithme 2 (partie 1) : score d'intérêt d'un utilisateur pour une ressource.

Le score est une somme pondérée de signaux observés, bornée dans [-1, 1].
Les pondérations sont des choix documentés (docs/ALGORITHMS.md) et non des
valeurs apprises : avec peu de participants, un apprentissage supervisé des
poids ne serait pas fiable.

Principes imposés par le cahier des charges (§ 8.2) :
- le signal principal est la couverture distincte (portions réellement vues),
  la complétion, les favoris et les notes ;
- une longue durée de visionnage ou de nombreux retours en arrière ne sont PAS
  un signal d'intérêt en soi (difficulté ou distraction possibles) : poids nul ;
- un revisionnage ne compte que s'il est accompagné d'un signal positif ;
- une note basse ou un abandon rapide pénalisent le score.
"""
import math
from dataclasses import dataclass, field
from datetime import datetime

WEIGHTS = {
    'coverage': 0.35,        # × couverture distincte ∈ [0, 1] (vidéos)
    'completion': 0.15,      # couverture ≥ 90 %
    'document_open': 0.20,   # PDF ouvert dans la plateforme (pas de couverture mesurable)
    'favorite': 0.25,
    'rating': 0.35,          # × (note − 3) / 2 ∈ [−1, 1] : 5★ = +0.35, 1★ = −0.35
    'consultation': 0.05,    # × min(1, log(1 + ouvertures et clics) / log(6)) : signal implicite faible
    'replay_positive': 0.05, # × min(1, secondes revues / durée), seulement avec un signal positif
    'quick_abandon': -0.15,  # vidéo ouverte, couverture < 10 %, sans favori ni bonne note
    'watch_time': 0.0,       # volontairement nul : ambigu
    'backward_seeks': 0.0,   # volontairement nul : ambigu
}
COMPLETION_THRESHOLD = 0.9
ABANDON_THRESHOLD = 0.1
RELEVANCE_THRESHOLD = 0.3  # utilisé pour l'évaluation : ressource « pertinente »


@dataclass
class Signals:
    kind: str = 'video'
    duration: float = 0
    opens: int = 0
    clicks: int = 0
    intervals: list = field(default_factory=list)
    coverage: float = 0
    played_seconds: float = 0
    replayed_seconds: float = 0
    pauses: int = 0
    backward_seeks: int = 0
    document_opens: int = 0
    favorite: bool = False
    rating: int | None = None
    last_at: datetime | None = None


def interest(s: Signals):
    """Retourne (score ∈ [-1, 1], détail par composante)."""
    parts = {}
    if s.kind == 'video':
        parts['coverage'] = WEIGHTS['coverage'] * min(1.0, s.coverage)
        if s.coverage >= COMPLETION_THRESHOLD:
            parts['completion'] = WEIGHTS['completion']
    elif s.document_opens:
        parts['document_open'] = WEIGHTS['document_open']
    if s.favorite:
        parts['favorite'] = WEIGHTS['favorite']
    if s.rating is not None:
        parts['rating'] = WEIGHTS['rating'] * (s.rating - 3) / 2
    touches = s.opens + s.clicks + s.document_opens
    if touches:
        parts['consultation'] = WEIGHTS['consultation'] * min(1.0, math.log1p(touches) / math.log(6))
    positive = s.favorite or (s.rating or 0) >= 4 or s.coverage >= COMPLETION_THRESHOLD
    if s.replayed_seconds > 0 and positive and s.duration:
        parts['replay_positive'] = WEIGHTS['replay_positive'] * min(1.0, s.replayed_seconds / s.duration)
    if s.kind == 'video' and s.opens and s.coverage < ABANDON_THRESHOLD and not s.favorite and (s.rating or 0) < 4:
        parts['quick_abandon'] = WEIGHTS['quick_abandon']
    score = max(-1.0, min(1.0, sum(parts.values())))
    return score, {k: round(v, 4) for k, v in parts.items()}


def consumed(s: Signals):
    """Ressource déjà « consommée » : complétée, notée ou document ouvert."""
    return s.coverage >= COMPLETION_THRESHOLD or s.rating is not None or s.document_opens > 0
