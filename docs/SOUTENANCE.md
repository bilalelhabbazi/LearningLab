# Soutenance · Comment choisir les prochaines ressources ?

## 1. Montrer le besoin

Ouvrir le catalogue avec un profil vide. Relever les trois premiers titres, noter une ressource et la placer en favori. Fermer la fiche puis comparer le classement. Expliquer pourquoi une recommandation utile dépend du parcours de chaque apprenant.

## 2. Suivre une interaction

En Docker, Nginx sert React et transmet /api à FastAPI. SQLAlchemy écrit les événements dans PostgreSQL. MinIO stocke les fichiers privés. Une URL signée donne temporairement accès aux vidéos importées. YouTube reste externe. Les cours proviennent de playlists et le lecteur utilise YouTube IFrame Player API.

Une lecture de 0 à 40 secondes suivie d’un retour de 20 à 40 secondes donne 60 secondes de lecture et 40 secondes distinctes. Sur une vidéo de 100 secondes, la couverture est de 40 %. Un retour peut traduire une difficulté.

## 3. Expliquer les trois approches

- Contenu. TF-IDF pondère les mots des descriptions, titres et métadonnées. La similarité cosinus rapproche les ressources du profil historique. Une description pauvre limite cette approche.
- Interactions. La couverture apporte jusqu’à 0,35 et la complétion 0,15 dès 90 %. Un favori ajoute 0,25. Une note apporte entre −0,35 et +0,35. Le revisionnage ne contribue qu’en présence d’un signal positif. Ces poids sont des hypothèses explicables. Les interactions communes permettent de rapprocher des ressources différentes dans leur vocabulaire.
- Hybride. Pondérer contenu et interactions par α et β. Avec des scores de 0,8 et 0,4 et des poids égaux, le mélange donne 0,6 avant le repli. Popularité et intérêts déclarés prennent davantage de place quand l’historique manque.

## 4. Présenter les résultats

Essai local sur SQLite avec 180 participants simulés, 563 vidéos et un PDF. Sur 3 085 couples participant-ressource, 173 profils sont évaluables et 521 éléments pertinents sont réservés au test. K = 5, α = β = 0,5. Les valeurs peuvent varier lors de la régénération.

| Méthode | Precision@5 | Recall@5 | NDCG@5 | Couverture | Diversité |
|---|---:|---:|---:|---:|---:|
| Aléatoire | 0.0069 | 0.0086 | 0.0079 | 0.7624 | 0.9608 |
| Popularité | 0.0104 | 0.0231 | 0.0156 | 0.0142 | 0.9867 |
| Intérêts déclarés | 0.0509 | 0.1054 | 0.0941 | 0.1933 | 0.7366 |
| Profil historique | 0.0994 | 0.2088 | 0.1733 | 0.3617 | 0.5926 |
| Interactions | 0.0220 | 0.0447 | 0.0295 | 0.5514 | 0.8752 |
| Hybride | 0.1029 | 0.2053 | 0.1657 | 0.4894 | 0.6596 |

Le NDCG récompense les résultats pertinents placés en tête. La précision mesure leur part dans les cinq propositions et le rappel leur part parmi les ressources pertinentes attendues. La couverture mesure la part du catalogue exposée et la diversité la dissimilarité moyenne entre suggestions.

## 5. Défendre les limites

Le profil historique devance l’hybride de 0,0076 point de NDCG@5. Avec une densité de 3 %, peu de participants partagent des vidéos et le filtrage collaboratif dispose de peu de signaux communs. Cet écart ne suffit pas à établir une supériorité générale. Les préférences simulées favorisent les catégories et le découpage par personne peut conserver des événements ultérieurs d’autres participants. Prochaine expérience proposée, fixer une date de coupure commune et tester sur plusieurs cohortes réelles consentantes. Les notes et la lecture ne mesurent pas directement les acquis.
