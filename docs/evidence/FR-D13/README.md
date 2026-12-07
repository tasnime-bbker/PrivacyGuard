# Preuves — FR-D13 : évaluation P/R/F1 sur des messages de fraude et légitimes

- **Exigence :** évaluer la décision « fraude / légitime » sur des jeux de messages de
  fraude et légitimes en français, arabe et anglais ; précision, rappel, F1 ; cible
  **F1 ≥ 0,90**.
- **Porteur :** B. **Décision :** [ADR-0010](../../adr/0010-analyse-de-fraude.md).
- **Jeu :** `eval/datasets/fraude_v1.json`, datasheet `eval/datasets/fraude_v1.md` :
  160 cas synthétiques (80 fraudes, 80 légitimes ; fr, en, ar, arabizi ; 30 % `.eml`),
  40 en calibrage, 120 en test.
- **Script :** `eval/metrics/mesure_fraude.py`.
- **Pré-enregistrement :** `eval/reports/preenregistrement_fraude_v1_test.md` (commit
  `c346b78`).
- **Commits :** `70a2f9d` (jeu et script), `0f86374` et `fc840cf` (options du script),
  `7546811` et `6697c2a` (rapports de calibrage), `c346b78` (pré-enregistrement),
  `f48cebc` (rapport de test), 2026-12-07.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Jeu équilibré, quatre langues, négatifs durs, liens aussi dans les légitimes | `test_size_and_balance`, `test_languages_balanced_in_both_classes`, `test_hard_negatives_present`, `test_legitimate_texts_also_carry_links` (`test_fraude_jeu.py`) |
| Aucune donnée réelle : domaines `.test`, numéros factices, aucun IBAN | `test_only_fictitious_domains`, `test_phone_numbers_are_placeholders`, `test_no_iban`, `test_real_brands_only_in_announced_lookalike_cases` |
| Découpage stratifié, reproductible depuis la graine | `test_split_is_stratified_and_close_to_quarter`, `test_split_is_reproducible_from_seed` |
| Signaux techniques attendus = ceux du vrai `safe_inspect` | `test_expected_technical_signals_match_real_safe_inspect` |
| Métriques exactes, seule la partie demandée est mesurée, aucun texte dans les rapports, refus d'écraser | `test_confusion_and_scores`, `test_only_requested_split_is_measured`, `test_main_writes_reports_without_text`, `test_refuses_to_overwrite_without_force` (`test_fraude_mesure.py`) |
| Le script mesure par défaut la configuration du produit | `test_default_report_name_is_the_preregistered_one` |

## Mesure (partie `test`, exécution unique, 2026-12-07, commit `c346b78`)

Configuration : gabarit v2, barème v2, seuil 50, délai 27 s, `qwen2.5:7b` sur CPU.
Rapport : `eval/reports/resultats_fraude_v1_test_bareme_v2_gabarit_v2.md`.

| | n | Précision | Rappel | F1 |
|---|---|---|---|---|
| **Global** | 120 | 1,000 | 0,610 | **0,758** |
| ar | 29 | 1,000 | 0,800 | 0,889 |
| fr | 31 | 1,000 | 0,667 | 0,800 |
| en | 30 | 1,000 | 0,643 | 0,783 |
| arabizi | 30 | 1,000 | 0,333 | 0,500 |
| `.eml` | 37 | 1,000 | 0,789 | 0,882 |
| texte collé | 83 | 1,000 | 0,525 | 0,689 |

36 vrais positifs, 23 faux négatifs, 0 faux positif, 61 vrais négatifs. La prévision
du pré-enregistrement était un F1 entre 0,75 et 0,85.

Calibrage (40 cas), pour mémoire : F1 0,500 (v1), 0,645 (v1.1), 0,865 (v2, délai
60 s). Détail dans ADR-0010.

## Verdict : **non atteint** (F1 0,758 pour une cible de 0,90 ; écart −0,142)

La précision est parfaite ; le rappel est insuffisant.

## Écart et plan

- **Causes** :
  - 17 faux négatifs sur 23 ont entre 30 et 45 points : une demande forte relevée sans
    second procédé ;
  - arabizi : 10 faux négatifs sur 15 fraudes ;
  - usurpation relevée sur 7 fraudes sur 59 seulement.
- **Pistes v3, non implémentées** : règle « demande forte + un autre signal »,
  translittération de l'arabizi ou modèle plus grand, meilleur relevé de l'usurpation,
  nouveau jeu `fraude_v2`.
- **Toute v3 se mesure sur une nouvelle partie de test** : celle de `fraude_v1` est
  vue. Détail : [ADR-0010, « Écart et plan »](../../adr/0010-analyse-de-fraude.md#écart-et-plan).

## Reproduire

```bash
cd backend
python -m pytest app/fraud/tests/test_fraude_jeu.py app/fraud/tests/test_fraude_mesure.py -q
cd ..
python eval/metrics/mesure_fraude.py --split calibrage --limite 4 --out <préfixe d'essai>
```

La partie `test` ne se remesure pas pour publier un nouveau chiffre (règle du
pré-enregistrement).
