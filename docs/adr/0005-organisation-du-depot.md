# ADR-0005 — Organisation du dépôt : paquets d'exécution rejoignant le backend

- **Statut :** Proposé, à valider par A
- **Date :** 2026-12-04
- **Décideurs :** membre B (porteur), à valider par A — la cible `backend/` relève du périmètre de A
- **Membre porteur :** B
- **Exigences liées :** ADR-0003 (architecture du masquage), ADR-0004 (passerelle LLM), empaquetage du backend (Dockerfile, docker-compose)

## Contexte et problème

Après fusion des branches, le même code d'exécution existait sous **deux organisations concurrentes** :

1. **Paquets autonomes sous `packages/`** — le pipeline de confidentialité de B (`contracts_models`, `masking`, `llm_gateway`, plus les squelettes `er`, `persona`, `risk`, `simulation_engine`). Chacun avait son `pyproject.toml`, ses `requirements*.txt`, et n'était importable qu'en **injectant `packages/` dans `sys.path`** (conftests de tests, scripts `eval/` et `fixtures/`) ou via une installation éditable.
2. **Une application backend sous `backend/app/`** — la collecte et l'API de A, empaquetée en **une seule image Docker** : `backend/Dockerfile` construit depuis `./backend`, `COPY app ./app`, point d'entrée `uvicorn app.main:app`. Les paquets de `packages/` n'étaient donc **jamais** dans le contexte de construction, ni dans l'image.

(Un troisième arbre, `services/`, duplique le backend ; il est hors du périmètre de B et n'est pas traité ici.)

Il fallait trancher où vivent les paquets d'exécution de B, puisque les chantiers à venir (B2, B4, B6, B7) tournent **dans le backend** et doivent pouvoir les importer.

## Options envisagées

1. **Statu quo — paquets sous `packages/`.** Avantages : paquets théoriquement réutilisables/publiables indépendamment ; frontières explicites. Inconvénients : absents de l'image backend (contexte limité à `backend/`) ; imports qui ne fonctionnent qu'au prix de manipulations de `sys.path` ou d'installations éditables ; quatre jeux de dépendances et quatre configurations d'outillage à maintenir sans dérive.
2. **Fusion dans `backend/app/`** (retenue). Les paquets deviennent des sous-modules de l'application (`app.contracts_models`, `app.masking`, `app.llm_gateway`, …). Avantages : présents dans l'image sans effort ; imports standards ; un seul jeu de dépendances et une seule configuration. Inconvénient : les paquets ne sont plus des unités distribuables isolément.
3. **Fusion dans `services/`.** Rejetée : `services/` double déjà `backend/`, n'est pas l'artefact réellement déployé, et ne relève pas du périmètre de B.

## Décision

**Option 2.** Les paquets d'exécution de B sont déplacés de `packages/` vers `backend/app/` (via `git mv`, historique préservé) et importés sous le préfixe **`app.`**. Trois raisons :

1. **Le contexte de construction Docker est limité à `backend/`.** L'image copie `app/` et lance `uvicorn app.main:app` ; placer les paquets sous `backend/app/` les fait entrer dans l'image **automatiquement** (`COPY app ./app`), donc le code qui les appellera peut réellement les importer à l'exécution.
2. **Suppression des manipulations de `sys.path` et des installations éditables.** Sous une racine unique (`backend/`), `app.*` se résout normalement (suite lancée depuis `backend/` par `python -m pytest`). Les `sys.path.insert(.../packages)` des conftests et scripts sont retirés ; le conftest de `llm_gateway`, qui ne faisait que cela, est supprimé. Les scripts lancés depuis la racine (`eval/`, `fixtures/`, `export_schemas.py`) pointent désormais leur amorçage vers `backend/`.
3. **Un seul jeu de dépendances et une seule configuration ruff.** Les dépendances convergent dans `backend/requirements.txt` ; une seule configuration ruff vit dans `backend/pyproject.toml`, en remplacement des `pyproject.toml` individuels des trois paquets d'exécution (supprimés). Plus de dérive entre quatre épinglages de `pydantic` ni quatre configurations de lint.

Décisions d'application de ce chantier :

- **Dépendances lourdes de `masking` différées.** `presidio-analyzer`, `spacy`, `gliner` (PyTorch) et `rapidfuzz`, ainsi que le téléchargement des modèles spaCy/GLiNER, ne sont **pas** ajoutés au jeu unique tant que le backend n'importe pas réellement le masquage : ils alourdissent fortement l'image et exigeraient une étape de téléchargement de modèles dans le `Dockerfile`. Ils sont consignés en commentaire dans `backend/requirements.txt`. Localement, `app.masking` reste testable (dépendances déjà installées).
- **Portée du lint limitée au code déplacé.** La configuration ruff de `backend/pyproject.toml` est restreinte (`include`) à `app/{contracts_models,masking,llm_gateway}`, pour **ne pas** imposer de règles au code backend existant (A).
- **Squelettes déplacés tels quels.** `er`, `persona`, `risk`, `simulation_engine` conservent pour l'instant leur `pyproject.toml` propre (déplacement sans refonte) ; leur configuration pourra être fusionnée quand ils porteront du code réel.
- **pytest non unifié.** La suite `masking` exige `--capture=no` (plantage natif du chargement des poids GLiNER sous la capture de sortie de pytest, sous Windows) ; cette contrainte reste propre à cette suite, lancée explicitement, et n'est pas imposée au reste du backend.

## Conséquences

- **Positives :** les paquets d'exécution sont dans l'image backend sans artifice ; imports standards `app.*` ; un seul `requirements.txt` et une seule configuration ruff ; `packages/` ne contient plus aucun paquet de B (restent `ui` et `api-client`, à C). Suites vérifiées après déplacement : passerelle (12) et contrats (44) au vert ; masking (36) lancée avec `--capture=no`.
- **Négatives / compromis :** les paquets **ne sont plus installables ni distribuables indépendamment** — plus de `pyproject.toml`/version/`requirements.txt` propres pour les trois paquets d'exécution ; ils deviennent des modules internes du backend, versionnés et déployés avec lui. Toute réutilisation future par un autre artefact déployable imposerait de les ré-extraire. Le cycle de dépendances et d'outillage de B est désormais couplé à celui du backend.
- **Suivi — à faire par A (gouvernance et CI, hors périmètre de B) :** trois fichiers de `.github/` référencent encore `packages/<paquet>` et doivent être repointés vers `backend/app/<paquet>`, sans quoi des contrôles sautent silencieusement :
  - `.github/CODEOWNERS` — lignes `er`/`persona`/`risk`/`simulation_engine` (→ `@membre-b`) et surtout **`masking`/`llm_gateway` (→ `@membre-a @membre-b`, règle des deux approbations sur chemin sensible)** ;
  - `.github/workflows/ci.yml` — filtres de chemins `packages/<paquet>/**` : sans mise à jour, **les travaux CI de ces paquets ne se déclenchent plus** ;
  - `.github/dependabot.yml` — répertoires `/packages/<paquet>` surveillés pour les mises à jour de dépendances.
- **Suivi — autres :** `contracts/` n'est pas touché (les schémas restent exportés à la racine) ; la duplication `services/` ↔ `backend/` reste à arbitrer par A ; l'étape de téléchargement des modèles dans le `Dockerfile` reste à ajouter le jour où le backend appellera `app.masking`.

## Statuts possibles

`Proposé` → `Accepté` → `Déprécié` / `Remplacé par ADR-00XX`.
