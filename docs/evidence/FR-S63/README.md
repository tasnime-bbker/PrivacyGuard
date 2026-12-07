# Preuves — FR-S63 : vue « attaquant en 5 minutes »

- **Exigence :** montrer à l'utilisateur les scénarios d'attaque que ses attributs
  exposés rendent possibles.
- **Porteur :** B (règles et données) ; C (rendu et traductions). **Décision :**
  [ADR-0011](../../adr/0011-fiche-persona.md).
- **Code :** `backend/app/persona/vue_attaquant.py` (`scenarios_attaquant`) ; champ
  `scenarios[]` du contrat I-11 (`AttackerScenarioCode` : `usurpation_identite`,
  `hameconnage_cible`, `reinitialisation_compte`, `harcelement`).
- **Commits :** `3b87ea4`, `b2a8f56`, `682388b` (garde d'espacement des phrases),
  2026-12-07.

## Fonctionnement

Règles déterministes : chaque scénario se déclenche sur une combinaison de types
d'attributs présents et liste les types qui le déclenchent. Chaque scénario a **une**
phrase d'explication figée en français, sans aucune donnée de l'utilisateur ; C la
traduit par `code`.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Règles de déclenchement des 4 scénarios | `test_scenario_rules`, `test_scenarios_list_the_kinds_that_trigger_them` (`test_persona_vues.py`) |
| Une phrase figée par scénario, portée par la fiche | `test_phrases_are_fixed_one_per_scenario`, `test_sheet_carries_the_scenarios` |
| Contrat : 4 codes, au moins un type par scénario, pas de doublon, pas de PII dans l'explication | `test_four_scenario_codes`, `test_scenario_needs_at_least_one_attribute_kind`, `test_sheet_refuses_duplicate_scenarios_and_negative_exclusions`, `test_cleartext_pii_in_explanation_is_refused` (`test_persona_sheet.py`) |
| Phrases figées correctement espacées | `test_fixed_phrase_spacing`, `test_no_glued_string_join_in_sources` (`test_persona_phrases.py`) |

## Mesure

Aucune : pas de jeu de référence de scénarios.

## Verdict : **partiel**

Atteint pour la part de B (règles, phrases, données dans la fiche). Le rendu de la
vue et les traductions AR et EN relèvent de C. Les règles n'ont pas été évaluées
auprès d'utilisateurs.

## Reproduire

```bash
cd backend
python -m pytest app/persona/tests/test_persona_vues.py app/persona/tests/test_persona_phrases.py -q
```
