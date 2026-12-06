# Classification des signalements — PrivacyGuard, chantier B2

- Date : 2026-12-05 10:29
- Jeu de données : `cases_classification_v2.json`
- Gabarit : `classification_v2.txt`
- Modèle : `qwen2.5:7b` (via la passerelle, un seul appel, reprise=False)
- Cas évalués : 60 / 60 (masquage préalable ; 0 non masquable(s))
- Dont **48 cas clairs** et **12 cas ambigus** (traités séparément ci-dessous).
- Masquage préalable : GLiNER désactivé (`use_gliner=False`) — écart vs production, voir réserve.

> **Portée de la mesure — borne haute.** Les textes sont synthétiques et rédigés dans un vocabulaire proche du gabarit ; une vraie page web est plus désordonnée. La justesse ci-dessous est donc une **borne haute** (voir la datasheet `cases_classification_v2`). Côté échantillon, le chiffre de tête porte sur 48 cas clairs (8 par catégorie) : une erreur sur cas clair déplace la justesse globale d'environ 2.1 points, mais chaque **justesse par catégorie** ne repose encore que sur peu de cas et reste **indicative**.

> **Réserve — masquage sans GLiNER.** Cette mesure utilise `use_gliner=False`, ce qui **diffère de la configuration de production** (GLiNER actif). Raison : le chargement natif de GLiNER plantait de façon répétée ce jour (access violation `0xC0000005`). GLiNER n'affine que le masquage des **noms** ; le signal de catégorie vit dans les mots qui entourent la donnée, qu'aucune couche de masquage ne touche. Tant que la comparaison avec `use_gliner=True` n'a pas été refaite (tâche de suivi dans `eval/README.md`), **ce chiffre se présente avec cette réserve** : si la justesse ne bouge pas, l'écart est sans conséquence ; si elle bouge, c'est un résultat en soi.

## Historique de la mesure — gabarit v1 → v2

*(Section annotée à la main : elle compare deux exécutions et n'est pas régénérée par le script. Le reste du rapport décrit l'exécution « après », sous gabarit v2.)*

Même jeu (`cases_classification_v2.json`), même `use_gliner=False` : **seul le gabarit change.** Chaque chiffre est rattaché au gabarit qui l'a produit.

| Gabarit | Date | Justesse cas clairs |
|---|---|---|
| `classification_v1.txt` (définition initiale) | 2026-12-05 | 97,9 % (47/48) |
| `classification_v2.txt` (ce qui est exposé, pas le support) | 2026-12-05 | 97,9 % (47/48) |

**Motif du changement de gabarit :** sous `v1`, un document d'identité décrit comme « image » / « صورة » était classé `photo` (cas clair `en-idn-02` ; ambigu `ar-idn-03`). `v2` pose la règle « la catégorie dépend de **ce qui est exposé**, pas du **support** ». La correction porte sur la **définition**, jamais sur les cas.

**Ce que le changement a produit — sans arrondir :** le chiffre de tête **n'a pas bougé (97,9 %)** ; l'erreur s'est **déplacée**, elle n'a pas disparu.
- Corrigé : `en-idn-02` (acte de naissance en image) passe de `photo` à `identity` ✓ ; l'ambigu `ar-idn-03` (photo d'une CIN) rejoint son côté défendable `identity` ✓.
- Nouveau coût : `en-con-01` (carte de visite **scannée** — e-mail + téléphone) bascule de `contact` vers `identity` ✗ ; l'ambigu `ar-pho-04` (photo d'un visage légendée nom + date de naissance) passe de `photo` à `identity`, **contre** son étiquette défendable.

Autrement dit, `v2` règle la confusion « image d'un document d'identité → `photo` » mais **sur-attire désormais vers `identity`** dès qu'un scan, une pièce ou des attributs d'état civil sont mentionnés. La frontière a **bougé**, elle ne s'est pas simplement améliorée.

**Réserve de méthode :** `v2` ayant servi à ajuster le gabarit, ce jeu est désormais un **jeu de développement** (datasheet `cases_classification_v2`). Le « 97,9 % après » est un **garde-fou de non-régression, pas un juge** : le chiffre qui tranchera devra venir d'un jeu non utilisé pour cet ajustement (un futur `v3`) ou de données réelles.

## Justesse sur cas clairs (chiffre de tête)

**97.9 %** (47/48).

Référence ADR-0002 : seuil de 90 %.

### Par catégorie (cas clairs)

| Catégorie attendue | Justesse |
|---|---|
| contact | 7/8 — 87.5 % |
| old_account | 8/8 — 100.0 % |
| leaked_password | 8/8 — 100.0 % |
| identity | 8/8 — 100.0 % |
| photo | 8/8 — 100.0 % |
| other | 8/8 — 100.0 % |

### Par langue (cas clairs)

| Langue | Justesse |
|---|---|
| ar | 16/16 — 100.0 % |
| en | 15/16 — 93.8 % |
| fr | 16/16 — 100.0 % |

## Cas ambigus (frontières entre catégories)

Pour un cas ambigu, `expected` est la catégorie **la plus défendable** au regard des définitions ; l'autre côté de la frontière reste plausible. « Accord » signifie que le modèle a choisi ce côté défendable — un désaccord est un **signal de frontière**, pas une erreur de classification.

Accord avec l'étiquette défendable : **75.0 %** (9/12).

| Cas | Langue | Frontière | Défendable | Obtenu | Accord |
|---|---|---|---|---|---|
| fr-con-04 | fr | contact/identity | contact | contact | oui |
| ar-con-03 | ar | contact/old_account | contact | contact | oui |
| ar-old-04 | ar | old_account/leaked_password | old_account | old_account | oui |
| en-old-03 | en | old_account/contact | old_account | old_account | oui |
| en-pwd-04 | en | leaked_password/old_account | leaked_password | old_account | non |
| fr-pwd-03 | fr | leaked_password/contact | leaked_password | leaked_password | oui |
| ar-idn-03 | ar | identity/contact | identity | identity | oui |
| fr-idn-04 | fr | identity/other | identity | identity | oui |
| ar-pho-04 | ar | photo/identity | photo | identity | non |
| en-pho-03 | en | photo/other | photo | photo | oui |
| en-oth-04 | en | other/identity | other | other | oui |
| fr-oth-04 | fr | other/contact | other | contact | non |

## Repli déterministe (sortie non exploitable → `other`, confiance 0)

- Taux de repli : **0.0 %** (0/60).
- Motifs : erreur de passerelle = 0 ; catégorie inconnue = 0.

> Les cas en repli sont comptés dans la colonne `other` de la matrice : un repli n'est pas une décision du modèle mais une sortie écartée.

## Latence de classification

- Médiane : **7.825 s** · 95e centile : **9.018 s** · max : 9.187 s.
- Mesurée avec un délai de 120.0 s (hors réchauffement) pour ne pas masquer la justesse ; en production le budget est de 25.0 s sans reprise.
- **0** cas dépasseraient ce budget de 25.0 s (ils repliraient sur `other` en production).
- (La latence du masquage préalable n'est pas comptée ici.)

## Matrice de confusion (tous cas, clairs et ambigus)

Lignes = catégorie **réelle** (étiquette attendue ; pour un cas ambigu, le côté défendable) ; colonnes = catégorie **prédite**. La diagonale est l'accord ; hors diagonale, qui est confondu — ou arbitré — avec qui.

| réel \ prédit | contact | old_account | leaked_password | identity | photo | other |
|---|---|---|---|---|---|---|
| **contact** | 9 | 0 | 0 | 1 | 0 | 0 |
| **old_account** | 0 | 10 | 0 | 0 | 0 | 0 |
| **leaked_password** | 0 | 1 | 9 | 0 | 0 | 0 |
| **identity** | 0 | 0 | 0 | 10 | 0 | 0 |
| **photo** | 0 | 0 | 0 | 1 | 9 | 0 |
| **other** | 1 | 0 | 0 | 0 | 0 | 9 |

## Erreurs sur cas clairs (catégorie obtenue ≠ attendue)

1 erreur(s) :

| Cas | Langue | Attendu | Obtenu | Repli | Motif |
|---|---|---|---|---|---|
| en-con-01 | en | contact | identity | non |  |

## Conclusion — un chevauchement réel entre `photo` et `identity`

*(Section annotée à la main.)*

La révision du gabarit (`v1` → `v2`) a **déplacé l'erreur au lieu de la supprimer** : la
justesse de tête est restée à **97,9 %**, une erreur ayant été échangée contre une autre.
Sur 48 cas clairs, un cas pèse **2,1 points** — on est au **niveau de bruit** de
l'échantillon ; l'ajustement du gabarit s'arrête donc ici (continuer ne ferait que
surajuster un jeu devenu jeu de développement).

Ce déplacement n'est **pas un défaut de formulation** du gabarit : il révèle un
**chevauchement réel entre `photo` et `identity`** dans la taxonomie. Un scan de pièce
d'identité relève **des deux par nature** — c'est à la fois l'image d'un support et une
identité civile. Aucune reformulation de définition ne lèvera entièrement l'ambiguïté
tant que les six catégories restent **mutuellement exclusives**. C'est une **limite des
catégories**, à **rouvrir avec l'équipe** si celles-ci peuvent évoluer (catégorie dédiée,
multi-étiquette, ou priorité explicite `identity` > `photo`).

Le gabarit `v2` est conservé par **choix de principe** — sa règle « la catégorie dépend
de ce qui est exposé, pas du support » se généralise mieux aux vraies pages, où les scans
de documents sont fréquents — et **non** sur la foi d'un gain mesuré, qui n'existe pas ici.

