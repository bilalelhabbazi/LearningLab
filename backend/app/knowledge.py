"""Local teaching material. Definitions double as explanations and quiz sources."""
import hashlib
import random
import re
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

BANK = """
Algèbre linéaire|Vecteur=Une grandeur représentée par une suite ordonnée de coordonnées.|Déterminant=Le facteur signé de changement de volume d’une transformation carrée.|Base=Une famille libre qui engendre tout l’espace.
Calcul différentiel et intégral|Dérivée=Le taux de variation instantané d’une fonction.|Intégrale définie=Une accumulation signée entre deux bornes.|Limite=La valeur approchée lorsque la variable tend vers un point.
Comprendre les réseaux de neurones|Activation=Elle introduit une non-linéarité entre deux couches.|Rétropropagation=Elle transmet les gradients de la sortie vers les couches précédentes.|Biais=Une constante ajustable ajoutée à la somme pondérée.
PyTorch et descente de gradient|Tenseur=Un tableau multidimensionnel manipulé par PyTorch.|backward()=Calcule les gradients du graphe de calcul.|zero_grad()=Réinitialise les gradients accumulés avant la prochaine étape.
Premiers programmes en Python|Liste=Une collection ordonnée modifiable entre crochets.|Dictionnaire=Un ensemble de paires clé-valeur.|Boucle for=Une instruction qui parcourt les éléments d’un itérable.
Analyse de données en Python|DataFrame=Un tableau pandas à deux dimensions avec des colonnes nommées.|groupby=Regroupe les observations par valeur avant une agrégation.|dropna=Supprime des lignes ou des colonnes avec des valeurs manquantes.
Algorithmes appliqués|Recherche binaire=Divise par deux la zone de recherche dans un tableau trié.|Pile=Le dernier élément entré en ressort le premier.|File=Le premier élément entré en ressort le premier.
CSS moderne|Flexbox=Un modèle CSS qui organise les éléments sur un axe principal.|Grid=Un modèle CSS qui définit simultanément des lignes et des colonnes.|padding=La distance intérieure entre le contenu et la bordure.
Vue.js 3|v-if=Crée un élément sous condition.|v-for=Répète un bloc pour chaque élément d’une liste.|v-model=Lie une valeur de formulaire dans les deux sens.
HTML et structure des pages|href=Attribut qui précise la destination d’un lien.|alt=Attribut qui fournit une alternative textuelle à une image.|h1=Balise du titre de plus haut niveau.
React et composants|useState=Conserve une valeur locale et fournit sa fonction de mise à jour.|useEffect=Synchronise le composant avec un système externe.|Props=Des entrées fournies par le composant parent.
SQL et bases relationnelles|WHERE=Filtre les lignes avant une agrégation.|JOIN=Associe les enregistrements de tables selon une condition.|GROUP BY=Regroupe les lignes partageant des valeurs pour calculer des agrégats.
JavaScript moderne|const=Déclare une liaison qui ne peut pas être réaffectée.|map=Produit un nouveau tableau en transformant chaque élément.|filter=Conserve les éléments qui vérifient un prédicat.
TypeScript|Union=Permet plusieurs types alternatifs avec une barre verticale.|Interface=Décrit la structure attendue d’un objet.|Générique=Paramètre une fonction ou une classe par un type.
Développement PHP|echo=Envoie une chaîne dans la sortie.|$_POST=Contient les champs transmis dans une requête de formulaire POST.|require=Charge un fichier indispensable et échoue si celui-ci est absent.
Deep learning en Python|Époque=Un passage complet sur les exemples d’entraînement.|Dropout=Désactive aléatoirement des unités pendant l’entraînement.|Lot=Un sous-ensemble d’exemples utilisé pour une mise à jour.
Modèles avec scikit-learn|fit=Estime les paramètres du modèle à partir des données.|predict=Produit une prédiction à partir des variables fournies.|transform=Applique une transformation apprise aux données.
Python pour le machine learning|NumPy=Bibliothèque pour les tableaux numériques multidimensionnels.|pandas=Bibliothèque de manipulation de tables et de séries étiquetées.|Matplotlib=Bibliothèque de création de graphiques en Python.
Fondamentaux du machine learning|Classification=Prédit une catégorie discrète.|Régression=Prédit une valeur numérique continue.|Clustering=Regroupe les observations sans étiquettes de classes.
Maximum de vraisemblance|Vraisemblance=Fonction du paramètre évaluée à données observées fixes.|Estimateur du maximum=Choisit le paramètre rendant les observations les plus vraisemblables.|Logarithme=Transforme un produit de probabilités positives en une somme.
XGBoost|Régularisation=Pénalise la complexité des arbres.|Profondeur maximale=Limite la longueur des chemins dans un arbre.|Taux d’apprentissage=Réduit la contribution de chaque nouvel arbre.
Machines à vecteurs de support|Marge=Distance entre la frontière et les points les plus proches dans le cas séparable.|Noyau=Calcule implicitement un produit scalaire dans un espace de caractéristiques.|Vecteurs de support=Observations déterminantes pour la position de la frontière.
Gradient boosting|Résidu=Différence entre la cible et la prédiction.|Boosting=Construit des modèles successifs qui corrigent les erreurs précédentes.|Perte=Quantifie l’écart que l’entraînement cherche à minimiser.
Bases des statistiques|Médiane=Valeur centrale d’une série ordonnée.|Variance=Moyenne des écarts quadratiques à la moyenne dans une population.|Mode=Valeur la plus fréquente.
""".strip()
LESSONS = {}
for line in BANK.splitlines():
    title, *facts = line.split('|')
    LESSONS[title] = dict(f.split('=',1) for f in facts)
LESSONS['HTML en arabe'] = LESSONS['HTML et structure des pages']
LESSONS['CSS en arabe'] = LESSONS['CSS moderne']
POSITION = [
    ('Quel langage interroge une base relationnelle ?', 'SQL', 'CSS', 'HTML'),
    ('Quel langage décrit le style d’une page ?', 'CSS', 'SQL', 'Markdown'),
    ('Quelle structure associe une clé à une valeur en Python ?', 'Dictionnaire', 'Liste', 'Tuple'),
    ('Quelle mesure résiste aux valeurs extrêmes ?', 'Médiane', 'Moyenne', 'Étendue'),
    ('Quel problème prédit une quantité continue ?', 'Régression', 'Classification', 'Clustering'),
    ('Quel ensemble sert à estimer la généralisation finale ?', 'Test indépendant', 'Entraînement', 'Données dupliquées'),
]
LEVELS = ['Débutant','Intermédiaire','Avancé']


def facts(title):
    return [f'{k} — {v}' for k,v in LESSONS.get(title,{}).items()]


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.?!؟])\s+|\n+',text) if len(s.strip()) >= 12][:800]


def excerpt(lines, query='', limit=3):
    if not lines:
        return []
    try:
        vectors = TfidfVectorizer(strip_accents='unicode', sublinear_tf=True, stop_words='les des une est pour qui dans quel quoi que comment cette sur sont aux avec fait cest par the and what does'.split()).fit_transform(lines + ([query] if query else []))
        scores = (vectors[:-1] @ vectors[-1].T).toarray().ravel() if query else np.asarray(vectors @ vectors.mean(axis=0).T).ravel()
        indices = [i for i in np.argsort(-scores) if scores[i] > 0][:limit]
        return [lines[i][:800] for i in (indices if query else sorted(indices))]
    except ValueError:
        return []


def questions(title, seed, transcript='', manual=None):
    rng = random.Random(hashlib.sha256(seed.encode()).digest())
    result = []
    def add(prompt, answers, tip):
        choices = list(dict.fromkeys(answers))
        if len(choices)<2:
            return
        rng.shuffle(choices)
        result.append(dict(prompt=prompt, choices=choices, answer=choices.index(answers[0]), tip=tip))

    if seed == 'position':
        for q,a,b,c in POSITION:
            add(q,[a,b,c],a)
        return result
    if manual:
        return manual
    if transcript:
        lines = sentences(transcript)
        words = list(dict.fromkeys(re.findall(r'[^\W\d_]{5,}',transcript)))
        rng.shuffle(lines)
        for line in lines:
            targets = [w for w in words if w in line and len(w) >= 6]
            if not targets:
                continue
            target = max(targets,key=len)
            others = [w for w in words if w.lower() not in line.lower()]
            if len(others)>=2:
                add(line.replace(target,'_____'),[target,*rng.sample(others,2)],target)
            if len(result)>=3:
                return result
    bank = LESSONS.get(title,{})
    for term,desc in bank.items():
        add(desc,[term,*[k for k in bank if k!=term]],term)
    if not result:
        add('Quelle compétence est abordée dans cette leçon ?', [title,*rng.sample([k for k in LESSONS if k!=title],2)],title)
    rng.shuffle(result)
    return result[:3]

