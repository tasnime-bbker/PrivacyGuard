# ADR-0006 — `http_status` conditionnel dans RawCapture

- **Statut :** Proposé, à valider par A
- **Date :** 2026-12-05
- **Décideurs :** membre B (porteur, propriétaire des contrats) ; le schéma committé `contracts/jsonschema/raw_capture.v1.json` relève de la **triple revue A + B + C** et sa régénération est ratifiée via la pull request
- **Membre porteur :** B
- **Exigences liées :** chantier d'intégration de la collecte (adaptateur `app.ingestion`), contrats de données (`app.contracts_models`)

## Contexte et problème

Le chantier d'intégration raccorde la collecte de la collègue au pipeline. Sa recherche publique (Serper / moteur de recherche : `google_dork_agent.search_self`, `scripts/exposure_check.py`) renvoie des **extraits d'index** : un titre, un lien, un fragment de texte. **Aucune page n'est récupérée** — l'API de recherche répond, pas le site cible. Il n'existe donc pas de statut HTTP de page à enregistrer.

Or `RawCapture.http_status` était jusqu'ici un entier **obligatoire** (`Field(ge=100, le=599)`). Adapter un résultat de recherche imposait donc de **fabriquer** une valeur (par ex. `200`), ce qui affirmerait qu'une page a été récupérée avec succès — c'est faux. Un `http_status=200` inventé est une donnée mensongère qui se propagerait dans tout le pipeline.

Le bon comportement : avec `source.mode` présent et renseigné à `search_api`, **l'absence de `http_status` est une information** (« il n'y a pas eu de requête de page »), pas un trou à boucher.

## Options envisagées

1. **Valeur par défaut fabriquée (`http_status=200`).** Rejetée : affirme une récupération de page qui n'a jamais eu lieu ; pollue les captures issues de recherche avec un statut faux ; indistinguable d'une vraie page récupérée en `200`.
2. **Deuxième modèle distinct pour les captures de recherche.** Rejetée : duplique presque tout RawCapture pour un seul champ, et fragmente le contrat que tout le pipeline partage.
3. **`http_status` optionnel, obligatoire selon le mode** (retenue). Le champ devient `int | None` (défaut `None`), avec une règle : il reste **obligatoire pour le seul mode qui récupère réellement une page**.

## Décision

**Option 3.** Dans `RawCapture` :

- `http_status: int | None = Field(default=None, ge=100, le=599)` — les **bornes 100–599 restent appliquées quand le champ est présent**, quel que soit le mode.
- Un validateur `@model_validator(mode="after")` **exige** `http_status` lorsque `source.mode is CaptureMode.public_page`.

**Quels modes exigent `http_status` ?** `public_page` **uniquement** : c'est le seul mode qui corresponde à la récupération effective d'une page (requête HTTP vers le site cible). Les quatre autres n'en récupèrent pas et laissent donc le champ absent :

| Mode | Récupère une page ? | `http_status` |
| --- | --- | --- |
| `public_page` | oui | **obligatoire** |
| `search_api` | non (extrait d'index) | absent |
| `oauth` | non (API authentifiée) | absent |
| `export_import` | non (fichier fourni) | absent |
| `breach_api` | non (base de fuites) | absent |

**On reste en `v1`.** Personne ne code encore contre ce contrat ; aucun consommateur à l'exécution ne lit le schéma (vérifié : seules les fixtures construisent des RawCapture, et le test `test_committed_schemas_are_up_to_date` relit le JSON). Introduire une `v2` maintenant serait de la cérémonie sans migration à gérer.

**La régénération du schéma committé relève de la triple revue.** `contracts/jsonschema/*.json` n'est pas écrit à la main : c'est le produit de `export_schemas.py`. Le laisser périmé serait pire que de le modifier — `test_committed_schemas_are_up_to_date` casserait pour toute l'équipe. Il a donc été régénéré (`raw_capture.v1.json` : `http_status` passe en `anyOf [integer 100–599, null]`, `default: null`, et sort du tableau `required`). « Triple revue » ne veut pas dire « ne pas toucher » mais « trois personnes approuvent » : l'approbation A + B + C se fait **dans la pull request**, à laquelle ce fichier dérivé est précisément destiné.

## Conséquences

- **Il s'agit d'un élargissement, pas d'une rupture.** Un **producteur** de RawCapture qui validait hier continue de valider : une capture `public_page` fournit toujours son `http_status` (le validateur l'exige), et une valeur entière dans 100–599 reste acceptée. Ce qui s'ouvre, c'est la possibilité d'omettre le champ pour les modes sans page.
- **Charge reportée sur le consommateur.** Un **consommateur** doit désormais gérer un `http_status` **absent (`null`)** : tout code qui supposait un entier doit traiter le cas `None`. Aucun consommateur à l'exécution n'existe aujourd'hui (vérifié), donc l'impact est nul à ce jour — mais la règle est posée pour les chantiers à venir.
- **La collecte par recherche devient représentable honnêtement.** L'adaptateur `app.ingestion.capture_depuis_finding` produit des captures `search_api` **sans** `http_status`, sans rien inventer ; l'absence du champ porte elle-même l'information.
- **Vérifications :** suites contrats (`app/contracts_models/tests`) et ingestion (`app/ingestion/tests`) au vert ; schéma committé régénéré et à jour (le test de fraîcheur repasse) ; `ruff` propre.

## Statuts possibles

`Proposé` → `Accepté` → `Déprécié` / `Remplacé par ADR-00XX`.
