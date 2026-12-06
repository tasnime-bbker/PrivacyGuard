# eval/metrics/ — Commandes de mesure

**Propriétaire : B.** Une commande par métrique, reproductible depuis la racine du dépôt.

- **`bench_models.py`** — benchmark de **classification** des LLM locaux (latence médiane/p95,
  taux de JSON valide, conformité au schéma, exactitude de catégorie globale et par langue).
  Bibliothèque standard uniquement ; nécessite Ollama lancé localement.
  Commande exacte : voir [`../README.md`](../README.md).
