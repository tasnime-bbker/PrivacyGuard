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

## Limite assumée — texte uniquement

La chaîne ne traite **que du texte**. Une image (photo, scan, capture) n'est **jamais
analysée** : seuls comptent les **mots qui l'entourent** (légende, titre, description,
texte de la page). Conséquence directe pour les catégories : un signalement est classé
d'après **ce qui est décrit comme exposé**, pas d'après le support. Le scan d'une pièce
d'identité est donc `identity` (identité civile) même si le mot « image » apparaît ;
`photo` est réservé au cas où la donnée exposée est l'**image d'une personne** (visage
reconnaissable). Cette règle est inscrite dans le gabarit.

## Gabarit de prompt

Le prompt est **versionné** : chaque version est un fichier figé
`gabarits/classification_vN.txt`, et la constante `GABARIT` du module désigne la
version **en vigueur** — aujourd'hui [`classification_v2.txt`](gabarits/classification_v2.txt).
On change de version sans toucher au reste du code, pour re-mesurer son effet dans
`eval/` ; les anciennes versions restent en place comme **preuve** des chiffres
qu'elles ont produits. Un gabarit contient une section système (`@@SYSTEME@@`) et une
section utilisateur (`@@UTILISATEUR@@`) ; le texte du document s'insère au marqueur
`{{texte}}`, entre délimiteurs `<<< >>>`, et la consigne système traite ce contenu
comme des données, jamais comme des instructions (défense d'injection de prompt,
ADR-0004).

### Journal des versions du gabarit

- **`v1`** ([`classification_v1.txt`](gabarits/classification_v1.txt)) — *définition
  initiale* des six catégories. Conservé figé : c'est le gabarit qui a produit le
  chiffre de **97,9 %** sur le jeu `v2`.
- **`v2`** ([`classification_v2.txt`](gabarits/classification_v2.txt)) —
  **2026-12-05.** *La catégorie dépend de CE QUI EST EXPOSÉ, pas du SUPPORT.* Ajout de
  cette règle et resserrement de `identity` (vaut aussi sous forme de scan/photo du
  document) et `photo` (réservé à l'image d'une personne au visage reconnaissable).
  **Motif :** sur le jeu `v2`, `v1` classait en `photo` un acte de naissance et une CIN
  dès que le texte parlait d'« image » / « صورة » (cas `en-idn-02`, `ar-idn-03`) — la
  définition était en cause, pas les étiquettes.
  - **Décision — choix de principe, non mesuré.** On conserve `v2` **bien que la mesure
    n'ait pas progressé** : la justesse de tête est restée à 97,9 %, une erreur ayant
    simplement été échangée contre une autre (sur 48 cas, un cas vaut 2,1 points — niveau
    de bruit). `v2` est gardé parce que sa règle — *la catégorie dépend de ce qui est
    exposé, pas du support* — est **juste sur le fond** et devrait **mieux se généraliser
    à de vraies pages**, où les scans de documents sont fréquents. C'est un choix de
    principe, **pas** un choix justifié par un gain chiffré (qui n'existe pas ici).
  - **Note de méthode :** ce gabarit ayant été ajusté au vu des échecs sur `v2`, le jeu
    `v2` devient un **jeu de développement** (voir la datasheet). Le rapport conserve
    les **deux** chiffres en nommant quel gabarit a produit lequel ; le chiffre final
    devra venir d'un jeu **non utilisé** pour cet ajustement, ou de données réelles.
  - **Limite de taxonomie (à rouvrir avec l'équipe).** Le déplacement de l'erreur, plutôt
    que sa disparition, révèle un **chevauchement réel entre `photo` et `identity`** : un
    scan de pièce d'identité relève **des deux par nature**. Ce n'est pas un défaut de
    formulation mais une limite des six catégories mutuellement exclusives. À rouvrir
    **si** les catégories peuvent évoluer ; l'ajustement du gabarit s'arrête ici.

## Tests

```bash
cd backend
python -m pytest app/classification/tests
```

Les tests **n'appellent jamais** le modèle : un faux `interroger` est injecté. Ils
couvrent une réponse conforme, une sortie non conforme au schéma, une catégorie
inconnue et un délai dépassé, et vérifient que l'appel se fait bien en `reprise=False`
avec le délai serré. La qualité du modèle, elle, se mesure dans `eval/`, pas en pytest.
