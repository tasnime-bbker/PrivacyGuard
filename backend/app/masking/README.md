# backend/app/masking — Moteur de masquage réversible

**Propriétaires : A, B** (chemin sensible, deux approbations). Remplace les données
personnelles par des jetons **réversibles** avant tout envoi à un modèle de langage.
La table de correspondance jeton → valeur réelle vit **uniquement en mémoire** : elle
n'est jamais écrite sur disque, ni sérialisée, ni journalisée.

Architecture : [ADR-0003](../../../docs/adr/0003-architecture-du-masquage.md).

## Flux

1. **Portillon d'occurrence (FR-S31)** — `occurrence_gate(text, identifiers)`.
   Le texte contient-il au moins une donnée de l'utilisateur vérifié ? Comparaison
   exacte et floue (`rapidfuzz`), sans modèle. S'il n'y a aucune correspondance, la
   fonction renvoie `None` et **le document ne va nulle part**.
2. **Trois couches de détection**, chacune renvoyant des empans `(start, end, type, score, layer)` :
   - **Couche 1 — expressions régulières (Presidio).** E-mails, IBAN, téléphones
     internationaux et nationaux tunisiens. On ne garde de Presidio que ces formes
     fixes ; le recogniseur d'e-mail réutilise l'expression du validateur anti-fuite,
     car Presidio rejette les domaines réservés (`.example`) que le garde, lui, signale.
   - **Couche 2 — GLiNER multilingue** (`urchade/gliner_multi-v2.1`, seuil 0,4).
     Noms, lieux, pseudonymes, numéros aux formats locaux.
   - **Couche 3 — variantes connues de l'utilisateur.** Recherche directe (et floue,
     pour l'arabizi contracté) des identifiants vérifiés et de leurs variantes
     (translittération, arabizi `ح→7 ق→9 ع→3`, formats de téléphone). Reconnaît aussi
     les **pseudonymes qui enchâssent une variante du nom** (ex. `sahar_bz`,
     `sbougares`) et masque alors le jeton entier — un pseudo tout entier identifie.
     Déterministe.
3. **Fusion** — `fuse()`. Union des couches. Les empans qui se chevauchent sont
   masqués dans tous les cas (ADR-0003) ; le type retenu suit la priorité : couche 1
   pour les formes fixes qui ne se discutent pas (e-mail, IBAN), couche 3 pour les
   variantes connues (nom), puis le téléphone de la couche 1, enfin la couche 2.
4. **mask() / unmask()** — `mask(text, identifiers)` renvoie `(texte_masqué, table)`.
   Les jetons distinguent l'utilisateur des tiers : `<USER_PERSON>`, `<USER_EMAIL>`,
   `<USER_PHONE>`, `<OTHER_PERSON_1>`, `<OTHER_PHONE_1>`… La numérotation suit l'ordre
   d'apparition (reproductible). `unmask(texte_masqué, table)` restitue le texte à
   l'identique.

`process(text, identifiers)` enchaîne portillon puis masquage, et renvoie `None` si
le document ne contient aucune donnée de l'utilisateur.

## Ce qui est masqué, et ce qui ne l'est pas

Seuls les types qui **identifient une personne** sont masqués (`MASKABLE_TYPES`) :
`PERSON`, `EMAIL_ADDRESS`, `PHONE_NUMBER`, `HANDLE`, `IBAN_CODE`, `ADDRESS` —
c'est-à-dire les données `a_masquer=true` de la vérité terrain. `LOCATION` et `ORG`
sont **détectées mais laissées visibles** : ce sont des signaux de résolution
d'entité (`a_masquer=false`).

**Détecter et masquer sont deux décisions distinctes.** GLiNER détecte les lieux ;
la politique de masquage choisit de ne pas les remplacer, car une ville n'est pas
une donnée personnelle et sert de signal d'ER. Une **adresse précise** (rue et
numéro), elle, identifie une personne : la couche 1 la détecte (français et arabe)
et elle est masquée. L'[ADR-0003](../../../docs/adr/0003-architecture-du-masquage.md)
fixe cette liste ; elle ne dépend pas de ce que les couches savent détecter.

## Garantie de non-fuite

Le texte masqué doit passer le validateur anti-fuite du contrat
(`app.contracts_models.MaskedDocument`). Les e-mails et les téléphones sont couverts par la
couche 1 (déterministe) : un test construit un `MaskedDocument` à partir de chaque
masquage des 220 captures ; si pydantic refuse, c'est qu'une donnée a fui.

## Tests

```bash
cd backend
pip install -r requirements.txt        # ruff inclus ; dépendances masking : voir le bloc commenté
ruff check app/masking
python -m pytest app/masking/tests --capture=no
```

Les tests couvrent : les dix cas en échec de Presidio seul
([spike S1](../../../eval/reports/spike_presidio_semaine1.txt)), le portillon d'occurrence,
les variantes de la couche 3 (arabizi exact et contracté), les pseudonymes qui enchâssent
le nom de l'utilisateur, les adresses précises (français et arabe), la réversibilité
`mask`/`unmask` sur les 220 captures, le schéma des jetons, la reproductibilité, la
non-persistance de la table, et la garantie de non-fuite. Aucun accès réseau : les modèles
sont chargés depuis le cache local.

## Mesure du rappel

```bash
python eval/metrics/mesure_rappel_masquage.py          # 220 captures
python eval/metrics/mesure_rappel_masquage.py --limit 40
```

Produit `eval/reports/resultats_masquage_semaine3.{md,json}` : rappel global, par type,
par forme (standard/translittérée/arabizi) et par langue ; taux de sur-masquage ; temps
médian par document avec et sans GLiNER ; liste des échecs avec position.

## Notes d'exploitation (Windows)

Les bibliothèques natives (spaCy, PyTorch) imposent deux contraintes, gérées
automatiquement par le paquet et les tests :

- **Ordre de chargement** — GLiNER (PyTorch) est chargé **avant** toute inférence spaCy ;
  l'ordre inverse provoque un conflit natif (*access violation*). `detect(..., use_gliner=True)`
  charge GLiNER en premier ; `load_gliner()` permet de le précharger explicitement.
- **Capture pytest** — la suite tourne **sans capture** (`--capture=no`, passé en ligne de
  commande depuis la réorganisation — voir [ADR-0005](../../../docs/adr/0005-organisation-du-depot.md)) :
  la capture de sortie de pytest fait planter le chargement des poids de GLiNER. La
  couverture (`coverage`) reste désactivée pour la même raison (son traceur fait planter
  la désérialisation PyTorch).

Variables posées par le paquet : `KMP_DUPLICATE_LIB_OK`, `OMP_NUM_THREADS`,
`HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`.

## Décisions tranchées et limites

- **Lieux et organisations non masqués** (tranché). Détecter n'est pas masquer :
  GLiNER détecte les lieux, la politique de masquage ne les remplace pas (signal d'ER).
  L'[ADR-0003](../../../docs/adr/0003-architecture-du-masquage.md) l'explicite.
- **Arabizi d'un tiers** (limite documentée). La couche 3 ne connaît que l'utilisateur ;
  l'arabizi d'un tiers (ex. `sou3ad la3roussi`, 41 des 49 échecs mesurés) échappe aux
  trois couches. Aucune heuristique arabizi générique n'est ajoutée — elle agirait au
  mauvais endroit ; la piste retenue est une normalisation arabizi *en amont* de GLiNER
  (voir ADR-0003, section Limites).
- **Seuil flou de la couche 3** (80) et **seuil GLiNER** (0,4) : provisoires, à calibrer
  en semaine 13 sur un jeu annoté plus large (courbe rappel / sur-masquage publiée).
