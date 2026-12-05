# backend/app/integration — Adaptateur amont → `RawCapture`

**Propriétaire : B.** Comble la **couche de normalisation absente** entre les agents
de collecte de la collègue (Apify/LinkedIn, Facebook, IDCrawl, recherche Google) et
la chaîne d'analyse. Le `results.json` agrégé en amont **ne porte aucun champ du
contrat** (ni `fetched_at`, ni `content_hash`, ni `source`) : cet adaptateur produit
des `RawCapture` valides **sans rien ajouter à `contracts/`**.

## Ce que l'adaptateur garantit

1. **Contenu vs découverte, par PROVENANCE.** `CaptureAmont.kind` vaut :
   - `content` — rédigé et récupéré sur la présence même du sujet : **posts** et
     **commentaires** scrapés de ses profils (Facebook, LinkedIn) ;
   - `discovery` — trouvé en **cherchant** le sujet ailleurs : résultats de
     recherche, mentions, profils, entrées d'agrégateur (IDCrawl).

   La distinction est la provenance (scrape de la présence du sujet vs recherche),
   pas le type de texte : un commentaire LinkedIn scrapé est du `content`, une
   mention Facebook trouvée par recherche est de la `discovery`.

2. **Date de publication normalisée** (`published_at`), depuis ses **trois formes
   réelles** (voir [`dates.py`](dates.py)) :
   - chaîne naïve `"2025-06-03 12:18:18"` (posts Facebook) — **supposée UTC** ;
   - chaîne ISO-8601 `…Z` (commentaires LinkedIn) ;
   - objet imbriqué `{"timestamp": epoch_ms, "date": ISO}` (posts LinkedIn Apify).

   **`None` quand la date manque — jamais une date inventée.** C'est un champ de
   `CaptureAmont`, **pas** de `RawCapture` : le contrat ne porte pas la date de
   publication (il n'a que `fetched_at`, notre date de capture).

3. **Discipline base64.** Tout champ commençant par `data:` (image en ligne) n'est
   **jamais** du texte : il est écarté de `raw_text` et seulement signalé par
   `had_base64`. Localisé à 4 champs connus (`avatar_data_url`, `avatarDataUrl`).

4. **Catégorie de domaine reportée** (`domain_category`) vers l'amplificateur
   `source_fuite` de B5. Les catégories sont celles de
   [`google_dork_agent.category_of`](../agents/google_dork_agent.py) (réutilisé, non
   modifié). `CaptureAmont.alimente_source_fuite` est vrai pour
   `paste / leak site` et `people-search / data broker`.

## Structure hétérogène traitée explicitement

`apify/.../posts.json` mélange **deux sous-types** : des **posts** (`content`,
`postedAt` imbriqué) et des **commentaires** (`commentary`, `createdAt`).
`depuis_posts_apify` ne garde que les **posts** ; les commentaires bruts sont la
forme pré-agrégée des `linkedin_post_comments` déjà convertis depuis `results.json`
et ne sont **pas recomptés** (sinon double comptage).

## API

```python
from app.integration import (
    depuis_results_json,   # dict results.json      -> list[CaptureAmont]
    depuis_posts_apify,    # list posts.json (Apify) -> list[CaptureAmont] (posts seulement)
    normaliser_date,       # object (3 formes)       -> datetime | None
    est_non_texte,         # "data:…"                -> bool
    CaptureAmont, KindCapture,
)
```

`CaptureAmont` = `RawCapture` + `kind` + `domain_category` + `published_at` +
`had_base64`. Les champs hors contrat vivent **ici**, à côté de la `RawCapture`.

## Champs synthétisés (le contrat les exige, l'amont ne les porte pas)

| Champ contrat | Valeur posée | Raison |
|---|---|---|
| `fetched_at` | date d'ingestion (paramètre) | l'amont n'a pas de date de capture |
| `content_hash` | `sha256_hex(raw_text)` | empreinte du texte retenu |
| `source.mode` | `public_page` (contenu) / `search_api` (découverte) | plus proche sémantique du contrat |
| `http_status` | `200` pour le contenu scrapé, absent sinon | une page a bien été récupérée |
| `retention_until` | `fetched_at + 90 j` | défaut d'ingestion |
| `lang` | heuristique (arabe → `ar`, sinon `fr`) | l'amont ne porte pas la langue |

## Tests

```bash
cd backend
python -m pytest app/integration/tests
```

Données **inventées** à la main (aucune donnée réelle n'entre dans le dépôt ni
dans les tests). `test_chaine.py` vérifie trois comportements de bout en bout :
e-mail déjà masqué, variantes de pseudo, capture au texte vide.
