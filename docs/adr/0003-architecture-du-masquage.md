# ADR-0003 — Architecture du moteur de masquage

- **Statut :** Proposé
- **Date :** 2026-12-03
- **Décideurs :** membre B, à valider par A (chemin sensible, deux approbations)
- **Membre porteur :** B
- **Exigences liées :** FR-S30 (pipeline), FR-S31 (rien n'est envoyé au modèle sans donnée de l'utilisateur), FR-S37 (mesure continue du rappel), FR-S07 (variantes d'identifiants, translittération et arabizi)

## Contexte et problème

Le masquage est la pièce sur laquelle repose la promesse du produit : un modèle de langage ne doit jamais voir une donnée personnelle en clair. Un seul identifiant raté et la garantie tombe. L'objectif chiffré est un rappel d'au moins 98 % sur les emails et les téléphones, et d'au moins 90 % sur les noms de tiers.

Le projet prévoyait Microsoft Presidio avec spaCy. Avant d'écrire quoi que ce soit, cette hypothèse a été mesurée.

## Protocole de mesure

20 extraits synthétiques — 7 en français, 7 en arabe, 6 en anglais — contenant 20 données personnelles dont la position et le type sont connus. Les mêmes 20 cas servent aux deux outils, ce qui rend la comparaison directe. Sources : `eval/metrics/spike_presidio.py` et `eval/metrics/compare_presidio_gliner.py`, jeu de cas `eval/datasets/cases_classification_v1.json`.

Outils comparés : Presidio 2.2.364 avec spaCy 3.8.14 (`fr_core_news_md`, `en_core_web_md`), et GLiNER 0.2.27 avec `urchade/gliner_multi-v2.1`, seuil de confiance 0,4. Aucun modèle spaCy arabe n'est disponible : chez Presidio, le texte arabe passe par le moteur anglais, ce qui ne laisse travailler que les expressions régulières.

## Résultats

| Type d'entité | Presidio | GLiNER | Union des deux |
|---|---|---|---|
| Email | 3/3 — 100 % | 1/3 — 33 % | **3/3 — 100 %** |
| Téléphone | 3/6 — 50 % | 6/6 — 100 % | **6/6 — 100 %** |
| Nom de personne | 1/4 — 25 % | 3/4 — 75 % | **3/4 — 75 %** |
| Lieu | 3/5 — 60 % | 5/5 — 100 % | **5/5 — 100 %** |
| Pseudonyme | 0/1 | 1/1 | **1/1** |
| IBAN | 0/1 | 1/1 | **1/1** |
| **Total** | **10/20 — 50 %** | **17/20 — 85 %** | **19/20 — 95 %** |

Par langue : Presidio obtient 45,5 % en français, 40 % en arabe, 75 % en anglais. GLiNER obtient 81,8 %, 80 % et 100 %.

Détections en trop, c'est-à-dire du texte masqué sans nécessité : 15 pour Presidio, 7 pour GLiNER.

## Lecture

Les deux outils ne se concurrencent pas, ils se complètent, et la raison est structurelle.

Un email a une forme fixe. Une expression régulière le trouve systématiquement, avec une certitude de 1,00 et un coût nul. GLiNER, qui raisonne, lui attribue 0,43 : il hésite sur une chose qui ne se discute pas. Faire reconnaître un email par un réseau de neurones est une erreur d'ingénierie.

Reconnaître `سحر بوقارس` comme un nom de personne demande au contraire une compréhension linguistique. Presidio, privé de modèle arabe, ne peut rien faire. GLiNER le trouve à 0,80. De même, le format tunisien local `20 123 456`, sans indicatif, échappe entièrement aux règles de Presidio alors que GLiNER le repère dans les trois langues.

L'union des deux atteint 95 %. Le seul échec commun est l'arabizi `sa7ar b9ares`.

## Décision

Le moteur de masquage combine **trois couches**, appliquées à chaque document, dont l'union des détections est masquée.

**Couche 1 — expressions régulières.** Les recogniseurs de Presidio pour tout ce qui a une forme fixe : emails, IBAN, numéros au format international. Déterministe, sans coût, sans incertitude.

**Couche 2 — reconnaissance neuronale.** GLiNER multilingue pour ce qui demande une compréhension : noms de personnes, lieux, pseudonymes, numéros aux formats locaux. Libellés en langage naturel, seuil initial à 0,4.

**Couche 3 — liste des variantes connues de l'utilisateur.** Le produit ne cherche que les données de l'utilisateur vérifié : son nom est donc connu avant toute analyse. Les variantes de ce nom — translittération arabe et latine, graphies courantes, arabizi — sont générées puis recherchées directement dans le texte. Cette couche ne demande aucun modèle et attrape l'unique cas que les deux autres manquent.

En cas de chevauchement entre deux détections de types différents, l'empan est masqué dans tous les cas ; le type retenu est celui de la détection la plus confiante, avec priorité à la couche 1 quand elle s'exprime, puisqu'elle ne se trompe pas sur les formes fixes.

### Détecter et masquer sont deux décisions distinctes

Les trois couches **détectent** des entités ; une politique séparée décide lesquelles sont **masquées**. Ce sont deux décisions, pas une.

GLiNER détecte les lieux avec un excellent rappel (5/5 sur ce jeu). La politique de masquage choisit pourtant de **ne pas les remplacer** : une ville n'est pas une donnée personnelle, et elle sert de signal pour la résolution d'entité — distinguer l'utilisateur vérifié de ses homonymes. Masquer « Sfax » détruirait ce signal sans rien protéger. Les lieux et les organisations sont donc détectés, conservés visibles, et marqués `a_masquer=false` dans la vérité terrain.

La granularité tranche le cas limite. Une **adresse précise** — rue et numéro — identifie une personne : elle est de type `ADDRESS`, `a_masquer=true`, et masquée. Une ville seule reste un lieu non masqué. La couche 1 ajoute donc un recogniseur d'adresses (français et arabe) dont le résultat est masqué, là où le lieu détecté par GLiNER ne l'est pas.

Les types masqués (`a_masquer=true`) sont ainsi : `PERSON`, `EMAIL_ADDRESS`, `PHONE_NUMBER`, `HANDLE`, `IBAN_CODE`, `ADDRESS`. Les types détectés mais laissés visibles sont `LOCATION` et `ORG`. Cette liste est la politique de masquage, indépendante de la capacité de détection des couches.

## Conséquences

**Le rappel attendu passe de 50 % à environ 95 %** sur ce jeu, sans écrire de modèle, et avant toute optimisation.

**Coût en mémoire et en temps.** GLiNER charge un modèle d'environ 500 Mo et s'exécute sur processeur sur la machine de référence, qui n'a pas de carte graphique exploitable. Ce coût s'ajoute à chaque document masqué, donc avant chaque appel au modèle de langage. Il doit être mesuré et budgété : la cible d'analyse d'un message en moins de 30 secondes compte désormais le masquage en plus de l'inférence.

**Plus de sur-masquage.** Prendre l'union de deux détecteurs augmente mécaniquement le texte masqué inutilement. C'est le bon compromis — une donnée masquée à tort coûte de la lisibilité, une donnée ratée coûte la promesse du produit — mais le taux doit être suivi, et le seuil de GLiNER calibré en conséquence.

**Le seuil de 0,4 est provisoire.** Il sera calibré sur un jeu annoté plus large, et la courbe rappel/sur-masquage sera publiée.

**Dépendance supplémentaire.** GLiNER et PyTorch entrent dans les dépendances du paquet de masquage. Les deux sont libres et déjà présents sur la machine de développement, donc sans coût financier.

## Limites de cette mesure

L'échantillon comporte un à six cas par type d'entité. Un résultat comme `1/1` sur l'IBAN ne démontre rien. Les 95 % de l'union sont un résultat d'exploration destiné à orienter l'architecture, pas une mesure de conformité.

Le rappel réel sera mesuré en semaine 13 sur le jeu de données étendu, avec un nombre de cas permettant une analyse par type et par langue, et c'est ce chiffre-là qui sera confronté aux objectifs de 98 % et 90 %.

### Limite connue — l'arabizi d'un tiers

La mesure de la semaine 3 donne un rappel de **57,3 % sur la forme arabizi**. Presque tout l'écart tient à **un seul nom de tiers écrit en arabizi** — « sou3ad la3roussi » — qui compte pour **41 des 49 échecs** du rapport. Les trois couches le manquent par construction :

- la **couche 3** ne connaît que les variantes de l'utilisateur vérifié ; un tiers inconnu lui échappe ;
- **GLiNER** n'identifie pas l'arabizi comme un nom (il l'étiquette « lieu » ou rien) ;
- la **couche 1** ne traite que des formes fixes.

Une **heuristique arabizi générique en couche 1** — masquer tout mot latin portant un chiffre interne 3/7/9 — a été **écartée** : elle agirait au mauvais endroit (une règle de surface pour un problème de reconnaissance de nom), masquerait des jetons non identifiants et dégraderait la lisibilité sans traiter la cause. La piste retenue pour plus tard est une **normalisation arabizi *en amont* de GLiNER** (replier `7→ح`, `9→ق`, `3→ع` avant l'inférence, pour que le modèle voie une graphie arabe qu'il sait lire), à étudier en même temps que la calibration des seuils. D'ici là, l'arabizi d'un tiers est une limite documentée, et non un échec silencieux.

### Dénominateur variable — ne pas comparer les rappels globaux entre versions

L'ajout du type `ADDRESS` a porté le corpus de **484 à 572 données attendues** (`a_masquer=true`). Le rappel global mesuré en semaine 3, **92,8 %**, est donc une **nouvelle référence** : il ne doit pas se lire comme une progression depuis les 89,9 % obtenus sur 484, car le dénominateur a changé. La seule comparaison honnête à dénominateur constant est **HANDLE : 80/88 → 88/88** (correction des pseudonymes). Chaque fois que la composition du corpus bouge, le rappel global repart d'une nouvelle base ; seules les métriques par type, à périmètre identique, sont comparables d'une mesure à l'autre.

## Suivi

Les trois couches sont implémentées en semaine 3, chacune avec ses tests écrits avant le code à partir des cas aujourd'hui en échec. La mesure du rappel est intégrée au harnais d'évaluation et rejouée à chaque modification.

**Données brutes :** `eval/reports/spike_presidio_semaine1.txt` et `eval/reports/comparaison_presidio_gliner.txt`.
