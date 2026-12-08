# Preuves — FR-P04 : choix du type de faux message et du niveau

- **Exigence :** proposer à l'utilisateur un faux message d'hameçonnage parmi
  8 types (colis, banque fictive, support technique, offre d'emploi, réseau
  social, remboursement, fausse facture, code QR), à un niveau de difficulté de 1
  (grossier) à 5 (soigné), adapté à ce que l'on sait de lui.
- **Porteur :** B. **Décision :**
  [ADR-0013](../../adr/0013-moteur-de-simulation.md).
- **Code :** `backend/app/simulation_engine/` : `gabarits/simulation_fr.json` et
  `simulation_en.json` (80 modèles de messages), `gabarits.py`, `selection.py`,
  `moteur.py`.
- **Commits :** `ee95af1` (contrat I-12), `e609336` (modèles gelés), `f3c3942`
  (moteur et sélection).

## Fonctionnement

- **Modèles de messages fixes** : un par type, par niveau et par langue (FR, EN).
  Version `simulation-v1`, gelée par empreinte : changer un mot exige une nouvelle
  version. Plus le niveau monte, moins il y a d'indices et plus le message est
  personnalisé (aucune donnée de l'utilisateur au niveau 1).
- **Choix du type** (`selectionner`) : un type n'est proposé que si :
  - les données qu'il cite existent dans le profil **et** l'utilisateur a coché
    leur usage ;
  - sa condition est remplie (par exemple, le remboursement suppose un service
    d'achat en ligne).
- **Tri** : score d'exposition du scénario lié (ADR-0012), puis ordre fixe des
  8 types. Harcèlement, réputation et proches de l'utilisateur ne servent jamais.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| 8 types × 5 niveaux × 2 langues présents, même structure dans les deux langues | `test_every_type_and_level_present`, `test_same_tokens_and_clues_in_both_languages` (`test_gabarits_simulation.py`) |
| Modèles gelés : toute modification est détectée | `test_version_and_frozen_fingerprint`, `test_fingerprint_detects_any_change` |
| Moins d'indices quand le niveau monte ; aucune donnée personnelle au niveau 1 | `test_fewer_clues_as_difficulty_rises`, `test_tokens_level_one_none_level_five_some` |
| Un type n'utilise que des données présentes et autorisées | `test_selected_types_only_use_present_and_allowed_tokens`, `test_present_but_not_allowed_token_excludes_the_type`, `test_allowed_but_absent_token_excludes_the_type` (`test_selection_scenario.py`) |
| Tri par score puis ordre fixe ; résultat déterministe | `test_sorted_by_b5_score_then_fixed_order`, `test_deterministic_and_independent_of_input_order` |
| Harcèlement, réputation et proches ne comptent jamais | `test_harassment_reputation_and_relations_never_matter` |

Mesure : les 200 messages réels de `eval/reports/resultats_simulation_v1.md`
couvrent les 8 types et les 5 niveaux ; tous sont produits sans erreur.

## Limites

- Choix du niveau initial laissé à l'appelant (voir FR-P10 pour son évolution).
- Les textes restent proches d'un message à l'autre : le modèle de langage
  n'apporte qu'un objet et une accroche, et seulement dans 53 messages sur 200
  (voir FR-P06).
- Français et anglais seulement.

## Verdict : **atteint** (côté moteur)

L'affichage du choix et la route qui l'appelle relèvent de A et C.

## Reproduire

```bash
cd backend
python -m pytest app/simulation_engine/tests/test_gabarits_simulation.py app/simulation_engine/tests/test_selection_scenario.py -q
```
