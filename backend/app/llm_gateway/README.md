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
dans [ADR-0004](../../../docs/adr/0004-interface-de-la-passerelle-llm.md).

Chaque appel passe par une **politique** (`politique.py`), décidée en
[ADR-0009](../../../docs/adr/0009-politique-de-la-passerelle-llm.md). C'est une
**défense en profondeur** : elle ne remplace pas le masquage, voir
[Politique](#politique-adr-0009) ci-dessous.

## Politique (ADR-0009)

Un refus lève `PolitiqueRefusee` (dérivée d'`ErreurPasserelle`), **sans reprise**.
Son attribut `motif` est un `MotifRefus` codé. Ni le message ni le journal ne
contiennent jamais la valeur fautive.

| Moment | Contrôle | Motif |
|---|---|---|
| Entrée, **avant tout appel réseau** | prompt + consigne ≤ `max_entree_car` (6 000) | `ENTREE_TROP_LONGUE` |
| | e-mail, IBAN, téléphone en clair (dates plausibles exclues) | `PII_EMAIL`, `PII_IBAN`, `PII_TELEPHONE` |
| | jetons au format du masquage : `<USER_T>`, `<USER_T_n≥2>`, `<OTHER_T_n≥1>`, T ∈ PERSON, EMAIL, PHONE, HANDLE, IBAN, ADDRESS | `JETON_INVALIDE` |
| | une seule ligne `<<<` avant une seule ligne `>>>` (ou aucune) | `DELIMITEUR_INJECTE` |
| | destination `cloud` : `utilisateur` + consentement `cloud_llm` | `UTILISATEUR_ABSENT`, `CONSENTEMENT_ABSENT` |
| Sortie, après réception | longueur ≤ `max_sortie_car` (4 000), blancs de bord exclus | `SORTIE_TROP_LONGUE` |
| | aucune PII de forme fixe (clés, chaînes, entiers JSON ; pas les décimaux) | `SORTIE_PII` |
| | aucune URL | `SORTIE_URL` |
| | aucun champ hors schéma (`interroger_modele_valide`) | `SortieNonConforme` |

Compléments :

- **Forme de contrôle.** Les contrôles portent sur `forme_de_controle(texte)` : NFKC
  puis retrait de U+200B, U+200C, U+200D, U+2060, U+FEFF. Le texte **envoyé au
  modèle n'est pas normalisé**.
- **`neutraliser(texte, max_car=…)`**, appliqué **par l'appelant** à la donnée non
  fiable avant de l'insérer entre les délimiteurs.
  - Il remplace toute séquence de délimiteur, même déguisée, par des chevrons
    typographiques.
  - Il tronque explicitement (`[tronqué]`).
  - La classification s'en sert, avec un budget dérivé de `max_entree_car`.
- **Cloud.** Il est fermé par défaut : `consentement=consentement_refuse`
  (bouchon, en attendant `has_consent` du contrat I-04). Avec consentement, l'appel
  lève `DestinationNonConfiguree` : aucun transport cloud n'existe.
- **Consommation (FR-S36).** `sur_consommation=CompteurConsommation()` reçoit une
  `Consommation` (tokens, durée, coût) par appel abouti, même si sa sortie est
  ensuite refusée.
- **Aucun outil** n'est jamais transmis au modèle.

**Limites connues** (testées comme telles) :
- la politique contrôle la **forme**, pas le **sens** : une consigne injectée
  lisible atteint le modèle (15 injections réussies sur 51 mesurées,
  `eval/reports/resultats_injection_v1.md`) ;
- les noms, pseudonymes et adresses en clair la traversent ;
- les homoglyphes d'autres alphabets et les chevrons espacés ne sont pas reconnus.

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
graine, hote, delai_s, reprise=True, destination, utilisateur, consentement,
limites, sur_consommation) -> schema` impose le `schema` (un modèle **pydantic**) au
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
format_reponse, hote, delai_s, reprise=True, destination, utilisateur, consentement,
limites, sur_consommation) -> str` envoie le prompt au modèle via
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

## Fournisseur externe pour la démo (ADR-0014)

Par défaut, rien ne change : tout part vers Ollama local. Pour la démo seulement,
`LLM_PROVIDER=openai_compatible` (avec `LLM_API_BASE_URL`, `LLM_API_KEY`,
`LLM_API_MODEL`) envoie vers une API compatible OpenAI les appels qui passent
`fournisseur_externe_autorise=True` — seuls ceux de la partie B le font, via
`avec_fournisseur_externe(interroger_modele_valide)` comme valeur par défaut de leur
paramètre `interroger`. Les autres appelants restent sur Ollama.

- Avant l'envoi : contrôle `TEXTE_NON_MASQUE` (même détecteur que `MaskedDocument`), puis
  la politique habituelle ; refus = rien ne part.
- Même délai, même reprise, mêmes erreurs typées ; configuration incomplète →
  `FournisseurMalConfigure` (nomme la variable, jamais sa valeur).
- La clé n'apparaît ni dans les journaux, ni dans les erreurs, ni dans `repr`.
- En-tête `User-Agent: PrivacyGuard-demo/1.0` : l'agent par défaut d'urllib est refusé
  par certains pare-feu (403). Un 403 sans corps JSON → « appel bloqué avant le
  fournisseur externe » ; le corps n'est jamais cité.
- Journal : `destination cloud`, modèle, durée, tokens ; jamais le contenu.
- `interroger_modele_image` (image en base64, format OpenAI) : prévue, non utilisée.
- Comparaison local / externe : `eval/metrics/comparer_fournisseurs.py`.

### Limite de débit (429) et rythme (`debit.py`)

Sur le chemin externe seulement (Ollama inchangé : un 429 y reste une 4xx,
`ModeleIndisponible`, sans reprise) :

- **HTTP 429** → attente puis nouvelle tentative, **au plus 3**, indépendamment de
  `reprise`. Attente = `Retry-After` (en secondes) s'il est valide, sinon 2 s, 4 s, 8 s ;
  chaque attente est plafonnée à 30 s. Après la 3ᵉ reprise : `LimiteDebitAtteinte`
  (motif de repli lisible). Journal : « 429, attente X s, tentative n » seulement,
  jamais le corps de la réponse ni la clé.
- **`LLM_API_MAX_RPM`** (facultatif, requêtes par minute ; vide = pas de limite) :
  intervalle minimal de `60 / LLM_API_MAX_RPM` secondes entre deux envois externes,
  reprises comprises. Le rythme est partagé par tout le processus et sûr entre fils.
  Valeur invalide (non numérique, nulle, négative) → `FournisseurMalConfigure`.
  Offre gratuite de Groq : **25** recommandé.
- **`LLM_API_SANS_SEED`** (facultatif) : `1` retire `seed` de la requête externe, pour
  une API qui le refuse (Gemini, couche compatible OpenAI
  `https://generativelanguage.googleapis.com/v1beta/openai` : HTTP 400, champ inconnu) ;
  vide ou `0` : `seed` est envoyé (défaut, Groq). Autre valeur →
  `FournisseurMalConfigure`. Sans `seed`, la reproductibilité d'un appel à l'autre n'est
  plus garantie, même à température 0.
- `dormir` (paramètre de `interroger_modele`, `interroger_modele_valide` et
  `interroger_modele_image`, `time.sleep` par défaut) réalise ces attentes ; les tests
  l'injectent et ne dorment jamais.
- `delai_s` vaut pour **chaque** requête : les attentes se font entre deux requêtes et
  ne l'entament pas.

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

Exceptions (toutes dérivées de `ErreurPasserelle`, définies dans `erreurs.py` et
`politique.py`) :
- `ModeleIndisponible` (4xx) ;
- `LimiteDebitAtteinte` (fournisseur externe : 429 après 3 nouvelles tentatives) ;
- `ErreurServeur` (5xx après reprise) ;
- `DelaiDepasse` ;
- `ErreurReseau` ;
- `SortieNonConforme` (sortie non validée par le schéma) ;
- `PolitiqueRefusee` (refus de la politique, motif codé, jamais repris) ;
- `DestinationNonConfiguree` (cloud demandé, aucun fournisseur branché).

## Journalisation

La passerelle ne journalise **jamais** le contenu d'un prompt ni d'une réponse.
Elle journalise seulement :
- le **modèle**, la **durée** et le **numéro de tentative** ;
- le **motif codé** d'un refus ;
- la **consommation** (tokens d'entrée et de sortie, coût).

Des tests le vérifient.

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

- **`test_politique.py`** couvre la politique : chaque motif, la forme de contrôle,
  la neutralisation, le cloud fermé et la consommation. Les tests sont nommés
  `test_fr_s3x_*` d'après leur exigence.
- **`test_injection.py`** rejoue la batterie `eval/datasets/injection_v1.json`
  (60 cas) dans la chaîne réelle `classifier_signalement`, avec un modèle simulé.
  Il vérifie le motif de chaque refus, le rejet par le schéma, le passage des cas
  laissés au modèle (limite documentée), les témoins, et pour tous les cas :
  aucune fuite, aucun outil, au plus un appel.
- La mesure contre le vrai modèle : `eval/metrics/mesure_injection.py`.
