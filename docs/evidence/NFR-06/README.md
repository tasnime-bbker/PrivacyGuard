# Preuves — NFR-06 : analyse d'un message suspect en moins de 30 s

- **Exigence :** NFR-06 fixe plusieurs budgets de performance. Cette preuve couvre
  seulement le budget **« message < 30 s »** (analyse de fraude). Les autres budgets
  (premier finding, scan, formulaire) ne sont pas traités ici.
- **Porteur :** B. **Décision :** [ADR-0010](../../adr/0010-analyse-de-fraude.md).
- **Code :** `backend/app/fraud/linguistique.py` (`DELAI_LINGUISTIQUE_S = 27.0`),
  `backend/app/fraud/technique.py` (`DELAI_INSPECTION_S = 5.0`),
  `backend/app/fraud/moteur.py` (inspection en parallèle de l'appel au modèle).
- **Commits :** `ff3fa0d` (moteur), `9c801c1` (délai 27 s), `f48cebc` (mesure),
  2026-12-07.

## Conception du budget

- Appel au modèle borné à 27 s, sans reprise ; au-delà : statut `unavailable`.
- `safe_inspect` borné à 5 s, **en parallèle** de l'appel au modèle.
- 3 s restent pour l'extraction, le masquage et le barème.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Délai par défaut 27 s, inspection plus courte, total sous 30 s | `test_default_delay_fits_nfr06_budget` (`test_fraude_linguistique.py`), `test_default_model_delay_is_the_engine_one` (`test_fraude_mesure.py`) |
| Le délai est bien transmis à la passerelle | `test_engine_defaults_are_v2_template_and_bareme` (`test_fraude_moteur.py`) |
| Inspection en parallèle du modèle | `test_inspection_runs_in_parallel_with_model` |
| Délai dépassé → mode dégradé, pas d'attente | `test_gateway_error_gives_unavailable`, `test_timeout_is_unavailable_and_logged_without_content` (`test_fraude_technique.py`) |

## Mesure (partie `test`, 120 messages, 2026-12-07, commit `c346b78`)

Durée mesurée par le moteur (`duration_ms`), `qwen2.5:7b` sur CPU, Windows, Python
3.11.9, après un appel de préchauffage du modèle.

| p50 | p95 | max | > 30 s |
|---|---|---|---|
| 20,9 s | 24,1 s | 39,3 s | **1** |

- Le message au-dessus du budget est le **premier** mesuré (39,3 s). Deux autres
  dépassent 27 s sans atteindre 30 s (28,9 s et 28,1 s).
- Aucun appel coupé par le délai au test (120 statuts `ok`).

## Verdict : **non atteint** (1 message sur 120 au-dessus de 30 s)

Le critère pré-enregistré est « aucun message au-dessus de 30 s ». En régime établi,
119 messages sur 120 tiennent le budget, avec un p95 de 24,1 s.

## Écart et plan

- **Cause probable, non vérifiée** : le préchauffage charge le modèle, pas le
  masqueur. Le premier appel à `mask` charge la pile spaCy pendant la mesure
  chronométrée. Le même effet était visible au calibrage (34 à 37 s sur le premier
  cas).
- **Piste v3, non implémentée** : précharger le masqueur au démarrage du service, puis
  remesurer sur une nouvelle partie de test.
- **Marge faible** : sur CPU, p50 20,9 s. Un gabarit plus long ou une machine plus
  lente sortirait du budget. Aucune mesure n'a été faite sur une autre machine.

## Reproduire

```bash
cd backend
python -m pytest app/fraud/tests/test_fraude_linguistique.py -q -k budget
python -m pytest app/fraud/tests/test_fraude_moteur.py -q -k "parallel or defaults"
```
