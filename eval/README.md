# eval/ — Harnais de mesure

**Propriétaire : B.**

Harnais d'évaluation du pipeline IA. Principes :

- **Une commande par métrique** (`eval/metrics/`), reproductible depuis la racine du dépôt.
- **Jeux de données synthétiques** versionnés, chacun accompagné de sa **datasheet** (`eval/datasets/`). Jamais de PII réelle.
- **Rapports archivés par version** (`eval/reports/`), un fichier par mesure datée.

## Modèle retenu

Après le benchmark de la semaine 1, le modèle local retenu est **`qwen2.5:7b`**
(décision documentée dans [`docs/adr/0002-choix-du-modele-local.md`](../docs/adr/0002-choix-du-modele-local.md)).

## Relancer le benchmark de classification

Prérequis : Ollama lancé localement et le modèle téléchargé.

```bash
ollama serve &                 # si Ollama n'est pas déjà lancé
ollama pull qwen2.5:7b

# Depuis la RACINE du dépôt (le script n'utilise que la bibliothèque standard) :
python eval/metrics/bench_models.py \
  --models qwen2.5:7b \
  --cases eval/datasets/cases_classification_v1.json \
  --out eval/reports/resultats_semaine1 \
  --machine "23,7 Go RAM, i7-1255U, MX550 2 Go"
```

- `--out eval/reports/resultats_semaine1` écrit `resultats_semaine1.md` **et** `.json` dans `eval/reports/`.
- Comparer plusieurs modèles : `--models qwen2.5:3b qwen2.5:7b`.
- Latence plus fiable : `--repeat 3`. Mesurer le plancher en mode JSON imposé : `--force-json`.

## Chargement de GLiNER

- **Symptôme :** charger GLiNER peut provoquer un plantage natif (access violation) à la désérialisation des poids PyTorch.
- **Cause :** cela n'arrive **que** si l'on contourne `_get_gliner()` ([`backend/app/masking/detectors.py`](../backend/app/masking/detectors.py)), qui suspend tout traceur Python (`sys.settrace(None)`) le temps du `from_pretrained` — ce que le projet ne fait jamais.
- **Chemin normal fiable :** via `load_gliner()`, **28 chargements sur 28** sans incident (le harnais charge GLiNER en ~12 s et termine le masquage).

## Contenu

| Dossier | Rôle |
|---|---|
| `metrics/` | Les commandes de mesure (ex. `bench_models.py`). |
| `datasets/` | Jeux de données synthétiques + datasheets. |
| `reports/` | Rapports archivés par version. |
