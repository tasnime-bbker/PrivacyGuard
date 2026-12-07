# Preuves — FR-S74 : plan d'action trié par gain puis effort

- **Exigence :** proposer les actions qui réduisent le plus l'exposition, triées par
  gain puis par effort.
- **Porteur :** B (calcul) ; C (affichage). **Décision :**
  [ADR-0012](../../adr/0012-score-exposition.md).
- **Code :** `actions[]` du contrat ; règles `ACTIONS` du barème ;
  `exposition.py` (`_actions`, `simuler_action`).
- **Commits :** `b63a424`, `1da0dd5`, 2026-12-07.

## Fonctionnement

Le vocabulaire des actions est fermé :

| Action | Effet | Effort |
|---|---|---|
| `changer_mot_de_passe` | type mot de passe neutralisé | faible |
| `demander_dereferencement` | visibilité de 1,0 à 0,7 | faible |
| `supprimer_compte` | trouvaille retirée | moyen |
| `demander_effacement` | trouvaille retirée | élevé |

- **Gain** : chaque action applicable est **simulée**. Son gain vaut S avant −
  S après, recalculé, avec le gain par scénario.
- **Tri** : gain décroissant, effort croissant, puis code et trouvaille.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Actions et gains des 10 cas, départage par l'effort (R07) | `test_reference_case_actions[R01…R10]` |
| Gain = écart recalculé ; retrait = évaluation sans la trouvaille | `test_gain_equals_recomputed_difference`, `test_removal_action_equals_evaluation_without_the_finding` |
| Tri, rangs, doublons, actions sur des trouvailles connues (contrat) | `test_actions_sorted_by_gain_then_effort`, `test_ranks_are_consecutive`, `test_duplicate_action_is_refused`, `test_action_on_unknown_finding_is_refused`, `test_action_gain_must_be_positive` |
| Règles d'application et efforts du barème | `test_action_rules_are_consistent` (`test_bareme_exposition.py`) |

## Limites

- **Saturation.** Quand plusieurs trouvailles critiques se recouvrent, chaque action
  prise seule ne fait gagner qu'environ un point (R10 : 0,99). Le classement devient
  alors peu informatif. Piste : un gain combiné (ADR-0012).
- **Pas de validation humaine.** La première action n'a pas été comparée au choix de
  personnes. La feuille d'annotation est prête (`preparer_risque_v1.py`), mais elle
  n'a pas été utilisée.

## Verdict : **partiel**

Le plan est calculé, trié et vérifié. Il reste deux manques : l'informativité sous
saturation, et l'absence de validation humaine. L'affichage relève de C.

## Reproduire

```bash
cd backend
python -m pytest app/risk/tests -q -k "action or gain"
```
