# Évaluation et comparaison des algorithmes (lot 10)

Page : **Administration → Évaluation**. API : `POST /admin/evaluation` (`k`, `alpha`, `beta`, `warmup`, `holdout`, `seed`), historique `GET /admin/evaluation/runs`. Code : `backend/app/evaluation.py`. Chaque exécution est enregistrée (table `evaluation_runs`) avec ses paramètres : les résultats sont reproductibles.

## Protocole

1. **Pertinence** : une ressource est pertinente pour un utilisateur si son score d'intérêt r(u, i) ≥ 0,3 (par exemple : vidéo vue à plus de 85 %, ou favori + consultation, ou bonne note). Même définition pour tous les algorithmes.
2. **Découpage temporel par utilisateur** : les ~30 % de ressources pertinentes les plus récentes (au moins une) constituent le test. L'entraînement de l'utilisateur ne garde que ses interactions **antérieures** à son premier élément de test. Les utilisateurs avec moins de 2 ressources pertinentes ne sont pas évalués (mais leurs données servent à l'entraînement des autres).
3. **Candidats** : toutes les ressources actives que l'utilisateur n'a pas vues pendant l'entraînement. Chaque méthode en garde K.
4. **Méthodes comparées** : aléatoire (graine fixe), popularité, TF-IDF sur intérêts déclarés (v0.4), puis les trois algorithmes du cahier. Les embeddings sémantiques restent testables dans la page Algorithmes (modèle optionnel).
5. **Segments** : résultats séparés selon le nombre de ressources appréciées dans l'entraînement (0–2 « démarrage à froid », 3–5, 6+), pour dire **dans quelles conditions chaque méthode fonctionne le mieux**.
6. **Sensibilité** : l'hybride est rejoué pour α ∈ {0 ; 0,25 ; 0,5 ; 0,75 ; 1} avec β = 1 − α.

## Métriques

| Métrique | Formule | Lecture |
|---|---|---|
| Precision@K | pertinentes dans le top K / K | Part des recommandations utiles |
| Recall@K | pertinentes dans le top K / pertinentes du test | Part des ressources utiles retrouvées |
| NDCG@K | Σ rel_i / log₂(i+1), normalisé par le classement idéal | Les bonnes ressources sont-elles en tête ? |
| Couverture | ressources recommandées au moins une fois / catalogue | Le système exploite-t-il tout le catalogue ? |
| Diversité | moyenne de 1 − cosinus TF-IDF entre paires d'une liste | Les recommandations d'une liste sont-elles variées ? |

Avec 1 seule ressource de test par utilisateur et K = 5, Precision@5 est au plus 0,2 : c'est normal, comparer les méthodes entre elles.

## Mesures sur le catalogue YouTube

Essai local sur SQLite avec 180 participants simulés, 563 vidéos et un PDF. Sur 3 085 couples participant-ressource, 173 profils sont évaluables et 521 éléments pertinents sont réservés au test. K = 5, α = β = 0,5. Les valeurs peuvent varier lors de la régénération.

| Méthode | Precision@5 | Recall@5 | NDCG@5 | Couverture | Diversité |
|---|---:|---:|---:|---:|---:|
| Aléatoire | 0.0069 | 0.0086 | 0.0079 | 0.7624 | 0.9608 |
| Popularité | 0.0104 | 0.0231 | 0.0156 | 0.0142 | 0.9867 |
| Intérêts déclarés | 0.0509 | 0.1054 | 0.0941 | 0.1933 | 0.7366 |
| Profil historique | 0.0994 | 0.2088 | 0.1733 | 0.3617 | 0.5926 |
| Interactions | 0.0220 | 0.0447 | 0.0295 | 0.5514 | 0.8752 |
| Hybride | 0.1029 | 0.2053 | 0.1657 | 0.4894 | 0.6596 |

## Limites (à présenter honnêtement)

- **Données simulées** : le simulateur suppose des préférences par catégorie ; les méthodes de contenu sont donc avantagées par construction. Les résultats valident la chaîne de calcul, pas une qualité pédagogique réelle.
- **Peu d'utilisateurs** : 32 utilisateurs évalués, 35 éléments de test : des écarts de quelques centièmes ne sont pas significatifs.
- **Fuite temporelle partielle** : les autres utilisateurs gardent leurs interactions postérieures (protocole « leave-last-out » classique).
- **Biais d'exposition** : une ressource jamais montrée ne peut pas être jugée pertinente.

## Le jeu de données simulé

`backend/app/demo_data.py`, déterministe (graine) :

- 26 cours YouTube avec 563 vidéos distinctes, plus un PDF hors cours. Les participants simulés consultent chacun 10 à 24 ressources.
- N participants `sim-XXX@simulation.local` (`users.simulated = true`, connexion impossible), chacun avec 1–2 catégories préférées et 60 % avec des intérêts déclarés ;
- chaque ressource a une « qualité » ; affinité = préférence × qualité + bruit :
  - affinité > 0,6 : couverture 88–100 %, favori (50 %), note 4–5 (65 %), revisionnage occasionnel ;
  - 0,35–0,6 : couverture 35–85 %, retours en arrière fréquents (difficulté simulée), note 3–4 ;
  - < 0,35 : abandon rapide (< 10 %), note 1–2 (35 %) ;
- clics (catalogue, cours, recommandations) et impressions, répartis sur 60 jours.

Création automatique au premier démarrage (`DEMO_DATASET=true`), régénération ou suppression dans la page Évaluation. La suppression retire les comptes simulés et toutes leurs données, sans toucher aux comptes réels ni au catalogue.
