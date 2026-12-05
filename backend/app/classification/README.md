# backend/app/classification — Classification des signalements (B2)

**Propriétaire : B.** Prend un `MaskedDocument` (texte **déjà masqué** par
`backend/app/masking`, en amont) et en déduit **une** catégorie de
`FindingCategory` avec un **score de confiance**, par **un seul** appel au modèle
local via la passerelle `backend/app/llm_gateway`. Ce module n'écrit **aucun**
client HTTP : la passerelle est la seule porte vers le modèle.

Le choix du modèle et de ses paramètres est figé en
[ADR-0002](../../../docs/adr/0002-choix-du-modele-local.md) (qwen2.5:7b, un seul
appel par message) ; ce module l'applique, il ne le rediscute pas.

## API

```python
from app.classification import classifier_signalement, ResultatClassification

resultat: ResultatClassification = classifier_signalement(document)  # document : MaskedDocument
# resultat.categorie : FindingCategory  (other en repli)
# resultat.confiance : float            (0.0 en repli)
# resultat.repli     : bool             (True si repli déterministe)
# resultat.raison    : str | None       (motif du repli, pour la trace)
```

`classifier_signalement(document, *, modele=MODELE_DEFAUT, delai_s=25.0,
interroger=interroger_modele_valide)`. Le paramètre `interroger` est le **point
d'injection** : les tests y passent un faux client, de sorte qu'ils **n'appellent
jamais** le modèle.

## Appel au modèle

- **Un seul appel** par document, avec `reprise=False` et `delai_s=25` : l'appel
  est local et déterministe, une reprise ne ferait que redoubler le pire délai
  (voir [ADR-0004](../../../docs/adr/0004-interface-de-la-passerelle-llm.md)). Pire
  cas : 25 s, dans le budget du cahier des charges.
- La sortie attendue est décrite par le modèle pydantic `SortieModele`
  (`categorie: str`, `confiance: float`), imposé à Ollama et validé par la passerelle.
- `categorie` est une **chaîne libre** : on distingue ainsi « catégorie inventée »
  (inconnue) de « réponse mal formée » (schéma non respecté) — deux défauts mesurés
  séparément en B8.

## Repli déterministe

Toute sortie non exploitable mène à `other` avec confiance **0.0**, `repli=True` et
une **trace** (type d'erreur + `source_capture_id`, **jamais** le texte) :

- erreur de la passerelle (délai dépassé, réseau, serveur, modèle indisponible, ou
  sortie non conforme au schéma) ;
- catégorie absente des six catégories autorisées.

**Jamais de boucle de relance.**

## Gabarit de prompt

Le prompt vit dans [`gabarits/classification_v1.txt`](gabarits/classification_v1.txt),
**versionné** et modifiable sans toucher au code, pour re-mesurer son effet dans
`eval/`. Il contient une section système (`@@SYSTEME@@`) et une section utilisateur
(`@@UTILISATEUR@@`) ; le texte du document s'insère au marqueur `{{texte}}`, entre
délimiteurs `<<< >>>`, et la consigne système traite ce contenu comme des données,
jamais comme des instructions (défense d'injection de prompt, ADR-0004).

## Tests

```bash
cd backend
python -m pytest app/classification/tests
```

Les tests **n'appellent jamais** le modèle : un faux `interroger` est injecté. Ils
couvrent une réponse conforme, une sortie non conforme au schéma, une catégorie
inconnue et un délai dépassé, et vérifient que l'appel se fait bien en `reprise=False`
avec le délai serré. La qualité du modèle, elle, se mesure dans `eval/`, pas en pytest.
