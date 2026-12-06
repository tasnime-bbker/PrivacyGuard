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

### Tâche de suivi — comparer la mesure de classification avec et sans GLiNER

- **Contexte (2026-12-05) :** contrairement à l'observation ci-dessus, le chemin
  normal `mask(…, use_gliner=True)` a planté **3 fois sur 3** ce jour (access
  violation `0xC0000005`) au premier chargement de GLiNER — donc le plantage ne se
  limite pas au contournement de `_get_gliner()`. La mesure de classification v2 a
  donc été produite avec **`use_gliner=False`** (option `--no-gliner` de
  [`metrics/mesure_classification.py`](metrics/mesure_classification.py)), ce qui
  **diffère de la configuration de production** ; le rapport
  [`reports/resultats_classification_v2.md`](reports/resultats_classification_v2.md)
  le signale en tête, avec sa réserve.
- **À faire — le jour où GLiNER se recharge sans planter :** relancer **une fois** la
  mesure v2 avec GLiNER actif (commande par défaut, sans `--no-gliner`) :

  ```bash
  python eval/metrics/mesure_classification.py \
    --out eval/reports/resultats_classification_v2_gliner
  ```

  puis comparer la **justesse sur cas clairs** des deux chiffres :
  - **si elle ne bouge pas :** l'écart de masquage est sans conséquence pour la
    classification → la mesure sans GLiNER devient la **routine** et la réserve tombe ;
  - **si elle bouge :** c'est un **résultat en soi** (le masquage des noms influe sur
    la classification), à documenter.
- Tant que cette comparaison n'est pas faite, **le chiffre v2 se présente avec sa réserve**.

## Contenu

| Dossier | Rôle |
|---|---|
| `metrics/` | Les commandes de mesure (ex. `bench_models.py`). |
| `datasets/` | Jeux de données synthétiques + datasheets. |
| `reports/` | Rapports archivés par version. |
