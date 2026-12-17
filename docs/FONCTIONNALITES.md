# Learning Lab 2.0 · Guide de démonstration

## Commencer

Ouvrez Mon profil avec le compte apprenant. Faites le test de six questions, choisissez un nom, une durée quotidienne, un métier et vos centres d’intérêt. Le niveau suggéré reste modifiable. Le nom peut être un pseudonyme. Il est visible sur les publications, sur l’attestation et, uniquement sur inscription, dans le classement. Le quiz de positionnement donne une indication générale.

Mon parcours affiche une suite conseillée de cours. Cinq parcours sont fournis, dont Data Scientist, Data Analyst, Développeur web, Ingénieur IA et Web en arabe. Un niveau supérieur permet de sauter une introduction. Un échec replace le cours en tête avec une suggestion de révision liée aux notions manquées. Il reste possible de consulter tous les cours.

Dans Cours, choisir un cours, s’inscrire, copier son lien et ouvrir une vidéo. Un lien partagé fonctionne sur une instance à laquelle le destinataire a accès, après connexion. Une adresse localhost ne publie rien sur Internet. Le bouton Continuer mène à la prochaine leçon incomplète. La fiche du cours montre la progression, le nombre de quiz validés et le forum.

## Apprendre

- Pendant une vidéo, cliquer sur Notes et enregistrer le texte au moment souhaité. Le bouton horodaté permet de revenir à cette position. Les notes sont privées.
- Les onglets du lecteur donnent accès au quiz, à l’assistant, aux commentaires et aux ressources similaires. Les discussions comportent des réponses et des signalements. Un nom affiché n'est pas une identité vérifiée.
- La bibliothèque regroupe les inscriptions, l’historique, les éléments à regarder, les notes et les ressources masquées. Pas intéressé retire le contenu des suggestions. Pour l’annuler, rouvrir le contenu depuis Masqués et cliquer sur Réafficher.
- Le planning accueille des séances datées et des rappels dans l’application. Les notifications signalent les réponses, les cours synchronisés, les révisions et l’objectif du jour. Pas de courriels ni de notifications externes. Les jours du suivi sont comptés en UTC.
- Un cours donne droit à une attestation interne de réussite lorsque chaque vidéo atteint 90 % de couverture distincte, chaque PDF est ouvert et le dernier quiz de chaque leçon atteint 70 %. Les résultats sont vérifiés par le serveur. Une nouvelle leçon ou une tentative insuffisante peut modifier l’éligibilité. Utiliser de préférence un nom en caractères latins pour la police du certificat.
- Une leçon terminée vaut 10 XP et une leçon dont le dernier quiz est validé vaut 20 XP. Rejouer le même contenu ne multiplie pas les points. Bronze, Silver, Gold et Platinum à 0, 100, 300 et 750 XP. Les badges reconnaissent les étapes franchies. Le défi hebdomadaire demande quatre jours distincts avec une minute de lecture ou un quiz. La série s’arrête après un jour complet manqué.

## Atelier pédagogique

Administration conserve le tableau de bord, les contenus et comptes, les imports YouTube, les interactions, les algorithmes et l’évaluation. Le nouvel onglet Atelier pédagogique ajoute les outils suivants.

| Rubrique | Utilisation |
|---|---|
| Suivi | Voir les comptes non simulés, résultats, risque d’inactivité et cours les mieux notés. Modifier l’adresse ou le mot de passe d’un apprenant, suspendre et réactiver. Les administrateurs sont protégés. Création et suppression restent dans les anciens écrans. |
| Quiz | Filtrer les résultats par cours, examiner les notions manquées, sélectionner une leçon et publier une transcription autorisée ou des questions corrigées. Un quiz manuel prévaut sur la génération. Pour revenir au mode automatique, retirer les questions manuelles et publier. |
| Matrices | Filtrer par cours, parcourir les pages de la matrice participant-ressource et les similarités cosinus de profils ou de vidéos. Cliquer sur les cellules pour lire les valeurs. Les identifiants sont pseudonymisés. |
| Recommandations | Régler α, β et le seuil de personnalisation puis comparer avec et sans historique. La comparaison isole le moteur hybride de base avant les ajustements pédagogiques. |
| Catégories | Définir deux niveaux et affecter un cours. Enlever une catégorie du répertoire conserve les contenus. |
| Modération | Examiner les signalements, masquer ou rétablir un message et clôturer un signalement. |
| Synchronisation | Activer la mise à jour d’une playlist et contrôler les vidéos publiques intégrables avec YouTube Data API v3. La première synchronisation est immédiate. Le serveur actif vérifie ensuite chaque jour UTC les playlists activées, dans la limite des 200 premières entrées de chaque liste. Les vidéos absentes ne sont pas supprimées. Les restrictions locales peuvent varier. |
| Exports | Excel, CSV et PDF donnent la synthèse pseudonymisée des données conservées. JSON inclut les événements détaillés des 30 derniers jours. Pour une autre période, utiliser Interactions. |

## Fonctionnement et limites

La recherche combine correspondance lexicale TF-IDF, projection sémantique locale par SVD et quelques équivalences terminologiques. Les recommandations hybrides utilisent les poids administrateur puis favorisent objectifs, niveau, lacunes et préférences des profils voisins. Les propositions d’un même cours reçoivent une pénalité progressive pour diversifier la liste. Les justifications figurent sur les cartes. La similarité des profils utilise les scores d’intérêt positifs, sans exposer les identités.

L’assistant est extractif. Il sélectionne les passages les plus proches de la question. Le résumé retient les phrases centrales et la génération de quiz utilise des questions à trous lorsque le support est suffisant. Les concepts des 26 cours fournissent des questions de base partagées entre leurs leçons. Pour des exercices propres à chaque vidéo, ajouter une fiche, une transcription autorisée ou un quiz manuel. Un cours importé sans support spécifique propose uniquement une question d’orientation. Il n’y a ni récupération automatique des sous-titres ni modèle conversationnel externe. La langue des supports pédagogiques et des interventions n’est pas modifiée. Les principales commandes sont localisées en français, anglais et arabe avec prise en charge droite-gauche. Certains textes détaillés, messages et formulaires restent en français.

Le risque prédit l’absence d’ouverture d’une ressource au cours des 14 jours suivants. Un modèle logistique est ajusté sur une coupure à J−15 si au moins 30 historiques et cinq exemples par classe sont disponibles. Sinon, un indice de récence est affiché. Les simulations peuvent influencer ces estimations. Cet outil n’est pas calibré sur une cohorte réelle et ne doit servir à aucune décision individuelle automatique. L’abandon précoce dans les matrices est un indicateur différent, fondé sur une couverture inférieure à 10 %.

## Données et maintenance

La migration Alembic 0005 ajoute learning_records. Ces données pédagogiques persistantes ne font pas partie de la purge périodique des événements. La suppression d’un apprenant supprime ses enregistrements personnels. Les exports analytiques ne contiennent pas les notes privées, les mots de passe ni les courriels. Les exports pseudonymisés restent à protéger. Les données publiques des forums peuvent contenir des informations librement saisies.

Les modules backend/app/academy.py, knowledge.py et studio.py portent les nouvelles fonctions. Les composants correspondants sont dans frontend/src/Academy.tsx, Studio.tsx et Preferences.tsx. Les scripts de test sont fournis dans backend/tests et frontend/tests. Les résultats de docs/EVALUATION.md concernent les algorithmes de base sur données simulées, avant adaptation par les quiz.

