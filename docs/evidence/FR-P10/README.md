# Preuves — FR-P10 (bonus) : difficulté adaptative

- **Exigence :** faire évoluer le niveau des faux messages selon les résultats de
  l'utilisateur : plus difficile s'il réussit, plus facile s'il se fait piéger.
- **Porteur :** B. **Décision :**
  [ADR-0013](../../adr/0013-moteur-de-simulation.md).
- **Code :** `backend/app/simulation_engine/adaptation.py` (`niveau_suivant`).
- **Commits :** `4f317b9` (tests écrits avant le code), `6a26616`.

## Fonctionnement

`niveau_suivant(historique, niveau)` regarde la fin de l'historique des issues :

| Fin de l'historique | Niveau suivant |
|---|---|
| dernier message **cliqué** | niveau − 1 |
| deux derniers messages **signalés** | niveau + 1 |
| autre cas | inchangé |

Le niveau reste toujours entre 1 et 5. La fonction n'a ni mémoire ni journal ; elle
refuse toute entrée qui n'est pas une issue connue ou un niveau de 1 à 5.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Règle appliquée sur tous les cas | `test_next_level` (`test_adaptation.py`) |
| Toujours entre 1 et 5 | `test_every_level_stays_within_bounds` |
| Entrées invalides refusées | `test_invalid_history_is_refused`, `test_invalid_level_is_refused` |
| Fonction pure, rien de journalisé | `test_function_is_pure`, `test_nothing_is_logged` |

Pas de mesure réelle : la règle ne dépend d'aucun modèle.

## Limites

- Pas reliée au profil d'apprentissage de l'utilisateur : l'appelant fournit
  l'historique et le niveau courant, et doit les conserver.
- Règle simple, choisie sans données : son effet sur l'apprentissage n'est pas
  mesuré.

## Verdict : **atteint** (règle) ; branchement à faire par A et C

## Reproduire

```bash
cd backend
python -m pytest app/simulation_engine/tests/test_adaptation.py -q
```
