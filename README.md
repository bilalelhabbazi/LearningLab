# Learning Lab 2.0 · Plateforme complète

[Guide des fonctionnalités et limites](docs/FONCTIONNALITES.md)

Commencer par Mon profil → Test de positionnement, puis Créer mon parcours. Pour gérer les nouvelles fonctions, ouvrir Administration → Atelier pédagogique.

## تشغيل المنصة

فك الضغط على المجلد كامل، شغّل Docker Desktop ومن بعد افتح Demarrer.cmd. النسخة الجديدة مستقلة على القديمة. استعمل http://localhost:8040 ومعلومات الدخول اللي لتحت. خاص الإنترنت لتشغيل فيديوهات YouTube. المفتاح مطلوب لاستيراد لوائح جديدة ومزامنتها وفحص توفر الفيديوهات.

## Démarrage sous Windows

1. Extraire toute l’archive. Conserver le fichier .env et compose.yaml ensemble. Démarrer Docker Desktop en mode Linux.
2. Double-cliquer sur Demarrer.cmd. Le premier build télécharge les dépendances et compile MinIO. Alternative dans le dossier extrait, exécuter `docker compose up -d --build --wait`.
3. Ouvrir http://localhost:8040. Les volumes sont indépendants de l’ancienne version sur 8030. Cette installation démarre avec de nouveaux comptes et ne transfère pas vos anciens historiques.

| Profil | Adresse | Mot de passe initial |
|---|---|---|
| Apprenant | demo@example.com | Demo-Lab-2026 |
| Administrateur | admin@example.com | Admin-Lab-2026 |

Ces comptes sont réservés à une démonstration locale. Choisir des mots de passe privés de 12 à 256 caractères dans .env avant la première création de la base pour un usage partagé. Les changements de .env ne remplacent pas les mots de passe des comptes existants. Ne publiez jamais .env.

## Cours et vidéos

Dans Cours, rechercher SQL, filtrer en français et ouvrir la première leçon. Le catalogue initial contient 26 parcours, 563 vidéos YouTube distinctes et un PDF hors cours. [Index des playlists](docs/SOURCES.md). La langue désigne la chaîne ou le cours d’origine. Les titres peuvent être traduits. Des doublons et certaines introductions courtes ont été écartés.

Le catalogue initial est un instantané fourni dans backend/app/catalog.json. Il reste consultable sans clé. Le lecteur officiel YouTube IFrame Player API exige Internet. Aucun MP4 YouTube n’est copié. Des restrictions géographiques, une vidéo supprimée, un refus d’intégration ou certains bloqueurs peuvent empêcher la lecture. Le lecteur affiche alors un lien direct lorsque YouTube signale une erreur. Les PDF et MP4 importés par l’administrateur utilisent MinIO.

## Importer, synchroniser et vérifier avec YouTube Data API v3

1. Créer ou choisir un projet dans https://console.cloud.google.com/ puis activer YouTube Data API v3. Créer une clé API restreinte à cette API. Voir https://developers.google.com/youtube/v3/getting-started .
2. Renseigner YOUTUBE_API_KEY= dans .env sur votre ordinateur. La clé reste dans le service API. Relancer Demarrer.cmd.
3. Ouvrir Administration → YouTube, coller une URL de playlist, choisir la catégorie, le niveau et la langue puis importer. Pour une seule vidéo, utiliser Contenus et comptes.
4. Le serveur consulte playlists.list, playlistItems.list et videos.list. Il traite les 200 premières entrées dans l’ordre et ignore les doublons, les vidéos non publiques, sans durée exploitable ou non intégrables. Une réimportation ajoute les nouvelles vidéos sans remplacer vos modifications et sans supprimer de leçons. Activer la synchronisation par cours dans Atelier pédagogique → Synchronisation. Le quota dépend du projet Google. Le moteur pilote accepte au plus 5 000 ressources actives.

## Recommandations et tests

Modifier les intérêts du profil, regarder une vidéo puis la noter et l’ajouter aux favoris. Fermer la ressource pour recalculer la sélection. L’hybride combine historique TF-IDF et interactions, avec un repli par popularité et intérêts. Les colonnes de similarité collaborative sont calculées seulement pour les ressources du profil actif.

## Activité en direct
Ouvrir Administration → Tableau de bord ou Analyses. Les 25 dernières actions apparaissent après validation en base. Les indicateurs suivent automatiquement. Une impression nécessite au moins 50 % de la carte visible. Une ouverture seule ne donne aucune durée visionnée.
Les données PostgreSQL restent dans le volume Docker après déconnexion et redémarrage. Conserver le nom du projet Compose et les volumes. Les règles de purge configurées par un administrateur restent applicables.
Les événements du lecteur, les ouvertures de PDF, les clics et impressions en attente sont conservés dans le stockage local du navigateur jusqu’à confirmation ou refus du serveur. En cas de coupure, revenir avec le même compte sur la même adresse dans le même navigateur. Effacer ce stockage avant synchronisation peut perdre les événements en attente. Les notes, favoris et quiz nécessitent une connexion.
Avec REAL_ONLY=1 et DEMO_DATASET=false, les comptes simulés historiques sont isolés. Les anciennes évaluations restent consultables. Pour une démonstration séparée, REAL_ONLY=0 réactive les outils de simulation. [Évaluation](docs/EVALUATION.md)

Vérifications locales sur SQLite, hors Docker. Les tests unitaires du nouvel import simulent les réponses Google. La lecture d’une vidéo SQL a été vérifiée sur Chrome. Les autres liens peuvent évoluer. Les services PostgreSQL et MinIO nécessitent une validation sur votre Docker Desktop.

Commandes utiles dans le dossier du projet

- `docker compose ps` et `docker compose logs --tail 60 api` pour diagnostiquer le démarrage.
- `docker compose stop` puis `docker compose start` pour conserver les données.
- Dans frontend, exécuter `npm ci`, `npm test` et `npm run build`.
- Dans backend avec Python 3.12, exécuter `python -m pip install -r requirements-dev.txt` puis `python -m pytest -q` sans charger .env.
