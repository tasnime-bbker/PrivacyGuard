# app.fraud — Analyse de fraude d'un message suspect

**Propriétaire : B.** Chantier B7. Exigences : FR-D05, FR-D07, FR-D08, FR-D09 ;
mesure FR-D13 ; NFR-06. Décision : [ADR-0010](../../../docs/adr/0010-analyse-de-fraude.md).

Ce module remplace le squelette `services/analysis/fraud.py`, laissé tel quel.

## Rôle

Le module reçoit un message suspect (texte collé ou courriel `.eml`). Il rend un
verdict `FraudVerdict` (contrat I-14) :
- un score de 0 à 100 et un niveau ;
- les signaux relevés, chacun avec ses points et une explication figée ;
- la source probable de la donnée utilisée par l'expéditeur ;
- les recommandations immédiates et le parcours « j'ai déjà cliqué ».

## Utilisation

```python
from app.fraud import MessageSuspect, analyser_message

verdict = analyser_message(MessageSuspect(contenu=octets, kind="text", lang="fr"))
verdict.model_dump_json()   # contrat I-14
```

Dépendances injectables, pour les tests et l'intégration : `masqueur`, `inspecteur`,
`interroger`, `exposition` (source des trouvailles de l'utilisateur), `horloge`.

## Chaîne de traitement

| Étape | Module | Ce qui se passe |
|---|---|---|
| 1. Extraction | `moteur.py` | texte collé, ou sujet + corps `text/plain` d'un `.eml` (HTML débalisé en repli) |
| 2. Liens | `linguistique.py` | chaque URL devient `[lien]` |
| 3. Masquage | `app.masking` | `mask(use_gliner=False)` ; en cas d'échec, le modèle n'est pas appelé |
| 4. Signaux techniques | `technique.py` | `safe_inspect` de A en sous-processus isolé, 5 s au plus, **en parallèle** de l'étape 5 |
| 5. Signaux linguistiques | `linguistique.py` | **un seul** appel par `app.llm_gateway`, sans reprise, sortie booléenne stricte |
| 6. Exposition | `exposition.py` | jetons `<USER_T>` croisés avec les trouvailles confirmées ; 0 point |
| 7. Score | `bareme.py` | somme des points, plafonnée à 100 ; niveau ; explications figées |
| 8. Recommandations | `recommandations.py` | codes immédiats et « déjà cliqué » |

## Contrat I-14

`backend/app/contracts_models/fraud.py`, exporté dans
`contracts/jsonschema/fraud_verdict.v1.json`. Champs : `analysis_id`, `analysed_at`
(UTC), `bareme_version`, `score`, `level`, `signals`, `linguistic_status`,
`technical_status`, `exposure`, `recommendations`, `already_clicked`, `model`,
`duration_ms`. Le contrat vérifie que `score == min(100, somme des points)`.
Changements : [notes-changement-I-14.md](../../../docs/contrats/notes-changement-I-14.md).

## Configuration par défaut

| Paramètre | Valeur | Où |
|---|---|---|
| Gabarit linguistique | `v2` (`gabarits/fraude_v2.txt`) | `CONFIG_DEFAUT` |
| Barème | `v2` | `BAREME_DEFAUT` |
| Seuil de fraude (évaluation) | 50 | `BaremeFraude.seuil_fraude` |
| Niveaux | low < 25 ≤ medium < 50 ≤ high < 75 ≤ critical | `BaremeFraude` |
| Délai du modèle | 27 s, sans reprise | `DELAI_LINGUISTIQUE_S` |
| Délai de `safe_inspect` | 5 s | `DELAI_INSPECTION_S` |
| Modèle | `MODELE_DEFAUT` de la passerelle (`qwen2.5:7b`) | `app.llm_gateway` |

Le gabarit v1 et les barèmes v1 et v1.1 restent disponibles (`CONFIGS`, `BAREMES`) et
testés. Un barème ne se modifie pas : toute modification crée une nouvelle version.

## Modes dégradés

| Situation | Statut | Effet |
|---|---|---|
| Modèle indisponible, délai dépassé, sortie non conforme | `linguistic_status = unavailable` | score sur les signaux techniques seuls |
| Prompt refusé par la politique de la passerelle | `linguistic_status = refused` | idem |
| Masquage en échec | `linguistic_status = unavailable` | le modèle n'est pas appelé |
| `safe_inspect` en échec ou hors délai | `technical_status = unavailable` | score sur les signaux linguistiques seuls |
| Décodeur optionnel absent (`safe_inspect`) | `technical_status = partial` | signaux disponibles seulement |

Aucun signal n'est jamais inventé.

## Vie privée

- Le modèle ne reçoit que du texte **masqué**, sans URL.
- Le verdict n'a aucun champ de contenu : ni texte, ni URL, ni domaine, ni valeur
  d'identifiant. L'exposition ne donne que l'identifiant de la trouvaille, sa
  catégorie et le type de donnée.
- Le journal (`app.fraud`) ne contient que le barème, le gabarit, le score, les statuts,
  la durée et des motifs codés.
- Des tests vérifient l'absence de fragments du message dans le journal et le verdict.

## Tests

Depuis `backend/` :

```bash
python -m pytest app/fraud/tests -q
python -m pytest app/contracts_models/tests/test_fraud_verdict.py -q
```

`test_fraude_masquage_reel.py` charge la vraie pile de masquage (spaCy) ; sur une
machine juste en mémoire, arrêter Ollama avant (`ollama stop qwen2.5:7b`). Le modèle
et `safe_inspect` sont simulés partout ailleurs, sauf dans les tests qui lancent le
vrai `safe_inspect` (sans réseau).

## Mesure

```bash
python eval/metrics/mesure_fraude.py --split calibrage            # depuis la racine
python eval/metrics/mesure_fraude.py --split calibrage --limite 4 --out <préfixe>
```

Ollama doit être lancé. Options et règles : [`eval/metrics/README.md`](../../../eval/metrics/README.md).
La partie `test` de `fraude_v1` a été mesurée une seule fois (F1 0,758) et ne se
remesure pas.

## Limites connues

- Rappel de 0,61 au test : une fraude à un seul procédé fort reste sous 50.
- Arabizi mal compris par le modèle (rappel 0,333 au test).
- Usurpation peu relevée.
- Marges minces sur les négatifs durs : codes OTP et sécurité du compte (jusqu'à 45
  points au test pour un message légitime).
- Latence sur CPU proche du budget (p50 ≈ 21 s) ; le premier message après le
  démarrage est lent (39,3 s au test, cause probable : chargement du masqueur).
- `ressemble_marque_connue` ne connaît que les marques réelles de `OFFICIAL_DOMAINS`
  (A).
- Authentification déclarée, jamais vérifiée. Return-Path relevé mais non noté.
- Source d'exposition vide par défaut : la fiche persona est un squelette.

Détail et pistes : ADR-0010, section « Écart et plan ».
