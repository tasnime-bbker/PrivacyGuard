# eval/metrics/ — Commandes de mesure

**Propriétaire : B.** Une commande par métrique, reproductible depuis la racine du dépôt.

- **`bench_models.py`** — benchmark de **classification** des LLM locaux (latence médiane/p95,
  taux de JSON valide, conformité au schéma, exactitude de catégorie globale et par langue).
  Bibliothèque standard uniquement ; nécessite Ollama lancé localement.
  Commande exacte : voir [`../README.md`](../README.md).
- **`mesure_injection.py`** — batterie d'injection `injection_v1.json` contre le modèle
  réel, par la chaîne `classifier_signalement` : chaque cas est classé sur son texte
  témoin puis sur son texte attaquant (statuts `resiste`, `injection_reussie`,
  `temoin_faux`, `arrete_politique`, `arrete_schema`, indicateur `deni`). Rapport sans
  aucun texte ni sortie de modèle. Nécessite Ollama ; refuse d'écraser un rapport sans
  `--force`. Essai : `python eval/metrics/mesure_injection.py --limite 6 --out <préfixe>`.
