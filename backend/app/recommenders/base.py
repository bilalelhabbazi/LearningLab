from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class Context:
    ids: tuple[str, ...]
    documents: tuple[str, ...]
    profile: str
    popularity: tuple[int, ...]
    # Historique (v0.6) : scores d'intérêt de l'utilisateur, ressources consommées,
    # matrice utilisateurs × ressources de tous les participants. Vides par défaut.
    user_scores: tuple[float, ...] = ()
    consumed: tuple[bool, ...] = ()
    interactions: Any = field(default=None, compare=False, hash=False)


@dataclass
class Ranking:
    indices: list[int]
    scores: list[float]
    effective_algorithm: str
    reason: str
    metadata: dict = field(default_factory=dict)


class Algorithm(Protocol):
    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking: ...


class ModelUnavailable(RuntimeError):
    pass


def document(resource):
    """Only teaching metadata; never a media URL or participant identity.

    Titre (deux fois), thème, mots-clés, description, niveau et catégorie du cours.
    """
    return ' '.join([resource.title, resource.title, resource.topic, ' '.join(resource.tags), resource.description, getattr(resource, 'level', '') or '', getattr(resource, 'category', '') or ''])
