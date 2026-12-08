# Preuves — FR-D08 : score 0-100, quatre niveaux, explication point par point

- **Exigence :** un score de 0 à 100, quatre niveaux de gravité, et une explication de
  chaque point.
- **Porteur :** B. **Décision :** [ADR-0010](../../adr/0010-analyse-de-fraude.md).
- **Code :** `backend/app/fraud/bareme.py` (`BAREME_FRAUDE_V1`, `_V1_1`, `_V2`,
  `BAREME_DEFAUT`, `EXPLICATIONS`, `signaux_notes`, `niveau`) ; contrat
  `backend/app/contracts_models/fraud.py` (`FraudVerdict`, `FraudSignal`), schéma
  `contracts/jsonschema/fraud_verdict.v1.json`.
- **Commits :** `864b3c7` (contrat), `ff3fa0d` (barème v1), `f794a7c` (v1.1),
  `3b3e04d` (v2), `9c801c1` (v2 par défaut), 2026-12-07.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Score = min(100, somme des points) ; vérifié par le contrat lui-même | `test_score_must_equal_sum_of_points`, `test_score_is_capped_at_100` (`test_fraud_verdict.py`) ; `test_score_is_capped`, `test_no_signal_scores_zero` (`test_fraude_bareme.py`) |
| Quatre niveaux : low < 25 ≤ medium < 50 ≤ high < 75 ≤ critical | `test_levels` |
| Chaque signal compté une fois, avec ses points et sa famille | `test_each_signal_counted_once_in_bar`, `test_duplicate_signal_rejected`, `test_families` |
| Une explication figée par signal, sans donnée personnelle | `test_every_signal_is_scored_and_explained`, `test_explanations_are_pii_free`, `test_explanation_with_cleartext_pii_rejected` |
| Barèmes versionnés, figés, en lecture seule ; `bareme_version` dans chaque verdict | `test_bareme_v1_is_frozen`, `test_points_are_read_only`, `test_bareme_v2_is_v1_1_plus_two_signals`, `test_older_baremes_ignore_new_signals` |
| Aucun champ de contenu dans le verdict | `test_schema_has_no_free_text_fields`, `test_verdict_json_contains_no_message_content` |

## Mesure

Répartition des niveaux au test (120 cas, barème v2), d'après
`eval/reports/resultats_fraude_v1_test_bareme_v2_gabarit_v2.json` :

| Niveau | Fraudes (59) | Légitimes (61) |
|---|---|---|
| critical | 9 | 0 |
| high | 27 | 0 |
| medium | 17 | 10 |
| low | 6 | 51 |

## Verdict : **atteint**

Le score, les quatre niveaux et l'explication point par point sont implémentés,
garantis par le contrat et testés. La justesse du score est une autre question,
mesurée par [FR-D13](../FR-D13/README.md).

## Reproduire

```bash
cd backend
python -m pytest app/fraud/tests/test_fraude_bareme.py app/contracts_models/tests/test_fraud_verdict.py -q
```
