# Preuves — FR-P09 : débrief immédiat, avec les indices du message

- **Exigence :** juste après l'exercice, montrer à l'utilisateur les indices qui
  devaient l'alerter, ce qu'il a repéré ou manqué, et quoi faire.
- **Porteur :** B (contenu du débrief) ; C (affichage). **Décision :**
  [ADR-0013](../../adr/0013-moteur-de-simulation.md).
- **Code :** `backend/app/simulation_engine/debrief.py` (`construire_debrief`,
  `recommandations`) ; `SimulationDebrief` dans le contrat I-12.
- **Commits :** `4f317b9` (tests écrits avant le code), `6a26616` (débrief).

## Fonctionnement

- **Les indices** sont des extraits exacts du message, avec leur position, parmi
  14 codes (urgence, demande de paiement, domaine incohérent, faute de langue…).
  Ils viennent du modèle de message fixe, jamais du modèle de langage : ils sont
  donc toujours justes.
- **État de chaque indice** : repéré, manqué ou non évalué.
  - Sans cases cochées, l'état se déduit de l'issue : **signalé** → repéré ;
    **cliqué** → manqué ; **ignoré** → non évalué.
  - Avec cases cochées : repéré si l'utilisateur l'a coché, sinon manqué.
- **Recommandations**, table fixe `debrief-v1` :
  - toujours « vérifier par le canal officiel » ;
  - selon l'issue : signaler et supprimer le message, ou ne pas cliquer ;
  - après un clic, selon les indices : changer le mot de passe, activer la
    double authentification et fermer les sessions si le message demandait des
    identifiants ; contacter la banque et surveiller les comptes s'il demandait un
    paiement ; analyser l'appareil s'il contenait une pièce jointe ou un code QR.
- **Codes seulement** : C les traduit en phrases. Aucun texte tapé par
  l'utilisateur n'est reçu, aucun modèle n'est appelé, rien n'est journalisé.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Débrief valide pour les 80 modèles × 3 issues × 3 façons de cocher | `test_debrief_valid_on_every_template_message_and_outcome` (`test_debrief_simulation.py`) |
| États selon l'issue, ou selon les cases cochées | `test_event_debrief_states_follow_the_outcome`, `test_all_clues_checked_are_all_spotted`, `test_nothing_checked_is_all_missed`, `test_partial_check` |
| Un indice coché absent du message est refusé | `test_checked_clue_not_in_message_is_refused` |
| Aucun texte libre accepté | `test_free_text_outcome_is_refused`, `test_free_text_in_checked_clues_is_refused`, `test_signature_has_no_free_text_parameter` |
| Table de recommandations fixe et versionnée | `test_recommendation_table`, `test_debrief_version_is_frozen` |
| Débrief juste aussi pour un message avec texte du modèle | `test_debrief_on_model_generated_message` |
| Rien n'est journalisé | `test_nothing_is_logged` |

Pas de mesure réelle : le débrief ne dépend d'aucun modèle, il est entièrement
couvert par les tests.

## Limites

- Les phrases affichées et le surlignage des extraits sont à faire par C.
- Le débrief n'a pas été testé avec des utilisateurs.

## Verdict : **atteint** (côté moteur)

## Reproduire

```bash
cd backend
python -m pytest app/simulation_engine/tests/test_debrief_simulation.py -q
```
