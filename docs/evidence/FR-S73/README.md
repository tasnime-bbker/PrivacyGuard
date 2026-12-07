# Preuves — FR-S73 : historique et rapport mensuel

- **Exigence :** garder l'historique des évaluations, montrer l'évolution, et
  produire un rapport mensuel.
- **Porteur :** B (données, dépôt, comparaison) ; A (chiffreur réel, table,
  déclenchement mensuel, A4) ; C (rendu du rapport). **Décision :**
  [ADR-0012](../../adr/0012-score-exposition.md).
- **Code :** `backend/app/risk/historique.py` (`DepotRisque`, `comparer`,
  `RapportMensuel`, `construire_rapport_mensuel`).
- **Commits :** `85efb47`, 2026-12-07.

## Fonctionnement

- **`DepotRisque`** : historique chiffré par le protocole `Chiffreur` de A, le même
  que pour `DepotPersona`, avec la finalité `risk-assessment-v1`.
  - Seul le propriétaire enregistre, lit, exporte (JSON) ou efface. L'effacement est
    total.
  - Toute autre demande lève `AccesRefuse`.
  - Le journal ne contient que des motifs codés.
- **`comparer(avant, apres)`** : écarts global et par scénario, trouvailles apparues
  ou disparues, et l'indicateur `meme_bareme`. Il refuse deux utilisateurs
  différents et un ordre inversé.
- **`RapportMensuel`** : compare la première et la dernière évaluation du mois et
  donne l'action prioritaire. Il ne contient que des codes et des chiffres, sans
  identifiant de trouvaille.

## Ce qui est prouvé, et où

| Garantie | Preuve (`test_historique_exposition.py`) |
|---|---|
| Historique dans l'ordre du temps, seulement du chiffré stocké | `test_owner_records_and_reads_history_in_time_order`, `test_store_keeps_only_ciphertext` |
| Autre utilisateur refusé (5 actions), chiffré déplacé refusé | `test_another_user_is_refused`, `test_empty_requester_is_refused`, `test_ciphertext_of_another_owner_is_refused` |
| Export et effacement total | `test_export_is_the_owner_history_in_json`, `test_erasure_is_total` |
| Journal sans identifiant | `test_logs_carry_no_identifier` |
| Comparaison | `test_compare_gives_score_deltas_and_appeared_and_gone_findings`, `test_compare_refuses_two_users_and_reversed_order`, `test_compare_flags_a_change_of_bareme` |
| Rapport mensuel : codes et chiffres seulement | `test_monthly_report_compares_first_and_last_of_the_month`, `test_monthly_report_holds_codes_and_numbers_only` |

## Verdict : **partiel**

La structure, le dépôt et la comparaison sont faits et testés. Restent à faire :
- le dépôt livré est en mémoire ; le vrai chiffreur et la table relèvent de A ;
- le déclenchement mensuel relève de A4, le rendu de C.

## Reproduire

```bash
cd backend
python -m pytest app/risk/tests/test_historique_exposition.py -q
```
