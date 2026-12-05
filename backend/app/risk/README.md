# backend/app/risk — Score de risque (B5)

**Propriétaire : B.** Transforme un signalement **confirmé** en une **gravité
ordonnée**, pour que l'utilisateur sache par quoi commencer. Déterministe,
explicable, **sans modèle** — mêmes principes que l'ER (B3), pour les mêmes raisons
(ce score décide de l'ordre d'action sur des données personnelles et doit se
justifier en une phrase).

## « Score borné », pas « probabilité »

Le nombre rendu (`ResultatRisque.score`) est un **score borné** : un produit de
facteurs **plafonné à 1,0**, calibré sur rien. **0,80 ne signifie pas « 80 % de
chances ».** La `Severity` du contrat (`low | medium | high | critical`) en est la
traduction en bandes. Partout, on emploie le mot **score**.

## Forme du barème

```
score = base_catégorie × facteur_entité × facteur_confiance × (1 + Σ amplificateurs)
```

Le **multiplicatif** fait tomber la contrainte « un signalement rejeté par l'ER n'a
pas de risque » toute seule : pour une décision `rejete`, le facteur d'entité est
absent → `scorer_risque` rend **`None`** (aucune gravité, donc aucun `Finding`). Le
score ne s'applique jamais à ce qui n'a pas été **confirmé** ou **soumis à revue**.

| Facteur | Observe | Valeurs |
|---|---|---|
| base catégorie | gravité propre à la catégorie | `leaked_password` 0,85 · `identity` 0,60 · `photo` 0,45 · `contact` 0,40 · `old_account` 0,30 · `other` 0,20 |
| facteur entité | décision ER | `confirme` ×1,0 · `a_revoir` ×0,6 · `rejete` → **None** |
| facteur confiance | confiance du classifieur | `0,5 + 0,5 × confiance` (une catégorie peu sûre tempère, sans annuler) |
| ampli `source_fuite` | donnée sur fuite / courtier de données | +0,20 |
| ampli `page_active` | page encore joignable | +0,12 |

**Coûts d'erreur asymétriques.** Un identifiant fort mais une identité seulement
« à revoir » n'atteint pas « critical » : une confirmation à tort peut viser les
données d'un tiers, un « à revoir » à tort coûte un clic.

## Bandes (score borné → `Severity`)

| Score | `Severity` |
|---|---|
| ≥ 0,80 | `critical` |
| 0,50 – 0,80 | `high` |
| 0,25 – 0,50 | `medium` |
| < 0,25 | `low` |

Seuils **provisoires**, à ajuster d'après la distribution mesurée (`eval/`) : un
score qui range tout dans la même bande ne trie rien.

## API

```python
from app.risk import scorer_risque, vers_severity, ResultatRisque, FacteurRisque

resultat = scorer_risque(
    categorie,          # FindingCategory (sortie de app.classification)
    confiance,          # float 0..1 (confiance du classifieur)
    resultat_er,        # ResultatEr (app.er) : porte la décision + le score d'entité
    source_fuite=...,   # bool — calculé en amont depuis la catégorie de domaine
    page_active=...,    # bool — mode public_page et http_status == 200
)
# resultat is None  -> l'ER a rejeté : aucun risque (contrainte 3)
# resultat.severity -> Severity du contrat
# resultat.score    -> score borné 0..1 (ordre fin), PAS une probabilité
# resultat.facteurs -> facteurs retenus, pour la justification en une phrase (sans PII)
```

## Discipline PII

Le scoreur ne reçoit **jamais** le texte en clair : seulement une catégorie, une
confiance, une décision d'entité et deux booléens. Ses explications (`FacteurRisque.
explication`) sont des **phrases figées**, sans aucune valeur personnelle. Vérifié
par `tests/test_pas_de_pii_en_clair.py`.

## Tests

```bash
cd backend
python -m pytest app/risk/tests
```

Aucun modèle, aucun réseau : barème déterministe. La qualité du **classement** sur
données réelles est mesurée dans `eval/` (voir `resultats_integration_v1`), pas en
pytest.
