# Preuves — FR-P07 : chaque message est marqué comme simulation

- **Exigence :** 100 % des faux messages doivent être reconnaissables comme
  exercice, par une machine et par une personne.
- **Porteur :** B (production du marquage) ; C (envoi de l'en-tête et affichage du
  bandeau). **Décision :** [ADR-0013](../../adr/0013-moteur-de-simulation.md).
- **Code :** `backend/app/contracts_models/simulation.py` (contrat I-12),
  `backend/app/simulation_engine/moteur.py`, `assemblage.py`.
- **Commits :** `ee95af1` (contrat), `f3c3942` (moteur), `725dd57` (messages
  générés).

## Fonctionnement

Chaque message porte deux marques :
- **en-tête technique** `X-PrivacyGuard-Simulation`, dont la valeur est
  l'identifiant de la simulation : un filtre de messagerie ou un administrateur
  peut le reconnaître ;
- **bandeau visible en première ligne** du message, suivi d'une ligne vide :
  « [SIMULATION PrivacyGuard] Ceci est un exercice d'entraînement que vous avez
  accepté : ce message est faux et rien de ce que vous saisirez ne sera
  enregistré. » (version anglaise équivalente).

Le contrat I-12 refuse un message sans l'une ou l'autre. Le modèle de langage ne
peut pas imiter le marquage (contrôle `marquage_imite`), et `assembler` le
conserve à l'envoi.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Marquage obligatoire, bandeau en tête du corps | `test_marker_is_mandatory`, `test_banner_must_open_the_body`, `test_marker_fields` (`test_simulation_contract.py`) |
| Les 80 modèles de messages sont marqués | `test_all_eighty_template_messages_are_marked` (`test_marqueur_simulation.py`) |
| La valeur de l'en-tête suit l'identifiant de la simulation | `test_header_value_follows_simulation_id` |
| 160 messages générés (succès et repli) sont marqués | `test_all_generated_messages_are_marked_on_success_and_fallback` (`test_marquage_llm.py`) |
| Le modèle ne peut pas imiter le bandeau ou l'en-tête | `test_hostile_model_output_ends_in_fallback[bandeau_imite]`, `[en_tete_imite]` |

**Mesure réelle** (`eval/reports/resultats_simulation_v1.md`) : **200 / 200
messages marqués**, en-tête et bandeau, **avant et après** `assembler`.

## Limites

- Le moteur produit le marquage ; il ne garantit pas que l'e-mail envoyé le
  conserve. C doit recopier l'en-tête dans chaque e-mail et afficher le bandeau
  sans le masquer (ADR-0013, « Ce que A et C doivent brancher »).

## Verdict : **atteint** (côté moteur)

## Reproduire

```bash
cd backend
python -m pytest app/simulation_engine/tests/test_marqueur_simulation.py app/simulation_engine/tests/test_marquage_llm.py app/contracts_models/tests/test_simulation_contract.py -q
```
