# Preuves — FR-S71 : risque d'une trouvaille et agrégation avec saturation

- **Exigence :** risque d'une trouvaille = sensibilité × visibilité × fraîcheur ×
  confiance ER × exploitabilité, agrégé avec saturation. Les poids indicatifs sont
  ceux du cahier des charges §4.8.
- **Porteur :** B. **Décision :** [ADR-0012](../../adr/0012-score-exposition.md).
- **Code :** `backend/app/risk/bareme_exposition.py` (constantes justifiées, empreinte
  `891fb14e…01da3df`) et `backend/app/risk/exposition.py`.
- **Commits :** `b63a424` (barème gelé), `33e5086` (cas de référence), `1f24d0b`
  (tests), `1da0dd5` (moteur), 2026-12-07.

## Fonctionnement

r(i, s) = min(0,99, max_t [sensibilité(t) × exploitabilité(s, t)] × visibilité ×
fraîcheur × p_ER).

- **Types** : la catégorie de la trouvaille, plus les types que la fiche persona lui
  attribue.
- **Sensibilité, visibilité, fraîcheur** : les valeurs du §4.8. Une fuite vaut 0,7
  en visibilité (Q5). Une date inconnue vaut 1,0 et lève un indicateur (Q4).
- **Rétention (Q3)** : `confirmed` ou `to_review`, avec p_ER ≥ 0,50. Le filtre
  FR-S61 de B4 écarte les catégories particulières.
- **Saturation** : S = 100 × (1 − Π(1 − r_i)).

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Valeurs du §4.8 et des décisions Q3 à Q6, barème complet | `test_sensitivity_follows_spec_and_q6`, `test_visibility_follows_spec_and_q5`, `test_freshness_follows_spec_and_q4`, `test_retention_follows_q3`, `test_every_type_has_a_sensitivity_and_a_full_exploitability_row` (`test_bareme_exposition.py`) |
| Barème gelé : toute modification crée une version | `test_bareme_v1_is_frozen` |
| Chaque multiplication des 10 cas | `test_reference_case_contributions[R01…R10]` ; calculs dans `eval/reports/cas_reference_risque_v1.md` |
| Risque recalculable depuis ses facteurs (contrat) | `test_risk_must_be_recomputable_from_factors`, `test_risk_is_capped_at_0_99` |
| Saturation concave, jamais 100 | `test_saturation_is_concave`, `test_score_never_reaches_100` |
| Ordre indifférent, déterminisme | `test_result_does_not_depend_on_input_order`, `test_same_input_gives_same_output` |
| Rétention Q3 ; une catégorie particulière n'a aucun effet | `test_non_retained_status_never_enters`, `test_er_below_half_never_enters_and_half_does`, `test_special_category_finding_has_no_effect` |
| Refus : trouvaille d'un autre utilisateur, date naïve | `test_finding_of_another_user_is_refused`, `test_naive_publication_date_is_refused` |

## Mesure

Paires jumelles (chacune isole un facteur) : fraîcheur, visibilité, indexation,
certitude, type de donnée, trouvaille en plus et fuite en plus sont **toutes** dans
le sens attendu (`eval/reports/resultats_risque_v1_jumeaux.md`). C'est un contrôle
de cohérence de l'auteur, pas une validation humaine.

## Verdict : **partiel**

La formule est complète et vérifiée à la main et par les propriétés. Il reste
quatre manques :
- `Finding` n'a **pas de date de publication** : en production, la fraîcheur vaut
  1,0 (pire cas) tant que A ne fournit pas `published_at` ;
- l'indexation et le mode archive ne sont pas fournis ;
- l'exploitabilité et α ne sont pas étalonnés ;
- le classement n'a pas été validé par des humains.

## Reproduire

```bash
cd backend
python -m pytest app/risk/tests/test_bareme_exposition.py app/risk/tests/test_cas_reference_exposition.py app/risk/tests/test_proprietes_exposition.py -q
```
