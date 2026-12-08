# Preuves — FR-D05 : analyse linguistique d'un message suspect par le LLM

- **Exigence :** relever les procédés de manipulation d'un message (urgence, autorité,
  demande d'identifiants ou de paiement, usurpation) par le modèle, sur un texte masqué.
- **Porteur :** B. **Décision :** [ADR-0010](../../adr/0010-analyse-de-fraude.md).
- **Code :** `backend/app/fraud/linguistique.py` (`analyser_texte`,
  `ConfigLinguistique`, `remplacer_liens`), gabarits `backend/app/fraud/gabarits/`
  (`fraude_v1.txt`, `fraude_v2.txt`, v2 par défaut), appelé par
  `backend/app/fraud/moteur.py`.
- **Commits :** `ff3fa0d` (moteur, gabarit v1), `3b3e04d` (gabarit v2, deux signaux
  ajoutés), `9c801c1` (v2 par défaut, délai 27 s), tous du 2026-12-07.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Un seul appel, sans reprise, par `interroger_modele_valide` (passerelle) | `test_single_call_with_strict_options` (`test_fraude_linguistique.py`) ; `test_model_receives_masked_text_without_links` (`test_fraude_moteur.py`) |
| Sortie stricte : booléens seulement, champ inconnu refusé, aucun texte libre | `test_output_schema_*`, `test_v2_schema_has_seven_strict_booleans` |
| Texte masqué et liens remplacés par `[lien]` avant le modèle ; le prompt passe la politique réelle d'ADR-0009 | `test_links_are_replaced`, `test_prompt_with_link_markers_passes_gateway_policy`, `test_v2_prompt_passes_gateway_policy` ; masquage réel : `test_real_masking_then_gateway_policy_passes` (`test_fraude_masquage_reel.py`) |
| Masquage en échec → modèle non appelé | `test_masking_failure_never_calls_model` |
| Refus, délai ou sortie non conforme → statut `refused` / `unavailable`, aucun signal inventé, aucun contenu journalisé | `test_policy_refusal_gives_refused_status`, `test_gateway_error_gives_unavailable`, `test_output_of_wrong_version_is_rejected` |
| Aucun exemple du jeu d'évaluation dans le gabarit | `test_v2_template_contains_no_dataset_case` |
| v1 toujours utilisable | `test_v1_config_still_usable`, `test_v1_template_and_older_baremes_stay_available` |

## Mesure

La qualité du relevé est mesurée par FR-D13 (voir [FR-D13](../FR-D13/README.md)).
Au test, aucun statut dégradé (120 analyses `ok`). Signaux relevés sur les 59 fraudes :
demande_identifiants 32, urgence 18, demande_paiement 17, autorité 9,
promesse_irrealiste 8, usurpation 7, secret_ou_isolement 2.

## Verdict : **partiel**

La fonction est implémentée et testée. Sa qualité ne suffit pas : l'usurpation est peu
relevée (7 fraudes sur 59) et l'arabizi est mal compris (4 fraudes sans aucun signal
linguistique). Écart et plan : [ADR-0010, « Écart et plan »](../../adr/0010-analyse-de-fraude.md#écart-et-plan).

## Reproduire

```bash
cd backend
python -m pytest app/fraud/tests/test_fraude_linguistique.py app/fraud/tests/test_fraude_moteur.py -q
python -m pytest app/fraud/tests/test_fraude_masquage_reel.py -q --capture=no   # pile spaCy, Ollama arrêté
```
