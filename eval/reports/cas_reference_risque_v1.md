# Cas de référence du score d'exposition — barème `exposition-v1`

- **Auteur** : Membre B (chantier B5, score de risque).
- **Date** : 2026-12-07, écrit **avant** le moteur de calcul (`app.risk.exposition`
  n'existe pas encore).
- **Exigences** : FR-S70, FR-S71, FR-S72, FR-S74.
- **Usage** : ces dix cas sont les tests « golden » du moteur
  (`backend/app/risk/tests/test_cas_reference_exposition.py`, données dans
  `donnees_exposition.py`). Un écart se corrige dans le moteur. Si un calcul ci-dessous
  est faux, il se corrige ici **et** dans les données de test, avec la raison écrite
  dans ce fichier.
- **Données** : entièrement fictives. Identifiants opaques (`f1`, `f2`…), domaines en
  `.test`, extraits masqués. Aucune personne réelle.
- **Vérification** : chaque cas est calculé à la main ci-dessous. Les résultats ont
  été recoupés par une calculatrice indépendante, écrite à part et hors du dépôt,
  qui n'est pas le moteur.

## Règles appliquées (exposition-v1)

Horloge fixe pour les dix cas : **T = 2026-12-07 12:00 UTC**. α = 1.

1. **Rétention** : statut `confirmed` ou `to_review` **et** p_ER ≥ 0,50. Les
   trouvailles `new`, `rejected`, `archived` et `removed` n'entrent jamais. Toute
   trouvaille repérée par le filtre FR-S61 (`detecter_trouvaille`) est écartée avant
   le calcul. Elle n'est comptée que dans `excluded_findings`.
2. **Types de donnée d'une trouvaille** : le type de sa catégorie (`leaked_password` →
   `mot_de_passe`, `identity` → `identite`, `photo` → `photo`, `contact` →
   `coordonnee`, `old_account` → `ancien_compte`, `other` → `autre`), plus les types
   que la fiche persona lui attribue.
3. **Facteur commun** : f(i) = visibilité × fraîcheur × p_ER.
4. **Risque par scénario** : r(i, s) = min(0,99, max_t [sens(t) × expl(s, t)] × f(i)).
   En cas d'égalité entre deux types, c'est le premier dans l'ordre des types qui
   l'emporte : catégorie d'abord, puis l'ordre de la fiche persona.
5. **Risque global d'une trouvaille** : r(i) = max_s r(i, s). En cas d'égalité, le
   premier scénario dans l'ordre U, P, H, R, F l'emporte.
6. **Agrégation** : S = 100 × (1 − Π(1 − r_i)). Le score entier vaut
   min(99, ⌊S + 0,5⌋).
7. **Parts** : w_i = −ln(1 − r_i) et part_i = S × w_i / Σw. Pour une seule trouvaille,
   la part vaut S.
8. **Gain d'une action** : S avant − S après, calculés sans arrondi puis arrondis au
   centième. Pour chaque scénario, le gain se calcule de la même façon.
9. **Tri des actions** : gain décroissant, puis effort croissant (faible < moyen <
   élevé), puis code, puis trouvaille.
10. **Niveaux** : low < 25 ≤ medium < 50 ≤ high < 75 ≤ critical.

Abréviations des scénarios : **U** usurpation, **P** phishing ciblé, **H**
harcèlement, **R** réputation, **F** fraude financière.

Lignes de la matrice d'exploitabilité utilisées. Les valeurs sont données dans
l'ordre U, P, H, R, F, chacune suivie de sa sensibilité.

| Type | Sens. | U | P | H | R | F |
|---|---|---|---|---|---|---|
| mot_de_passe | 1,0 | 1,0 | 0,6 | 0,4 | 0,6 | 0,8 |
| identite | 1,0 | 1,0 | 0,6 | 0,4 | 0,3 | 1,0 |
| photo | 0,4 | 0,7 | 0,2 | 0,6 | 0,8 | 0,2 |
| coordonnee | 0,4 | 0,4 | 0,8 | 0,8 | 0,2 | 0,5 |
| ancien_compte | 0,2 | 0,6 | 0,4 | 0,3 | 0,6 | 0,3 |
| autre | 0,2 | 0,2 | 0,2 | 0,2 | 0,2 | 0,2 |
| nom | 0,2 | 0,6 | 0,6 | 0,4 | 0,5 | 0,4 |
| email | 0,4 | 0,5 | 1,0 | 0,5 | 0,2 | 0,6 |
| telephone | 0,7 | 0,6 | 0,8 | 1,0 | 0,2 | 0,7 |
| pseudo | 0,2 | 0,6 | 0,4 | 0,6 | 0,5 | 0,2 |
| employeur | 0,4 | 0,5 | 0,9 | 0,5 | 0,7 | 0,6 |

## Synthèse

| Cas | Couvre | Statut | Global | Niveau | U | P | H | R | F | 1re action (gain) |
|---|---|---|---|---|---|---|---|---|---|---|
| R01 | profil vide | vide | 0 | low | 0 | 0 | 0 | 0 | 0 | aucune |
| R02 | fuite de mot de passe seule | ok | 63 | high | 63 | 38 | 25 | 38 | 50 | changer_mot_de_passe (37,80) |
| R03 | beaucoup de trouvailles faibles | ok | 48 | medium | 48 | 35 | 48 | 42 | 19 | demander_effacement f01 (3,51) |
| R04 | trouvaille « à revoir » | ok | 11 | low | 6 | 11 | 11 | 3 | 7 | demander_effacement (11,11) |
| R05 | trouvaille écartée par FR-S61 | ok | 36 | medium | 18 | 36 | 29 | 7 | 22 | demander_effacement (36,00) |
| R06 | date inconnue | ok | 21 | low | 12 | 21 | 12 | 17 | 14 | demander_effacement (21,42) |
| R07 | effet d'une action, départage par l'effort | ok | 21 | low | 19 | 11 | 18 | 21 | 8 | demander_effacement f2 (12,28) |
| R08 | sans fiche persona | partiel | 90 | critical | 90 | 54 | 36 | 27 | 90 | demander_effacement (90,00) |
| R09 | trouvaille ancienne, dominante par scénario | ok | 49 | medium | 29 | 45 | 44 | 11 | 33 | demander_effacement f2 (22,36) |
| R10 | plafond : jamais 100 | ok | 99 | critical | 99 | 84 | 64 | 72 | 99 | changer_mot_de_passe f2 (0,99) |

---

## R01 — profil vide

**Entrées** : aucune trouvaille ; fiche persona fournie, vide.

**Calcul** : Π sur un ensemble vide = 1, donc S = 100 × (1 − 1) = 0.

**Attendu** : statut `vide`, global 0 (`low`), les 5 scénarios à 0 (`low`), aucune
contribution, aucune action, `excluded_findings` 0, `fraicheur_inconnue` 0.

---

## R02 — une fuite de mot de passe seule

**Entrées**

| Id | Catégorie | Mode | Statut | p_ER | Publiée le | Fiche persona |
|---|---|---|---|---|---|---|
| f1 | leaked_password | breach_api | confirmed | 0,9 | 2026-03-01 | email |

**Facteurs**
- Visibilité : `breach_api`, soit **0,7** (Q5).
- Fraîcheur : âge = 281 jours, moins de 365, soit **1,0**.
- f = 0,7 × 1,0 × 0,9 = **0,63**.
- Types : mot_de_passe (sens. 1,0), email (sens. 0,4).

**Risque par scénario**

| Scén. | mot_de_passe : 1,0 × expl | email : 0,4 × expl | max | r = max × 0,63 |
|---|---|---|---|---|
| U | 1,0 × 1,0 = 1,0 | 0,4 × 0,5 = 0,20 | 1,0 (mot_de_passe) | **0,630** |
| P | 1,0 × 0,6 = 0,6 | 0,4 × 1,0 = 0,40 | 0,6 (mot_de_passe) | **0,378** |
| H | 1,0 × 0,4 = 0,4 | 0,4 × 0,5 = 0,20 | 0,4 (mot_de_passe) | **0,252** |
| R | 1,0 × 0,6 = 0,6 | 0,4 × 0,2 = 0,08 | 0,6 (mot_de_passe) | **0,378** |
| F | 1,0 × 0,8 = 0,8 | 0,4 × 0,6 = 0,24 | 0,8 (mot_de_passe) | **0,504** |

r(f1) = max = **0,63**, scénario dominant U, type dominant mot_de_passe.

**Agrégation** (une seule trouvaille, donc S = 100 × r)
- Global : 100 × (1 − 0,37) = **63,0**, arrondi **63**, niveau `high`.
- U : 63,0 → **63** (`high`).
- P : 37,8 → **38** (`medium`).
- H : 25,2 → **25** (`medium`).
- R : 37,8 → **38** (`medium`).
- F : 50,4 → **50** (`high`).

**Parts** : f1 = 63,00, soit Σ = 63,00 = score (±1 ✓). Par scénario, f1 porte tout
(63,00 / 37,80 / 25,20 / 37,80 / 50,40).

**Actions possibles**
- `changer_mot_de_passe` : f1 porte le type mot_de_passe. Elle s'applique.
- `demander_dereferencement` : la visibilité vaut 0,7, pas 1,0. Elle ne s'applique pas.
- `supprimer_compte` : ni ancien_compte ni export/OAuth. Elle ne s'applique pas.
- `demander_effacement` : `breach_api` n'est pas une page qu'on peut faire effacer.
  Elle ne s'applique pas.

**Gain de `changer_mot_de_passe` (rang 1, effort faible)**. Après l'action, la
sensibilité de mot_de_passe passe à 0. Il ne reste que le type email, avec f = 0,63
inchangé.
- U : 0,20 × 0,63 = 0,126.
- P : 0,40 × 0,63 = 0,252.
- H : 0,20 × 0,63 = 0,126.
- R : 0,08 × 0,63 = 0,0504.
- F : 0,24 × 0,63 = 0,1512.
- Global après : max = 0,252, soit S = 25,2. **Gain = 63,0 − 25,2 = 37,80.**
- Gains par scénario :

  | Scén. | Calcul | Gain |
  |---|---|---|
  | U | 63,0 − 12,6 | 50,40 |
  | P | 37,8 − 25,2 | 12,60 |
  | H | 25,2 − 12,6 | 12,60 |
  | R | 37,8 − 5,04 | 32,76 |
  | F | 50,4 − 15,12 | 35,28 |

  Le gain en U (50,40) dépasse le gain global (37,80). C'est normal : le global
  après l'action est porté par P (email).

Exemple JSON complet de ce cas : `docs/contrats/exemples/risk.v1.R02.json`.

---

## R03 — beaucoup de trouvailles faibles (saturation)

**Entrées** : 10 trouvailles identiques, f01 à f10.

| Catégorie | Mode | Statut | p_ER | Publiée le | Fiche persona |
|---|---|---|---|---|---|
| other | public_page (non indexée) | confirmed | 0,75 | 2026-06-01 | pseudo |

**Facteurs (chaque trouvaille)**
- Visibilité : 0,7.
- Fraîcheur : 189 jours, soit 1,0.
- f = 0,7 × 1,0 × 0,75 = **0,525**.
- Types : autre (0,2), pseudo (0,2).

| Scén. | autre : 0,2 × expl | pseudo : 0,2 × expl | max | r = max × 0,525 |
|---|---|---|---|---|
| U | 0,2 × 0,2 = 0,04 | 0,2 × 0,6 = 0,12 | 0,12 (pseudo) | **0,063** |
| P | 0,04 | 0,2 × 0,4 = 0,08 | 0,08 (pseudo) | **0,042** |
| H | 0,04 | 0,2 × 0,6 = 0,12 | 0,12 (pseudo) | **0,063** |
| R | 0,04 | 0,2 × 0,5 = 0,10 | 0,10 (pseudo) | **0,0525** |
| F | 0,04 | 0,2 × 0,2 = 0,04 | 0,04 (égalité : autre) | **0,021** |

r(i) = 0,063. U et H sont à égalité ; U l'emporte. Le type dominant est pseudo.

**Agrégation**
- Global : 0,937² = 0,877969 ; 0,937⁴ = 0,877969² = 0,770830 ;
  0,937⁸ = 0,770830² = 0,594179 ; 0,937¹⁰ = 0,594179 × 0,877969 = 0,521670.
  S = 100 × (1 − 0,521670) = **47,833**, arrondi **48** (`medium`).
- Par scénario :

  | Scén. | Calcul | S | Score |
  |---|---|---|---|
  | U | 1 − 0,937¹⁰ | 47,833 | 48 |
  | P | 1 − 0,958¹⁰ = 1 − 0,651111 | 34,889 | 35 |
  | H | comme U | 47,833 | 48 |
  | R | 1 − 0,9475¹⁰ = 1 − 0,583166 | 41,683 | 42 |
  | F | 1 − 0,979¹⁰ = 1 − 0,808774 | 19,123 | 19 |

- **Saturation** : la somme linéaire des risques vaudrait 10 × 6,3 = 63. Le produit
  donne 47,8. Chaque trouvaille ajoutée pèse moins que la précédente, et le score
  reste loin de 100 tant que chaque risque est faible.

**Parts** : les poids sont égaux, donc chaque trouvaille reçoit 47,833 / 10 = **4,78**.
Σ = 47,8, à 0,2 du score 48 (±1 ✓).

**Actions** : `demander_effacement` pour chacune (public_page). Il n'y a pas de
déréférencement, car la visibilité vaut 0,7.
- Gain d'un effacement : S avec 9 trouvailles = 100 × (1 − 0,937⁹), avec
  0,937⁹ = 0,521670 / 0,937 = 0,556745. S = 44,325.
  **Gain = 47,833 − 44,325 = 3,51.**
- Gains par scénario :

  | Scén. | Calcul | Gain |
  |---|---|---|
  | U | 100 × 0,937⁹ × 0,063 = 3,51 | 3,51 |
  | P | 100 × 0,958⁹ × 0,042 | 2,85 |
  | H | comme U | 3,51 |
  | R | 100 × 0,9475⁹ × 0,0525 | 3,23 |
  | F | 100 × 0,979⁹ × 0,021 | 1,73 |

- Les 10 actions ont le même gain et le même effort. Elles sont triées par
  trouvaille : rang 1 = f01, …, rang 10 = f10.

---

## R04 — une trouvaille « à revoir » (et deux qui n'entrent pas)

**Entrées**

| Id | Catégorie | Mode | Statut | p_ER | Publiée le | Retenue ? |
|---|---|---|---|---|---|---|
| f1 | contact | public_page | to_review | 0,62 | 2024-06-01 | oui (à revoir, p ≥ 0,50) |
| f2 | identity | search_api | to_review | 0,45 | 2026-06-01 | **non** : p < 0,50 |
| f3 | leaked_password | breach_api | rejected | 0,95 | 2026-06-01 | **non** : rejetée |

Fiche persona fournie, sans type pour f1 : une trouvaille à revoir n'alimente pas la
fiche (B4).

**Facteurs de f1**
- Visibilité : 0,7.
- Fraîcheur : 919 jours, entre 365 et 1095, soit **0,8**.
- f = 0,7 × 0,8 × 0,62 = **0,3472**.
- Type : coordonnee (0,4).

| Scén. | 0,4 × expl | r = × 0,3472 |
|---|---|---|
| U | 0,4 × 0,4 = 0,16 | **0,055552** |
| P | 0,4 × 0,8 = 0,32 | **0,111104** |
| H | 0,4 × 0,8 = 0,32 | **0,111104** |
| R | 0,4 × 0,2 = 0,08 | **0,027776** |
| F | 0,4 × 0,5 = 0,20 | **0,069440** |

r(f1) = 0,111104. P et H sont à égalité ; P l'emporte.

**Agrégation** : global 11,11, arrondi **11** (`low`). Scénarios : U 5,56 → **6**,
P **11**, H **11**, R 2,78 → **3**, F 6,94 → **7**.

**Contribution** : `er_status` = `to_review`, `er_confidence` 0,62, part **11,11**.
`excluded_findings` = 0 : f2 et f3 ne sont pas écartées par FR-S61, elles ne sont
simplement pas retenues. Elles n'apparaissent nulle part.

**Action** : `demander_effacement` (public_page, effort élevé). Après l'action, rien
ne reste. **Gain = 11,11.** Gains par scénario : 5,56 / 11,11 / 11,11 / 2,78 / 6,94.

---

## R05 — une trouvaille écartée par FR-S61

**Entrées**

| Id | Catégorie | Mode | Statut | p_ER | Publiée le | Extrait masqué | Fiche persona |
|---|---|---|---|---|---|---|---|
| f1 | contact | public_page | confirmed | 0,92 | 2026-09-01 | « `<USER_PERSON>` au syndicat » | aucune |
| f2 | contact | search_api | confirmed | 0,9 | 2026-01-15 | neutre | email |

**Filtre FR-S61** : l'extrait de f1 contient un terme de lexique-v1 (catégorie
syndicat). f1 est **écartée avant tout calcul** : aucune part, aucune action, aucun
motif publié. `excluded_findings` = **1**. Sans le filtre, f1 aurait ajouté du risque.
Elle n'en ajoute aucun (propriété « catégorie particulière = effet nul »).

**Facteurs de f2**
- Visibilité : search_api, soit **1,0**.
- Fraîcheur : 326 jours, soit **1,0**.
- f = 1,0 × 1,0 × 0,9 = **0,9**.
- Types : coordonnee (0,4), email (0,4).

| Scén. | coordonnee : 0,4 × expl | email : 0,4 × expl | max | r = max × 0,9 |
|---|---|---|---|---|
| U | 0,4 × 0,4 = 0,16 | 0,4 × 0,5 = 0,20 | 0,20 (email) | **0,180** |
| P | 0,4 × 0,8 = 0,32 | 0,4 × 1,0 = 0,40 | 0,40 (email) | **0,360** |
| H | 0,4 × 0,8 = 0,32 | 0,4 × 0,5 = 0,20 | 0,32 (coordonnee) | **0,288** |
| R | 0,4 × 0,2 = 0,08 | 0,4 × 0,2 = 0,08 | 0,08 (égalité : coordonnee) | **0,072** |
| F | 0,4 × 0,5 = 0,20 | 0,4 × 0,6 = 0,24 | 0,24 (email) | **0,216** |

r(f2) = 0,36, scénario dominant P, type email.

**Agrégation** : global **36** (`medium`). Scénarios : U **18**, P **36**, H 28,8 →
**29**, R 7,2 → **7**, F 21,6 → **22**.

**Parts** : f2 = **36,00**.

**Actions**
1. **`demander_effacement`** (search_api, effort élevé). Après l'action, rien ne
   reste : **gain = 36,00**. Gains par scénario : 18,00 / 36,00 / 28,80 / 7,20 / 21,60.
2. **`demander_dereferencement`** (visibilité 1,0, effort faible). Après l'action, la
   visibilité passe à 0,7, donc f = 0,7 × 1,0 × 0,9 = 0,63.
   - Après : U 0,20 × 0,63 = 0,126 ; P 0,40 × 0,63 = 0,252 ; H 0,32 × 0,63 = 0,2016 ;
     R 0,08 × 0,63 = 0,0504 ; F 0,24 × 0,63 = 0,1512.
   - Global après = 25,2. **Gain = 36,0 − 25,2 = 10,80.**
   - Gains par scénario :

     | Scén. | Calcul | Gain |
     |---|---|---|
     | U | 18 − 12,6 | 5,40 |
     | P | 36 − 25,2 | 10,80 |
     | H | 28,8 − 20,16 | 8,64 |
     | R | 7,2 − 5,04 | 2,16 |
     | F | 21,6 − 15,12 | 6,48 |

Le tri se fait par gain d'abord. L'effacement passe donc avant le déréférencement,
malgré son effort plus élevé.

---

## R06 — date de publication inconnue

**Entrées** : f1, other, public_page, confirmed, p_ER 0,85, **sans date**, fiche
persona : employeur.

**Facteurs**
- Visibilité : 0,7.
- Fraîcheur **inconnue** : 1,0 (pire cas, Q4). `freshness_known` = faux et
  `flags.fraicheur_inconnue` = **1**.
- f = 0,7 × 1,0 × 0,85 = **0,595**.
- Types : autre (0,2), employeur (0,4).

| Scén. | autre : 0,2 × expl | employeur : 0,4 × expl | max | r = max × 0,595 |
|---|---|---|---|---|
| U | 0,04 | 0,4 × 0,5 = 0,20 | 0,20 | **0,1190** |
| P | 0,04 | 0,4 × 0,9 = 0,36 | 0,36 | **0,2142** |
| H | 0,04 | 0,4 × 0,5 = 0,20 | 0,20 | **0,1190** |
| R | 0,04 | 0,4 × 0,7 = 0,28 | 0,28 | **0,1666** |
| F | 0,04 | 0,4 × 0,6 = 0,24 | 0,24 | **0,1428** |

**Agrégation** : global 21,42, arrondi **21** (`low`). Scénarios : U 11,9 → **12**,
P **21**, H **12**, R 16,66 → **17**, F 14,28 → **14**. Part de f1 : **21,42**.

**Action** : `demander_effacement`, **gain 21,42**. Gains par scénario : 11,90 /
21,42 / 11,90 / 16,66 / 14,28.

Si la page datait de plus de 3 ans, le score vaudrait 21,42 × 0,6 = 12,85. Faute de
date, on ne sous-estime pas : l'indicateur signale que le score est un majorant.

---

## R07 — effet d'une action : classement et départage par l'effort

**Entrées**

| Id | Catégorie | Mode | Indexée | Statut | p_ER | Publiée le | Fiche persona |
|---|---|---|---|---|---|---|---|
| f1 | old_account | public_page | **oui** | confirmed | 0,9 | 2025-09-01 | pseudo |
| f2 | photo | search_api | — | confirmed | 0,7 | 2023-01-10 | nom |

**f1**
- Visibilité : public_page indexée, soit **1,0**.
- Fraîcheur : 462 jours, soit **0,8**.
- f = 1,0 × 0,8 × 0,9 = **0,72**.
- Types : ancien_compte (0,2), pseudo (0,2).

| Scén. | ancien_compte : 0,2 × expl | pseudo : 0,2 × expl | max | r = × 0,72 |
|---|---|---|---|---|
| U | 0,2 × 0,6 = 0,12 | 0,2 × 0,6 = 0,12 | 0,12 (égalité : ancien_compte) | **0,0864** |
| P | 0,2 × 0,4 = 0,08 | 0,2 × 0,4 = 0,08 | 0,08 (égalité : ancien_compte) | **0,0576** |
| H | 0,2 × 0,3 = 0,06 | 0,2 × 0,6 = 0,12 | 0,12 (pseudo) | **0,0864** |
| R | 0,2 × 0,6 = 0,12 | 0,2 × 0,5 = 0,10 | 0,12 (ancien_compte) | **0,0864** |
| F | 0,2 × 0,3 = 0,06 | 0,2 × 0,2 = 0,04 | 0,06 (ancien_compte) | **0,0432** |

r(f1) = 0,0864. U, H et R sont à égalité ; U l'emporte. Le type dominant est
ancien_compte.

**f2**
- Visibilité : **1,0**.
- Fraîcheur : 1427 jours, plus de 1095, soit **0,6**.
- f = 1,0 × 0,6 × 0,7 = **0,42**.
- Types : photo (0,4), nom (0,2).

| Scén. | photo : 0,4 × expl | nom : 0,2 × expl | max | r = × 0,42 |
|---|---|---|---|---|
| U | 0,4 × 0,7 = 0,28 | 0,2 × 0,6 = 0,12 | 0,28 (photo) | **0,1176** |
| P | 0,4 × 0,2 = 0,08 | 0,2 × 0,6 = 0,12 | 0,12 (nom) | **0,0504** |
| H | 0,4 × 0,6 = 0,24 | 0,2 × 0,4 = 0,08 | 0,24 (photo) | **0,1008** |
| R | 0,4 × 0,8 = 0,32 | 0,2 × 0,5 = 0,10 | 0,32 (photo) | **0,1344** |
| F | 0,4 × 0,2 = 0,08 | 0,2 × 0,4 = 0,08 | 0,08 (égalité : photo) | **0,0336** |

r(f2) = 0,1344, scénario dominant R, type photo.

**Agrégation**

| Portée | Calcul | S | Score |
|---|---|---|---|
| Global | 1 − (1 − 0,0864) × (1 − 0,1344) = 1 − 0,9136 × 0,8656 = 1 − 0,79081216 | 20,9188 | **21** (`low`) |
| U | 1 − 0,9136 × 0,8824 = 1 − 0,80616 | 19,384 | **19** |
| P | 1 − 0,9424 × 0,9496 = 1 − 0,89490 | 10,510 | **11** |
| H | 1 − 0,9136 × 0,8992 = 1 − 0,82151 | 17,849 | **18** |
| R | égal au global | 20,919 | **21** |
| F | 1 − 0,9568 × 0,9664 = 1 − 0,92465 | 7,535 | **8** |

**Parts (global)**
- w1 = −ln 0,9136 = 0,090362 ; w2 = −ln 0,8656 = 0,144332 ; Σw = 0,234695.
- f1 = 20,9188 × 0,090362 / 0,234695 = **8,05**.
- f2 = 20,9188 × 0,144332 / 0,234695 = **12,86**.
- Σ = 20,91 (±1 ✓).

**Actions, avec le calcul de chaque gain**

| Action | Trouvaille | S après | Gain |
|---|---|---|---|
| demander_effacement | f2 | f1 seule : 8,64 | 20,9188 − 8,64 = 12,28 |
| supprimer_compte | f1 (ancien_compte) | f2 seule : 13,44 | 20,9188 − 13,44 = 7,48 |
| demander_effacement | f1 (public_page) | f2 seule : 13,44 | 20,9188 − 13,44 = 7,48 |
| demander_dereferencement | f2 | 17,2351 (voir ci-dessous) | 3,68 |
| demander_dereferencement | f1 | 18,6751 (voir ci-dessous) | 2,24 |

Pour **f2 déréférencée**, f passe de 0,42 à 0,7 × 0,6 × 0,7 = 0,294. Alors
r(f2) = 0,32 × 0,294 = 0,09408 et S = 1 − 0,9136 × 0,90592 = 17,2351.

Pour **f1 déréférencée**, f passe de 0,72 à 0,7 × 0,8 × 0,9 = 0,504. Alors
r(f1) = 0,12 × 0,504 = 0,06048 et S = 1 − 0,93952 × 0,8656 = 18,6751.

**Classement**

| Rang | Action | Trouvaille | Gain | Effort |
|---|---|---|---|---|
| 1 | demander_effacement | f2 | 12,28 | élevé |
| 2 | supprimer_compte | f1 | 7,48 | moyen |
| 3 | demander_effacement | f1 | 7,48 | élevé |
| 4 | demander_dereferencement | f2 | 3,68 | faible |
| 5 | demander_dereferencement | f1 | 2,24 | faible |

Les rangs 2 et 3 ont le même gain. **L'effort les départage** : supprimer le compte
(moyen) passe avant demander l'effacement (élevé).

**Gains par scénario de la première action** (effacement de f2, il ne reste que f1)

| Scén. | Calcul | Gain |
|---|---|---|
| U | 19,384 − 8,64 | 10,74 |
| P | 10,510 − 5,76 | 4,75 |
| H | 17,849 − 8,64 | 9,21 |
| R | 20,919 − 8,64 | 12,28 |
| F | 7,535 − 4,32 | 3,21 |

---

## R08 — sans fiche persona (statut partiel)

**Entrées** : f1, identity, search_api, confirmed, p_ER 0,9, publiée le 2026-10-01
(67 jours). Aucune fiche persona : `types_persona` absent.

**Facteurs**
- f = 1,0 × 1,0 × 0,9 = **0,9**.
- Type : identite seul (sens. 1,0). Sans fiche, aucun type ne s'ajoute.

| Scén. | 1,0 × expl | r = × 0,9 |
|---|---|---|
| U | 1,0 × 1,0 | **0,90** |
| P | 1,0 × 0,6 | **0,54** |
| H | 1,0 × 0,4 | **0,36** |
| R | 1,0 × 0,3 | **0,27** |
| F | 1,0 × 1,0 | **0,90** |

r(f1) = 0,9. U et F sont à égalité ; U l'emporte.

**Résultat**
- Statut **`partiel`**, `flags.sans_persona` = vrai.
- Global **90** (`critical`).
- Scénarios : **90 / 54 / 36 / 27 / 90**.
- Part de f1 : 90,00.

**Actions**
1. `demander_effacement` : **gain 90,00**. Gains par scénario : 90 / 54 / 36 / 27 / 90.
2. `demander_dereferencement` : f passe à 0,7 × 0,9 = 0,63. Global après = 63.
   **Gain = 27,00.** Gains par scénario :

   | Scén. | Calcul | Gain |
   |---|---|---|
   | U | 90 − 63 | 27,00 |
   | P | 54 − 37,8 | 16,20 |
   | H | 36 − 25,2 | 10,80 |
   | R | 27 − 18,9 | 8,10 |
   | F | 90 − 63 | 27,00 |

---

## R09 — trouvaille ancienne, dominante selon le scénario

**Entrées**

| Id | Catégorie | Mode | Statut | p_ER | Publiée le | Fiche persona |
|---|---|---|---|---|---|---|
| f1 | contact | public_page | confirmed | 0,9 | 2021-05-01 | telephone |
| f2 | contact | search_api | confirmed | 0,95 | 2025-08-01 | email |

**f1**
- Âge : 2046 jours, soit fraîcheur **0,6**.
- f = 0,7 × 0,6 × 0,9 = **0,378**.
- Types : coordonnee (0,4), telephone (0,7).

| Scén. | coordonnee : 0,4 × expl | telephone : 0,7 × expl | max | r = × 0,378 |
|---|---|---|---|---|
| U | 0,16 | 0,7 × 0,6 = 0,42 | 0,42 | **0,15876** |
| P | 0,32 | 0,7 × 0,8 = 0,56 | 0,56 | **0,21168** |
| H | 0,32 | 0,7 × 1,0 = 0,70 | 0,70 | **0,26460** |
| R | 0,08 | 0,7 × 0,2 = 0,14 | 0,14 | **0,05292** |
| F | 0,20 | 0,7 × 0,7 = 0,49 | 0,49 | **0,18522** |

r(f1) = 0,2646, scénario dominant H, type telephone.

**f2**
- Âge : 493 jours, soit fraîcheur **0,8**.
- f = 1,0 × 0,8 × 0,95 = **0,76**.
- Types : coordonnee (0,4), email (0,4).
- r : U 0,20 × 0,76 = **0,152** ; P 0,40 × 0,76 = **0,304** ; H 0,32 × 0,76 =
  **0,2432** ; R 0,08 × 0,76 = **0,0608** (égalité : coordonnee) ; F 0,24 × 0,76 =
  **0,1824**.

r(f2) = 0,304, scénario dominant P, type email.

**Agrégation**

| Portée | Calcul | S | Score |
|---|---|---|---|
| Global | 1 − 0,7354 × 0,696 = 1 − 0,5118384 | 48,816 | **49** (`medium`) |
| U | 1 − 0,84124 × 0,848 = 1 − 0,713372 | 28,663 | **29** |
| P | 1 − 0,78832 × 0,696 = 1 − 0,548671 | 45,133 | **45** |
| H | 1 − 0,7354 × 0,7568 = 1 − 0,556551 | 44,345 | **44** |
| R | 1 − 0,94708 × 0,9392 = 1 − 0,889498 | 11,050 | **11** |
| F | 1 − 0,81478 × 0,8176 = 1 − 0,666164 | 33,384 | **33** |

**Parts (global)**
- w1 = −ln 0,7354 = 0,307341 ; w2 = −ln 0,696 = 0,362406 ; Σw = 0,669747.
- f1 = 48,816 × 0,307341 / 0,669747 = **22,40**.
- f2 = **26,41**.

**Lecture** : la trouvaille la plus ancienne (f1, plus de 5 ans) pèse moins au global
mais domine le harcèlement : sa part en H vaut 23,26 contre 21,09 pour f2. La
fraîcheur réduit le risque sans l'effacer.

**Actions**

| Rang | Action | Trouvaille | S après | Gain |
|---|---|---|---|---|
| 1 | demander_effacement | f2 | f1 seule : 26,46 | 48,816 − 26,46 = **22,36** |
| 2 | demander_effacement | f1 | f2 seule : 30,40 | 48,816 − 30,40 = **18,42** |
| 3 | demander_dereferencement | f2 | 42,109 (voir ci-dessous) | **6,71** |

Pour le **déréférencement de f2**, f passe à 0,7 × 0,8 × 0,95 = 0,532. Alors
r(f2) = 0,40 × 0,532 = 0,2128 et S = 1 − 0,7354 × 0,7872 = 42,109.

**Gains par scénario de la première action** (il ne reste que f1)

| Scén. | Calcul | Gain |
|---|---|---|
| U | 28,663 − 15,876 | 12,79 |
| P | 45,133 − 21,168 | 23,96 |
| H | 44,345 − 26,46 | 17,88 |
| R | 11,050 − 5,292 | 5,76 |
| F | 33,384 − 18,522 | 14,86 |

---

## R10 — plafond : deux trouvailles critiques, jamais 100

**Entrées** : fiche persona fournie, sans type ajouté.

| Id | Catégorie | Mode | Statut | p_ER | Publiée le |
|---|---|---|---|---|---|
| f1 | identity | search_api | confirmed | 1,0 | 2026-11-01 |
| f2 | leaked_password | search_api | confirmed | 1,0 | 2026-11-01 |

**Facteurs** : f = 1,0 × 1,0 × 1,0 = **1,0** pour les deux (36 jours).

| Scén. | f1 : identite, 1,0 × expl | r(f1) | f2 : mot_de_passe, 1,0 × expl | r(f2) |
|---|---|---|---|---|
| U | 1,0 | min(0,99 ; 1,0) = **0,99** | 1,0 | **0,99** |
| P | 0,6 | **0,60** | 0,6 | **0,60** |
| H | 0,4 | **0,40** | 0,4 | **0,40** |
| R | 0,3 | **0,30** | 0,6 | **0,60** |
| F | 1,0 | **0,99** | 0,8 | **0,80** |

**Agrégation**

| Portée | Calcul | S | Score |
|---|---|---|---|
| Global | 1 − 0,01 × 0,01 = 0,9999 | 99,99 | ⌊100,49⌋ = 100, puis min(99 ; 100) = **99** (`critical`) |
| U | comme le global | 99,99 | **99** |
| P | 1 − 0,4 × 0,4 | 84,00 | **84** |
| H | 1 − 0,6 × 0,6 | 64,00 | **64** |
| R | 1 − 0,7 × 0,4 | 72,00 | **72** |
| F | 1 − 0,01 × 0,2 | 99,80 | **99** (plafond) |

**Parts** : les poids sont égaux, donc chaque trouvaille reçoit 99,99 / 2 = 49,995,
arrondi **49,99** ou 50,00 selon l'arrondi binaire. La tolérance du test est de
0,011. Σ ≈ 99,99, à 0,99 du score 99 (±1 ✓).

**Actions**

| Rang | Action | Trouvaille | S après | Gain | Effort |
|---|---|---|---|---|---|
| 1 | changer_mot_de_passe | f2 | 99,0 (f2 n'a plus de type exploitable : r = 0) | **0,99** | faible |
| 2 | demander_effacement | f1 | f2 seule : 99,0 | **0,99** | élevé |
| 3 | demander_effacement | f2 | f1 seule : 99,0 | **0,99** | élevé |
| 4 | demander_dereferencement | f1 | 1 − 0,3 × 0,01 = 99,70 | **0,29** | faible |
| 5 | demander_dereferencement | f2 | 1 − 0,01 × 0,3 = 99,70 | **0,29** | faible |

Pour le déréférencement de f1, r(f1) = 0,7.

Les rangs 1 à 3 ont le même gain : l'effort fait passer le mot de passe en premier.
Les rangs 2 et 3 ont le même gain, le même effort et le même code : ils sont triés
par trouvaille.

**Gains par scénario de la première action** (changer le mot de passe de f2 ; il ne
reste que f1)

| Scén. | Calcul | Gain |
|---|---|---|
| U | 99,99 − 99 | 0,99 |
| P | 84 − 60 | 24,00 |
| H | 64 − 40 | 24,00 |
| R | 72 − 30 | 42,00 |
| F | 99,8 − 99 | 0,80 |

**Limite publiée** : quand deux trouvailles critiques se recouvrent, chaque action
prise seule ne fait baisser le global que de 0,99. C'est l'effet voulu de la
saturation : un seul accès suffit à l'attaquant. Mais le classement par gain d'une
action seule devient alors peu informatif. Les gains par scénario (42 points en
réputation pour le mot de passe) restent lisibles. Un gain **combiné** (plusieurs
actions ensemble) est une piste pour une version suivante, hors v1.

---

## Note du 2026-12-07 : arrondi des parts

Ajoutée après l'écriture du moteur (`backend/app/risk/exposition.py`). Les valeurs
d'origine ci-dessus ne sont **pas** modifiées.

**Méthode du moteur : plus forts restes.** Les cas ci-dessus arrondissent chaque
part séparément au centième. Le moteur, lui, répartit S arrondi au centième entre
les trouvailles par la méthode des plus forts restes :

1. il calcule chaque part brute, en centièmes ;
2. il garde la partie entière de chaque part ;
3. il donne les centièmes restants aux plus forts restes. À égalité, c'est l'ordre
   de sortie qui départage : risque décroissant, puis identifiant.

Les parts somment alors **exactement** à S arrondi au centième.

**Pourquoi.** Le contrat `RiskAssessment` exige que la somme des parts égale le score
à ±1. Avec n trouvailles arrondies séparément, l'erreur cumulée peut atteindre
n × 0,005. Sur un profil saturé de plusieurs centaines de trouvailles, elle peut
dépasser 1 point, et le contrat refuserait l'évaluation.

**Garde à 99,99.** Pour la répartition des parts seulement, S est limité à 99,99.
En théorie S < 100, puisque chaque risque est plafonné à 0,99. Mais le calcul
flottant peut rendre 100,0 quand une dizaine de trouvailles sont au plafond.
99,99 est le plus grand centième strictement inférieur à 100. Le score entier
n'est pas concerné : il reste min(99, ⌊S + 0,5⌋).

**Parts qui changent d'un centième** (document → moteur) :

| Cas | Trouvaille | Document | Moteur |
|---|---|---|---|
| R03 | f01 | 4,78 | 4,79 |
| R03 | f02 | 4,78 | 4,79 |
| R03 | f03 | 4,78 | 4,79 |
| R07 | f2 | 12,86 | 12,87 |
| R09 | f2 | 26,41 | 26,42 |
| R10 | f1 | 49,99 | 50,00 |

En R03, par exemple, S = 47,833, soit 4 783 centièmes. Chaque part brute vaut
478,3 centièmes. Chacune reçoit d'abord 478 centièmes, ce qui en laisse 3 à
répartir. Les restes sont tous égaux à 0,3 : ces 3 centièmes vont donc à f01, f02
et f03, les premières dans l'ordre de sortie. Σ = 47,83, au lieu de 47,80 avec
l'arrondi séparé.

Les tests de référence comparent les parts avec une tolérance de 0,011 ; ils
passent avec les deux méthodes. **Aucun score, risque, action ni gain ne change.**
