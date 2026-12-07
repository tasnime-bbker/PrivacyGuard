# Preuves — FR-S36 : consommation du LLM mesurée par appel

- **Porteur :** B. **Décision :** [ADR-0009](../../adr/0009-politique-de-la-passerelle-llm.md).
- **Code :** `backend/app/llm_gateway/politique.py` (`Consommation`,
  `mesurer_consommation`, `CompteurConsommation`, `TARIFS_EUR_PAR_MILLION`) ;
  `passerelle.py` (paramètre `sur_consommation`).
- **Commit :** `5273f6b` (2026-12-06).

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Tokens d'entrée et de sortie, durée et coût mesurés à chaque appel abouti, transmis à l'appelant | `test_fr_s36_consommation_mesuree_et_transmise` |
| Compteurs absents tolérés (appel compté « sans compteur ») | `test_fr_s36_compteurs_absents_toleres` |
| Journalisation sans contenu | `test_fr_s36_consommation_journalisee_sans_contenu` |
| Cumul sur plusieurs appels | `test_fr_s36_compteur_cumule` |
| Un appel dont la sortie est refusée reste compté (il a consommé) | `test_fr_s36_sortie_refusee_reste_comptee` |
| Mesure réelle | `eval/reports/resultats_injection_v1.md` (2026-12-07, commit `5451db6`) : 108 appels, 60 009 tokens en entrée, 1 626 en sortie, 0 € en local |

Coût local nul par construction : aucun tarif cloud n'est défini tant qu'aucun
fournisseur n'est branché.

## Reproduire

```bash
cd backend
python -m pytest app/llm_gateway -k fr_s36
```
