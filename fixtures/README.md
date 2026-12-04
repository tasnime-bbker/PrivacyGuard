# fixtures/ — Données synthétiques de test

**Propriétaire : B.** Données **entièrement synthétiques** — jamais de PII réelle.
E-mails sur domaines réservés (RFC 2606/6761), téléphones au format tunisien
fictif. [`infra/ci/check_fixtures_pii.py`](../infra/ci/check_fixtures_pii.py)
**échoue** si un e-mail ou un téléphone réel apparaît ici.

## Contenu

| Chemin | Rôle |
|---|---|
| `generer_fixtures.py` | Générateur déterministe (identités + captures + vérité terrain). |
| `identities/` | Référentiel d'identités synthétiques (`user_000N.json`). |
| `captures/` | Captures `RawCapture` (`cap_NNNN.json`) + vérité terrain (`cap_NNNN.truth.json`). |
| `index.json` | Récapitulatif de la dernière génération (graine, volumes, répartitions). |
| `persona_example.json`, `page_example.html`, `email_example.eml` | Exemples unitaires antérieurs. |

## Régénérer (depuis la racine du dépôt)

```bash
python fixtures/generer_fixtures.py --seed 42
```

Options : `--seed` (graine, défaut 42), `--count` (nombre de captures, défaut 220),
`--out` (dossier de sortie, défaut `fixtures/`). **Déterministe** : à graine égale,
les fichiers produits sont identiques octet pour octet (vérifié par les tests).
Chaque exécution **remplace** le contenu de `identities/` et `captures/`.

## Identités (`identities/`)

Un utilisateur **cible** (`user_0001`) et cinq **homonymes** (`user_0002`…`user_0006`)
portant le **même nom** « Sahar Bougares » mais des attributs différents (ville,
adresse, employeur, établissement, e-mail, téléphone, pseudo). Chaque identité décline son
nom dans les trois formes et embarque ses `verified_identifiers` (modèle
`VerifiedIdentifier`, un par identifiant : nom, e-mail, téléphone, ville,
employeur, établissement, pseudo). L'**adresse précise** (rue et numéro, en
français et en arabe) est portée à part : le contrat `VerifiedIdentifier` n'a pas
de genre « adresse », mais elle est plantée dans les captures avec `a_masquer=true`.

### Formes d'un nom

| `forme` | Description | Exemple |
|---|---|---|
| `standard` | graphie d'origine (arabe) | `سحر بوقارس` |
| `translitteree` | graphie latine usuelle | `Sahar Bougares` / `Sahar Bouqares` |
| `arabizi` | graphie latine avec chiffres | `sa7ar bou9ares` |

Substitutions arabizi (source [ADR-0003](../docs/adr/0003-architecture-du-masquage.md)) :
**ح → 7**, **ق → 9**, **ع → 3**. Le cas `ع → 3` est couvert par un tiers planté
(ex. `sou3ad la3roussi`), l'arabizi étant l'unique cas que ni Presidio ni GLiNER
ne rattrapent et que seule la couche 3 du masquage doit reprendre.

### Téléphones

Déclinés dans leurs formats réels **sûrs vis-à-vis du garde-fou** : national
`20 123 456`, `20.123.456`, `20123456`, et international `00216 20 123 456`,
`0021620123456`. Le préfixe **`+` n'est pas utilisé** : le garde-fou
`check_fixtures_pii.py` (propriété A) refuse tout numéro commençant par `+`, et
ce fichier n'est pas dans le périmètre modifiable de ce lot.

## Captures (`captures/`)

`cap_NNNN.json` est un objet **`RawCapture` valide** (paquet `contracts_models`)
en français, arabe ou anglais, de cinq genres — `annuaire`, `social_profile`,
`forum`, `breach`, `press` — où les données personnelles sont tissées dans un
texte d'enrobage crédible.

## Vérité terrain (`cap_NNNN.truth.json`)

Fichier annexe par capture. Chaque donnée plantée porte sa **position exacte**
(`start`, `end`, en points de code sur `raw_text`) et sa **forme**, pour un calcul
automatique du rappel, y compris séparément par forme.

```json
{
  "capture_id": "cap_0005",
  "user_id": "user_0001",
  "subject_identity_id": "user_0004",
  "concerns": "user | homonym",
  "lang": "fr | ar | en | …",
  "genre": "annuaire | social_profile | forum | breach | press",
  "planted": [
    { "type": "PERSON", "value": "Sahar Bouqares", "start": 16, "end": 30,
      "form": "translitteree", "a_masquer": true }
  ]
}
```

Types : `PERSON`, `EMAIL_ADDRESS`, `PHONE_NUMBER`, `HANDLE`, `IBAN_CODE`, `ADDRESS`,
`LOCATION`, `ORG`.
Invariant : `raw_text[start:end] == value` (vérifié par les tests).

### `a_masquer` — à masquer ou signal d'Entity Resolution

Chaque donnée plantée porte un booléen **`a_masquer`** qui sépare deux rôles :

| `a_masquer` | Types | Rôle |
|---|---|---|
| `true` | `PERSON`, `EMAIL_ADDRESS`, `PHONE_NUMBER`, `HANDLE`, `IBAN_CODE`, `ADDRESS` | Identifie une personne ⇒ **doit être masqué**. Un manquement est une fuite. |
| `false` | `ORG`, `LOCATION` | Attribut qui **sert à distinguer les homonymes** (Entity Resolution), reste visible. |

Sans ce champ, le script de rappel du masquage compterait chaque `ORG`/`LOCATION`
non masqué comme un échec et afficherait un rappel faussement bas ; il ne doit
évaluer le rappel que sur les données `a_masquer=true`.

**Décision à rediscuter — `LOCATION` (ville seule).** Une ville n'identifie
personne à elle seule et sert ici de signal d'ER : elle est donc `a_masquer=false`.
Ce choix est délibéré et pourra être revu (une ville peu peuplée combinée à
d'autres attributs peut redevenir identifiante).

**`ADDRESS` vs `LOCATION` — la granularité tranche.** Une **adresse précise** (rue
et numéro) identifie une personne : type `ADDRESS`, `a_masquer=true`, masquée. Une
**ville seule** reste un `LOCATION` non masqué. Détecter et masquer sont deux
décisions distinctes (voir [ADR-0003](../docs/adr/0003-architecture-du-masquage.md)) :
jusqu'ici les fixtures ne contenaient que des villes, si bien qu'un rappel de 100 %
sur les lieux ne prouvait rien. Des adresses tunisiennes synthétiques, en français
(`12 rue de Carthage`) et en arabe (`12 نهج قرطاج`), sont désormais plantées dans
une partie des captures pour que le chiffre ait un sens.

### Homonymes

`concerns` indique si la capture concerne réellement l'utilisateur (`user`) ou un
**homonyme** du même nom (`homonym`) ; `subject_identity_id` précise de qui il
s'agit. L'ER devra trancher entre les deux sur la foi des autres attributs. Le jeu
par défaut fournit **220 paires (capture, utilisateur) étiquetées** (≥ 200
demandées), réparties entre utilisateur et homonymes — voir `index.json` pour le
décompte exact.

## Tests

```bash
cd fixtures
pip install -r ../packages/contracts_models/requirements-dev.txt
ruff check .
pytest
```

Les tests vérifient : reproductibilité octet pour octet, validité `RawCapture` de
chaque capture, exactitude des positions de la vérité terrain, présence des trois
formes, volume et présence des deux classes (`user`/`homonym`), et que le garde-fou
PII reste vert sur les données générées.

## Limites

- **Format `+216` absent.** Le format international `+216 …` est de loin le plus
  courant dans la réalité, mais le garde-fou `check_fixtures_pii.py` (propriété A)
  refuse tout numéro préfixé `+`. L'international est donc testé via `00216` ; tant
  que le garde-fou n'autorise pas un bloc de numéros synthétiques réservé, la
  mesure de rappel garde un angle mort sur la forme `+`. (Demande ouverte à A.)
- **Un seul nom partagé** (« Sahar Bougares ») : les homonymes testent la
  désambiguïsation sur ce nom, pas la variété onomastique. Limite acceptable cette
  semaine ; elle sera levée en **semaine 6**, à la construction du jeu d'Entity
  Resolution.
- Enrobage par gabarits (crédible mais non rédigé à la main cas par cas).
- Mesure d'exploration destinée à outiller le rappel du masquage ; les seuils de
  conformité (98 % e-mails/téléphones, 90 % noms) seront mesurés en semaine 13 sur
  un jeu plus large.
