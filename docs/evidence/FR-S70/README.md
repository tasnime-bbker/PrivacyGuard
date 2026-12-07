# Preuves — FR-S70 : score global et scores par scénario

- **Exigence :** un score d'exposition global de 0 à 100 et un score pour chacun des
  5 scénarios : usurpation, phishing ciblé, harcèlement, atteinte à la réputation,
  fraude financière.
- **Porteur :** B (calcul et contrat) ; A (route `GET /risk`) ; C (affichage).
  **Décision :** [ADR-0012](../../adr/0012-score-exposition.md).
- **Code :**
  - `backend/app/risk/exposition.py` (`evaluer_risque`) ;
  - barème `backend/app/risk/bareme_exposition.py` (`exposition-v1`) ;
  - contrat `backend/app/contracts_models/risk.py` (`RiskAssessment`, `RiskScenario`,
    `RiskLevel`), schéma `contracts/jsonschema/risk.v1.json`.
- **Commits :**
  - `7f20dc5` : contrat ;
  - `b63a424` : barème ;
  - `33e5086` : cas de référence ;
  - `1f24d0b` : tests écrits avant le moteur ;
  - `1da0dd5` : moteur ;
  - `432e148` : note d'arrondi.

  Tous datés du 2026-12-07.

## Fonctionnement

- **Score global** : S = 100 × (1 − Π(1 − r_i)), où r_i est le risque maximal de la
  trouvaille i sur les 5 scénarios. Le score entier vaut min(99, arrondi(S)). Il
  n'atteint jamais 100, puisque chaque risque est plafonné à 0,99.
- **Scénarios** : chacun a son propre score, avec la même composition appliquée à
  r(i, s). Aucun ne dépasse le global.
- **Niveaux** : low < 25 ≤ medium < 50 ≤ high < 75 ≤ critical.
- **Correspondance avec la fiche persona** : les 4 scénarios de la fiche se
  rattachent aux 5 du score dans le barème (Q1).

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| 5 scénarios, dans l'ordre, niveaux cohérents | `test_five_scenarios_of_fr_s70`, `test_level_thresholds`, `test_level_must_match_global_score`, `test_scenarios_must_be_the_five_in_order` (`test_risk_assessment.py`) |
| Jamais 100, aucun scénario au-dessus du global | `test_score_100_is_refused`, `test_scenario_score_above_global_is_refused` ; `test_score_never_reaches_100`, `test_scores_are_bounded_and_valid_contracts` (`test_proprietes_exposition.py`) |
| Scores des 10 cas calculés à la main | `test_reference_case_scores[R01…R10]` (`test_cas_reference_exposition.py`) |
| Sans fiche persona : statut `partiel` | `test_without_persona_status_is_partial`, `test_partial_status_goes_with_sans_persona` |
| Monotonie : ajouter une trouvaille ou un facteur ne fait jamais baisser | `test_adding_a_retained_finding_never_lowers_any_score`, `test_raising_one_factor_never_lowers_the_score` |

## Mesure

**Contrôle de cohérence des paires jumelles** : un seul facteur change entre les
deux profils, et le sens attendu est fixé dans le jeu avant tout calcul. **7 / 8**
paires sont dans le sens attendu. Le seul désaccord, « fiche persona », est attendu
et expliqué dans [ADR-0012](../../adr/0012-score-exposition.md).

C'est un contrôle conçu par l'auteur du barème, **pas une validation humaine**
(`eval/reports/resultats_risque_v1_jumeaux.md`). Le classement n'a pas été comparé
à un jugement humain : le jeu `risque_profils_v1` et `mesure_risque.py` sont prêts
mais n'ont pas été lancés.

## Verdict : **partiel**

Le calcul, le contrat et les tests sont faits pour la part de B. Il reste trois
manques :
- pas de route `GET /risk` (A) ni d'affichage (C) ;
- aucune validation humaine du classement ;
- des poids d'exploitabilité non étalonnés.

## Reproduire

```bash
cd backend
python -m pytest app/risk/tests app/contracts_models/tests/test_risk_assessment.py -q
cd .. && python eval/metrics/mesure_risque.py --jumeaux --out <préfixe d'essai>
```
