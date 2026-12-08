# ADR-0012 — Score d'exposition : un score par scénario, explicable et actionnable

- **Statut :** Proposé
- **Date :** 2026-12-07
- **Décideurs :** membre B. Relecture demandée :
  - à A, obligatoire (CODEOWNERS de `backend/app/risk/`) : moteur, dépôt chiffré,
    propositions `published_at`, mode archive et indexation ;
  - à C : contrat I-11 partie risque, affichage, plan d'action, rapport mensuel.
- **Membre porteur :** B
- **Exigences liées :**
  - FR-S70 : score global de 0 à 100 et 5 scénarios ;
  - FR-S71 : risque d'une trouvaille et agrégation avec saturation ;
  - FR-S72 : trouvailles contributrices et leurs poids ;
  - FR-S73 : historique et rapport mensuel ;
  - FR-S74 : plan d'action trié par gain puis effort ;
  - FR-S75 n'est pas traité (priorité C).
- **S'appuie sur :**
  - ADR-0005 : code sous `backend/app/risk/` ;
  - ADR-0007 et ADR-0008 : la confiance de l'ER ;
  - ADR-0011 : la fiche persona apporte les types de donnée ; le filtre FR-S61 est
    réutilisé.

## Contexte et problème

Pour une trouvaille seule, `scorer_risque` donne déjà une gravité. L'utilisateur
veut aussi savoir à quel point il est exposé **dans l'ensemble**, à quoi, à cause de
quelles trouvailles, et quoi faire en premier.

Contraintes :
- le score doit se **justifier** (FR-S72) : chaque point doit pouvoir être rattaché
  à une trouvaille ;
- il doit rester **déterministe** et **sans modèle**, pour les mêmes raisons que
  l'ER : il décide de l'ordre d'action sur des données personnelles ;
- **aucun texte libre** dans la sortie ;
- **aucune catégorie particulière** ne doit compter (FR-S61) ;
- **aucune donnée réelle** n'est disponible pour l'étalonner.

## Options envisagées

1. **Somme pondérée des trouvailles**, plafonnée à 100.
   - Avantage : simple.
   - Inconvénient : linéaire. Dix trouvailles faibles dépassent une pièce
     d'identité exposée, et le plafond aplatit les profils chargés.
2. **Maximum des trouvailles.**
   - Avantage : met en avant la pire.
   - Inconvénient : supprimer une trouvaille secondaire ne change rien au score.
     Le plan d'action perd son sens.
3. **Score appris** (régression, LLM).
   - Inconvénients : aucune donnée étiquetée, résultat inexplicable, non
     déterministe.
4. **Produit de facteurs par trouvaille et par scénario, composition avec
   saturation 1 − Π(1 − r)** (barème `exposition-v1`), sans modèle.

## Décision

**Option 4 retenue.**

### Formule (FR-S71)

Pour une trouvaille retenue i et un scénario s :

```
r(i, s) = min(0,99, max_t [sensibilité(t) × exploitabilité(s, t)] × visibilité × fraîcheur × p_ER)
r(i)    = max_s r(i, s)
S       = 100 × (1 − Π_i (1 − r_i)^α),  α = 1
score   = min(99, ⌊S + 0,5⌋)
```

- **Types t** : celui de la catégorie de la trouvaille, plus ceux que la fiche
  persona lui attribue. Sensibilité et exploitabilité viennent du **même** type : un
  mot de passe et un e-mail présents dans la même trouvaille ne se cumulent pas.
- **Les 5 scénarios** (`usurpation`, `phishing_cible`, `harcelement`, `reputation`,
  `fraude_financiere`) se calculent de la même façon, avec r(i, s).
- **Rétention (Q3)** : `confirmed` ou `to_review`, avec p_ER ≥ 0,50. Puis le filtre
  FR-S61 de B4 écarte les catégories particulières, qui ne sont que comptées
  (`excluded_findings`).

### Poids et justifications

Le barème `exposition-v1` (`backend/app/risk/bareme_exposition.py`) est gelé par
empreinte (`891fb14e…01da3df`). Chaque valeur y est commentée.

- **Sensibilité (§4.8)** :

  | Valeur | Types | Source |
  |---|---|---|
  | 1,0 | mot de passe, pièce d'identité | §4.8 |
  | 0,7 | téléphone | §4.8 |
  | 0,4 | e-mail, employeur, photo | §4.8 |
  | 0,4 | établissement | même nature qu'employeur |
  | 0,4 | coordonnée de type inconnu | moyenne plutôt que pire cas |
  | 0,2 | pseudo, ville | §4.8 |
  | 0,2 | nom, centres d'intérêt, service utilisé | décision Q6 |
  | 0,2 | ancien compte, autre | plancher |

- **Visibilité (§4.8)** :

  | Valeur | Cas |
  |---|---|
  | 1,0 | trouvé par un moteur de recherche, ou page dont l'indexation est connue |
  | 0,7 | page publique |
  | 0,7 | base de fuites (Q5 : consultable mais non indexée) |
  | 0,4 | export ou OAuth (derrière inscription) |
  | 0,3 | archive : valeur réservée, aucun mode ne la produit encore |

- **Fraîcheur (§4.8)** :

  | Valeur | Âge |
  |---|---|
  | 1,0 | moins d'un an |
  | 0,8 | 1 à 3 ans |
  | 0,6 | plus de 3 ans |
  | 1,0 | date inconnue (Q4 : pire cas, avec un indicateur) |

- **Exploitabilité** : une matrice de 15 types × 5 scénarios, sur une échelle à
  5 crans, de 1,0 (« clé directe du scénario ») à 0,2 (« marginal »), avec une
  raison par ligne. C'est la partie la plus subjective du barème : elle n'est
  étalonnée sur rien.
- **Plafond à 0,99** : aucune trouvaille n'est une certitude, ce qui garantit
  S < 100.
- **α = 1** : valeur neutre, à régler plus tard sur le calibrage, avec une nouvelle
  version du barème.
- **Niveaux** : low < 25 ≤ medium < 50 ≤ high < 75 ≤ critical.

### Saturation

1 − Π(1 − r) est concave. Chaque trouvaille ajoutée fait monter le score de moins en
moins, et dix trouvailles faibles ne valent pas une pièce d'identité.

Exemple R03 : dix trouvailles de risque 0,063 donnent 47,8, alors que la somme
linéaire donnerait 63. Le score n'atteint jamais 100.

### Parts exactes (FR-S72)

Part_i = S × w_i / Σw, avec w_i = −α ln(1 − r_i) : c'est la contribution additive
de chaque trouvaille dans l'échelle logarithmique. Les parts sont arrondies au
centième par la **méthode des plus forts restes**. Elles somment donc exactement à
S arrondi, et le contrat exige qu'elles égalent le score à ±1 (note du 2026-12-07
dans `cas_reference_risque_v1.md`).

### Plan d'action (FR-S74)

Quatre actions, chacune avec un effet défini et un effort fixé par le barème :

| Action | Effet | Effort |
|---|---|---|
| changer le mot de passe | type mot de passe neutralisé | faible |
| demander le déréférencement | visibilité de 1,0 à 0,7 | faible |
| supprimer le compte | trouvaille retirée | moyen |
| demander l'effacement | trouvaille retirée | élevé |

- **Gain** : chaque action applicable est **simulée** ; son gain vaut S avant −
  S après, recalculé par le moteur. Les gains par scénario sont donnés aussi.
- **Tri** : gain décroissant, puis effort croissant.
- **Fuite** (`breach_api`) : pas d'effacement, car la base de fuites ne répond pas.

### Contrat (I-11, partie risque)

`RiskAssessment` (`contracts/jsonschema/risk.v1.json`) :
- **aucun texte libre** (codes, nombres, identifiants opaques) ;
- **validateurs de cohérence** : parts = score à ±1, risque recalculable, entrée
  dominante, actions triées, statuts `ok`, `partiel` ou `vide` ;
- **score borné** : 99 au plus, aucun scénario au-dessus du global.

Les 4 scénarios de la fiche persona se rattachent aux 5 du score (Q1).

### Historique (FR-S73)

- **`DepotRisque`** : historique chiffré par le protocole `Chiffreur` de A
  (finalité `risk-assessment-v1`). Seul le propriétaire le lit ou l'exporte ;
  l'effacement est total ; le journal ne contient que des motifs codés.
- **`comparer(avant, apres)`** : écarts global et par scénario, trouvailles
  apparues ou disparues, et un indicateur de changement de barème.
- **`RapportMensuel`** : codes et chiffres seulement. Le déclenchement revient à A
  (A4) et le rendu à C.

## Vérification

- **10 cas de référence calculés à la main** : chaque multiplication est écrite dans
  `eval/reports/cas_reference_risque_v1.md`. Tests golden :
  `test_cas_reference_exposition.py`.
- **Propriétés** (`test_proprietes_exposition.py`, générateur à graine fixe) :
  - le score est borné et n'atteint jamais 100 ;
  - il est monotone : ajouter une trouvaille ou augmenter un facteur ne le fait
    jamais baisser ;
  - la saturation est concave ;
  - il ne dépend pas de l'ordre des trouvailles, et le même calcul rend le même
    résultat ;
  - les parts somment au score ;
  - un gain égale l'écart recalculé ;
  - une catégorie particulière n'a aucun effet ;
  - retirer une trouvaille ne fait jamais monter le score ;
  - la règle de rétention Q3 est respectée.
- **Tests de forme** : contrat (42 tests) et gel du barème (15 tests).
- **Contrôle des 8 paires jumelles** de `risque_profils_v1` (un seul facteur change
  entre A et B ; sens attendu fixé dans le jeu avant tout calcul) : **7 / 8** dans
  le sens attendu. Le seul désaccord, « fiche persona », est attendu (voir plus bas).
  C'est un **contrôle de cohérence conçu par l'auteur du barème, pas une validation
  humaine** (`eval/reports/resultats_risque_v1_jumeaux.md`).

## Limites assumées

- **Pas de validation humaine.** Le classement n'a pas été comparé au jugement de
  personnes : décision du membre B, car le plan d'équipe ne l'exige pas. Le jeu
  (48 profils, 120 paires) et `mesure_risque.py` sont prêts, mais ils n'ont pas été
  lancés.
- **Poids non étalonnés.** Le §4.8 fixe la sensibilité, la visibilité et la
  fraîcheur. L'exploitabilité est un jugement d'auteur, et α n'est pas réglé.
- **Pas de date de publication.** `Finding` n'en porte pas. Sans date, la fraîcheur
  vaut 1,0 (pire cas) et l'indicateur `fraicheur_inconnue` est levé. Proposition
  `published_at` à A (note I-11).
- **Visibilité approximative.** L'indexation d'une page publique n'est connue que si
  l'appelant la fournit, et le mode « archive » n'existe pas encore.
- **Gain d'une action seule sous saturation.** Quand plusieurs trouvailles
  critiques se recouvrent, chacune prise seule ne fait baisser le score que d'un
  point environ :
  - R10 : 0,99 point ;
  - paire jumelle « fuite en plus » : 98 → 99.

  Le classement par gain devient alors peu informatif ; les gains par scénario
  restent lisibles.
- **Sous-estimation voulue (FR-S61).** Une trouvaille qui relève d'une catégorie
  particulière n'entre jamais dans le score, alors qu'elle expose l'utilisateur. On
  préfère sous-estimer plutôt qu'inférer une donnée sensible.
- **Effet de la fiche persona.** Sans fiche, le moteur ne voit que la catégorie et
  le score baisse : la paire jumelle « fiche persona » passe de 57 à 53. Le statut
  `partiel` et l'indicateur `sans_persona` le signalent ; ce n'est pas corrigé.
- **Intégration à faire** : la route `GET /risk`, le vrai chiffreur, la table et le
  déclenchement mensuel relèvent de A ou C.

## Pistes pour une v2 (NON implémentées)

- **Gain combiné** : simuler des ensembles d'actions (par exemple toutes les
  actions sur les trouvailles critiques), pour que le plan reste informatif sous
  saturation.
- **Annotation humaine** avec le jeu déjà prêt (`risque_profils_v1`, feuilles
  produites par `preparer_risque_v1.py`), en commençant par le calibrage, puis une
  mesure unique du test, pré-enregistrée. Ajouter un second annotateur sur
  30 paires pour le kappa de Cohen.
- **Calibrage de α**, et peut-être de l'exploitabilité, sur la partie calibrage
  seulement. Toute modification crée `exposition-v2`.
- **`published_at`, mode archive et indexation** fournis par A, pour remplacer les
  pires cas par des valeurs connues.

## Conséquences

- **Positives :**
  - chaque point du score est rattaché à une trouvaille, un type et un scénario ;
  - le calcul est déterministe et sans modèle, avec un barème gelé ;
  - 10 cas sont vérifiables à la main ;
  - aucun texte libre ni catégorie particulière n'entre dans le score ;
  - l'historique est chiffré et réservé au propriétaire.
- **Négatives :**
  - les poids sont des jugements d'auteur, sans validation humaine ;
  - le score dépend de données que A ne fournit pas encore (date, indexation) ;
  - sous saturation, une action prise seule apporte un gain faible ;
  - deux notions (gravité d'une trouvaille, score d'exposition) coexistent dans
    `app.risk` : le README les distingue.
