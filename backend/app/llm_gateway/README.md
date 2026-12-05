# backend/app/llm_gateway — Passerelle vers le modèle local

**Chemin sensible. Propriétaires : A, B (2 approbations).** Seule porte du projet
vers un modèle de langage local (Ollama). B2, B4, B6 et B7 l'appellent tous. La
décision du modèle et de ses paramètres est prise et mesurée dans
[ADR-0002](../../../docs/adr/0002-choix-du-modele-local.md) — cette passerelle
l'applique, elle ne la rediscute pas.

L'entrée passée à la passerelle **doit déjà être masquée** (c'est le rôle de
`backend/app/masking`, en amont) ; la passerelle ne masque pas. Les choix d'interface
et de mise en œuvre (deux fonctions, `urllib` standard, reprise écrite à la main,
validation par pydantic) ainsi que l'écart au squelette initial sont documentés
dans [ADR-0004](../../../docs/adr/0004-interface-de-la-passerelle-llm.md). La défense
contre l'injection de prompt n'est pas traitée ici : elle relèvera de B2 (limite
assumée, voir ADR-0004).

## API

Deux fonctions publiques. **Point d'entrée recommandé : `interroger_modele_valide`**,
qui garantit une sortie conforme à un schéma. `interroger_modele` reste l'accès
bas niveau, à la réponse brute.

### `interroger_modele_valide` (recommandé)

```python
from pydantic import BaseModel
from llm_gateway import interroger_modele_valide, SortieNonConforme

class Classification(BaseModel):
    category: str
    severity: str
    reason: str

resultat = interroger_modele_valide(
    "Classe cet extrait : …",
    Classification,
    systeme="Tu es un classifieur. Réponds par un seul objet JSON.",
)  # -> instance Classification validée
```

`interroger_modele_valide(prompt, schema, *, systeme=None, modele, temperature,
graine, hote, delai_s, reprise=True) -> schema` impose le `schema` (un modèle **pydantic**) au
niveau de l'API Ollama, appelle `interroger_modele`, puis **valide** la sortie
avec pydantic. Une sortie non conforme (JSON invalide ou champs manquants) lève
`SortieNonConforme` — **sans aucune relance** : corriger n'est pas le rôle de la
passerelle. Centraliser ici la garantie « sortie validée par schéma » évite que
chaque appelant la réimplémente à sa façon. La validation s'appuie sur pydantic,
déjà utilisé par le dépôt (`backend/app/contracts_models`) — aucune dépendance
nouvelle.

### `interroger_modele` (bas niveau)

```python
from llm_gateway import interroger_modele

reponse_brute = interroger_modele(
    "Classe cet extrait : …",
    systeme="Tu es un classifieur. Réponds par un seul objet JSON.",
)
```

`interroger_modele(prompt, *, systeme=None, modele, temperature, graine,
format_reponse, hote, delai_s, reprise=True) -> str` envoie le prompt au modèle via
`/api/chat` et renvoie la **réponse brute** (le texte du modèle, non analysé).
À utiliser quand l'appelant veut gérer lui-même la sortie.

Valeurs par défaut (ADR-0002) :

| Paramètre | Défaut | Rôle |
|---|---|---|
| `modele` | `qwen2.5:7b` | modèle local retenu |
| `temperature` | `0.0` | sortie déterministe |
| `graine` | `42` | reproductibilité |
| `format_reponse` | `"json"` | sortie JSON forcée au niveau de l'API Ollama |
| `hote` | `http://localhost:11434` | hôte Ollama |
| `delai_s` | `60.0` | garde-fou par tentative (voir ci-dessous) |
| `reprise` | `True` | autorise l'unique reprise sur erreur passagère ; `False` la supprime |

`format_reponse` accepte aussi un `dict` (un schéma Ollama, pour une sortie
structurée) ou `None` (modèle libre). `systeme` reste optionnel : sans consigne
système, un seul message `user` est envoyé.

## Délai d'attente ≠ budget de performance

Le `delai_s` de la passerelle est un **garde-fou contre un processus bloqué**,
pas un engagement de performance. Le budget de **30 s par message** fixé par le
cahier des charges (chantier B7) est à la charge de **l'appelant**, pas de la
passerelle : c'est à lui de choisir un `delai_s` adapté à son budget et de
l'abandonner au besoin. B2, par exemple, passe `delai_s=25` **et** `reprise=False`,
ce qui place le pire cas à 25 s (une seule tentative). Le défaut `delai_s=60` est
volontairement large pour absorber le chargement à froid du modèle sans faire
échouer un appel légitime.

## Politique de reprise

- **Erreur réseau, délai dépassé, erreur serveur 5xx** → une **seule** nouvelle
  tentative (ces échecs peuvent être passagers).
- **Erreur 4xx** (modèle absent, requête invalide) → **aucune** reprise : la
  faute vient de l'appel, pas du serveur. Lève `ModeleIndisponible`.
- **Contenu mal formé** (JSON invalide, schéma non respecté) → **aucune** reprise.
  `interroger_modele` renvoie la sortie brute telle quelle ; `interroger_modele_valide`
  lève `SortieNonConforme`. Dans les deux cas, la passerelle ne relance pas le modèle.
- **`reprise=False`** → supprime l'unique reprise ci-dessus : l'erreur passagère
  (réseau, délai, 5xx) remonte au **premier** échec. Pour un appel local déterministe
  (température 0, graine fixe), reprendre à l'identique ne peut pas réussir et ne
  ferait que doubler le pire délai. Choix tracé dans [ADR-0004](../../../docs/adr/0004-interface-de-la-passerelle-llm.md).

Exceptions (toutes dérivées de `ErreurPasserelle`) : `ModeleIndisponible` (4xx),
`ErreurServeur` (5xx après reprise), `DelaiDepasse`, `ErreurReseau`,
`SortieNonConforme` (sortie non validée par le schéma).

## Journalisation

La passerelle ne journalise **jamais** le contenu d'un prompt ni d'une réponse.
Elle journalise seulement le **modèle**, la **durée** et le **numéro de
tentative**. Un test le vérifie.

## Tests

```bash
cd backend
pip install -r requirements.txt        # ruff inclus
ruff check app/llm_gateway
python -m pytest app/llm_gateway/tests
```

Les tests **ne contactent jamais Ollama** : la couche HTTP (`urllib.request.urlopen`)
est simulée. Ils couvrent la réponse normale, le délai dépassé, l'erreur réseau
(reprise réussie et échec persistant), l'erreur serveur 5xx (reprise et échec
persistant), `reprise=False` (aucune seconde tentative sur erreur réseau et sur
délai dépassé, et transmission du drapeau par `interroger_modele_valide`), le
modèle absent et la requête invalide (4xx, sans reprise), la non-journalisation du
contenu, et — pour `interroger_modele_valide` — une sortie conforme, une sortie
JSON valide mais non conforme au schéma, et une sortie non-JSON. **Ollama n'a pas
besoin d'être lancé.**
