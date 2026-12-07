# Preuves — FR-S72 : trouvailles contributrices et leurs poids

- **Exigence :** montrer quelles trouvailles contribuent au score, et avec quel poids.
- **Porteur :** B (données) ; C (affichage). **Décision :**
  [ADR-0012](../../adr/0012-score-exposition.md).
- **Code :** `contributions[]` du contrat `RiskAssessment` (`risk.py`) ; calcul des
  parts dans `exposition.py` (`_parts`).
- **Commits :** `7f20dc5`, `1da0dd5`, `432e148` (note d'arrondi), 2026-12-07.

## Fonctionnement

Chaque trouvaille retenue apporte :
- son statut et sa confiance ER, sa visibilité et sa fraîcheur ;
- ses types de donnée ;
- l'**entrée dominante** : le scénario, le type, la sensibilité, l'exploitabilité et
  le risque qui ont donné son risque maximal ;
- sa **part du score** (`points`), et sa part dans chaque scénario
  (`per_scenario`).

**Calcul des parts** : part_i = S × w_i / Σw, avec w_i = −ln(1 − r_i). Les parts
sont arrondies au centième par la méthode des plus forts restes, si bien qu'elles
somment exactement à S arrondi. Aucun texte libre : seulement des identifiants
opaques, des codes et des nombres.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Parts = score à ±1, au global et par scénario (contrat) | `test_points_must_sum_to_score_within_one`, `test_scenario_points_must_sum_to_scenario_score` (`test_risk_assessment.py`) ; `test_points_sum_to_the_score` |
| Entrée dominante cohérente, risque recalculable | `test_dominant_entry_must_be_the_maximum`, `test_risk_must_be_recomputable_from_factors` |
| Parts des 10 cas | `test_reference_case_contributions[R01…R10]` (tolérance de 0,011 ; 6 parts décalées d'un centième par la méthode d'arrondi, publiées dans la note du 2026-12-07) |
| Aucun texte libre ; identifiants sans PII | `test_no_free_text_field_in_schema`, `test_cleartext_pii_in_identifiers_is_refused` |
| Statut ER visible pour chaque contribution | `test_only_retained_er_status_and_confidence`, `test_er_below_half_never_enters_and_half_does` |

## Verdict : **atteint** pour la part de B

Les données sont complètes et cohérentes par construction. L'affichage relève de C
(note I-11).

## Reproduire

```bash
cd backend
python -m pytest app/contracts_models/tests/test_risk_assessment.py app/risk/tests -q -k "points or contribution or dominant or free_text"
```
