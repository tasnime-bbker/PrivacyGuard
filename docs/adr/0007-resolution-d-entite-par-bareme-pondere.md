# ADR-0007 — Résolution d'entité par barème pondéré explicite (sans modèle)

- **Statut :** Proposé (à valider par l'équipe)
- **Date :** 2026-12-05
- **Décideurs :** B (porteur), A / C informés
- **Membre porteur :** B
- **Exigence liée :** FR-xxx (résolution d'entité / désambiguïsation d'homonymes)

## Contexte et problème

Un signalement trouvé au nom de l'utilisateur peut concerner **un homonyme**. Trancher
entre « c'est bien l'utilisateur » et « c'est un homonyme » déclenche des actions
**irréversibles** (p. ex. une demande de suppression). La décision doit donc être
**explicable** (« confirmé parce que l'e-mail correspond exactement et que
l'établissement cité est celui déclaré ») et **reproductible**. Les données disponibles
sont **six identités synthétiques** (une cible, cinq homonymes du même nom) réparties sur
220 captures étiquetées.

## Options envisagées

1. **Modèle de langage (LLM).** Souple, mais **ni explicable ni reproductible** à la
   granularité exigée pour une action irréversible, et coûteux. Rejeté pour ce rôle.
2. **Modèle entraîné (classifieur ajusté).** Séduisant, mais **six identités
   synthétiques générées par nous ne sont pas des données d'entraînement** : un modèle
   ajusté dessus apprendrait les **habitudes du générateur**, pas la réalité. Prématuré.
3. **Barème pondéré explicite.** Des critères observables, un **poids par critère**, une
   **somme**. Poids **posés par raisonnement**, documentés, puis **évalués** sur les
   fixtures. Explicable et reproductible par construction.

## Décision

Option retenue : **le barème pondéré explicite (option 3), sans aucun modèle.**

- **Critères et poids** (barème v1, détaillé dans
  [`backend/app/er/README.md`](../../backend/app/er/README.md)) : `email_exact` 0,80,
  `phone_exact` 0,80, `address_exact` 0,50, `handle_exact` 0,50, `employer_exact` 0,25,
  `school_exact` 0,25, `city_exact` 0,10, `name_present` **0,00**. Un identifiant **lié à
  une seule identité** porte la masse ; le **nom, partagé par tous les homonymes, pèse
  zéro** — il ne départage rien.
- **Bandes :** score ≥ 0,85 → confirmé ; 0,50–0,85 → soumis à l'utilisateur ; < 0,50 →
  rejeté.
- **Coûts d'erreur asymétriques.** Un identifiant unique seul (0,80) place en
  **« à revoir »**, pas en « confirmé ». Non parce que l'e-mail serait faible, mais parce
  qu'une **confirmation à tort** peut viser les données d'un **tiers**, tandis qu'un
  « à revoir » à tort coûte **un clic**. Le défaut penche vers l'erreur la moins chère :
  la confirmation exige une **corroboration**.
- **« Score borné », pas « probabilité ».** Le nombre rendu est une **somme de poids
  plafonnée à 1,0**. Le contrat `ErScore` nomme le champ `probability` (inchangé), mais
  ce score **n'est calibré sur rien** : **0,80 ne signifie pas « 80 % de chances »**. La
  documentation et les explications destinées à l'interface emploient le mot **score**.
- **Discipline PII.** Le module lit le texte **en clair** (comparer un e-mail exige
  l'e-mail). Il obéit à la **même règle que le masquage** : aucune valeur en clair dans
  les journaux ni dans les explications rendues à l'interface (vérifié par un test sur le
  modèle de `test_mapping_stays_in_memory`).

## Conséquences

- **Positives :**
  - Décision **explicable** (liste des critères + poids) et **reproductible** (déterministe).
  - Évaluation sur les 220 fixtures (`eval/reports/resultats_er_v1.md`) : **0 fausse
    confirmation sur homonyme** (l'erreur coûteuse), **0 vrai utilisateur rejeté à tort**
    (100 % de rappel), bande **« à revoir » à 10,5 %** (23/220) — charge humaine
    gérable. Les critères discriminants ne s'allument que chez le vrai utilisateur ; le
    nom s'allume partout mais pèse zéro.
- **Négatives / compromis :**
  - Les poids sont **posés à la main** : pas d'optimisation, chaque changement est une
    décision documentée.
  - Fixtures **synthétiques**, **un seul nom partagé** : la séparation parfaite des
    homonymes tient en partie à ce que le générateur donne à chacun des identifiants
    distincts. Chiffre à confronter plus tard à des **données réelles**.
  - La taille de la bande « à revoir » est à **surveiller** : si elle avale une grande
    part des vrais signalements, l'automatisation perd son intérêt → rediscuter les poids.
- **Suivi :**
  - Contrat `ErScore` (`contracts_models`) **réutilisé tel quel**, aucun changement de
    schéma.
  - **Mémoire des réponses utilisateur** (`backend/app/er/decisions.py`) : la réponse à
    un « à revoir » est conservée (clé `(user_id, content_hash)`, **sans PII**) pour ne
    pas resoumettre la même page. Ces réponses sont, à terme, des **données étiquetées
    par de vrais utilisateurs** — c'est-à-dire la **condition** qui permettrait de
    remplacer un jour le barème par un **modèle ajusté**. **Le barème n'est pas un
    pis-aller : c'est le point de départ d'une boucle.** Ce remplacement, s'il a lieu,
    fera l'objet d'un **ADR à part**.

## Statuts possibles

`Proposé` → `Accepté` → `Déprécié` / `Remplacé par ADR-00XX` (futur modèle ajusté).

---
> Décision propre au lot B (module `backend/app/er/`). Ne touche pas `contracts/` : le
> contrat `ErScore` préexistant est réutilisé sans modification.
