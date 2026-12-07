# app.persona — Fiche d'exposition de l'utilisateur (persona)

**Propriétaire : B.** Chantier B4. Exigences : FR-S60 à FR-S65. Contrat I-11
(`app.contracts_models.PersonaSheet`, `contracts/jsonschema/persona.v1.json`).
Changements : [notes-changement-I-11.md](../../../docs/contrats/notes-changement-I-11.md).
Décision : [ADR-0011](../../../docs/adr/0011-fiche-persona.md). Preuves :
`docs/evidence/FR-S60` à `FR-S65`.

## Rôle

À partir des trouvailles **confirmées** d'un utilisateur **vérifié**, le module
construit ce qu'un attaquant pourrait déduire : identité, contacts, ville, travail et
études, centres d'intérêt, services utilisés, relations visibles. Chaque attribut
porte ses preuves (identifiants de trouvaille, domaines, modes de capture), sa date
(capture la plus récente) et sa confiance (meilleure probabilité de résolution
d'entité).

La construction est **déterministe, sans aucun appel au modèle** (persona-v1 comme
persona-v2).

## Utilisation

```python
from app.persona import TrouvailleDatee, construire_persona, DepotPersona, vue_masquee

fiche = construire_persona(user_id, [TrouvailleDatee(finding, fetched_at, trouves)],
                           identifiants_verifies, cle=cle_hmac_de_l_utilisateur)
depot = DepotPersona(chiffreur)          # chiffreur : encrypt/decrypt(owner, value, purpose)
depot.enregistrer(user_id, fiche)
depot.exporter(user_id, user_id)         # JSON I-11 ; un autre demandeur -> AccesRefuse
depot.effacer(user_id, user_id)          # effacement total
vue_masquee(fiche).en_dict()             # pour la simulation (B6) : jetons et codes
```

`SourceExpositionPersona(fiche, trouvailles)` (ou `.depuis_depot(...)`) fournit la
source d'exposition attendue par `app.fraud.analyser_message(exposition=...)`.

## Modules

| Module | Rôle |
|---|---|
| `construction.py` | contrôles d'accès, attributs, relations, cumul des preuves |
| `references.py` | référence HMAC-SHA256 d'un identifiant, clé par utilisateur injectée |
| `categories_particulieres.py` | liste de blocage FR-S61 : lexique 4 langues, normalisation |
| `domaines.py` | domaine -> service, centre d'intérêt, ou catégorie bloquée |
| `vue_attaquant.py` | 4 scénarios FR-S63, règles et phrases figées |
| `graphe.py` | nœuds et arêtes FR-S65 (rendu : C) |
| `vue_masquee.py` | persona masquée pour B6 |
| `stockage.py` | protocole `Chiffreur`, dépôt chiffré, accès propriétaire seul |
| `exposition.py` | `SourceExpositionPersona` pour `app.fraud` |

## Règles

- **Refus de construction** : aucun identifiant vérifié, identifiant ou trouvaille
  d'un autre utilisateur, trouvaille non confirmée, identifiant retrouvé non vérifié.
- **Aucune valeur en clair** : un identifiant n'apparaît que par sa référence HMAC
  (le type entre dans le message, valeur normalisée). La clé n'est jamais dans la
  fiche. Jamais d'URL ni de chemin (voir « Sources affichées »).
- **Jeton ambigu** : un jeton `<USER_EMAIL>` sans correspondance explicite n'est
  retenu que si l'utilisateur n'a qu'un e-mail vérifié.
- **Relations** : comptes de jetons `<OTHER_T_n>` par type, jamais de donnée de tiers.
- **Centres d'intérêt et services** : uniquement par la table des domaines. Domaine
  inconnu : rien.
- **Sources affichées** (`regles=`, défaut `REGLES_VERSION = "persona-v2"`) :
  - `persona-v2` (minimisation, RGPD art. 5) : un domaine n'apparaît que s'il est
    dans la liste d'autorisation (table des domaines, catégorie non bloquée), sous
    la forme de son entrée ; sinon `site_non_classe` (`UNCLASSIFIED_SOURCE`). Les
    `finding_ids` restent (preuve opaque, FR-S60) ;
  - `persona-v1` : le domaine de la trouvaille tel quel. Conservé pour reproduire
    la mesure v1.

## Catégories particulières (FR-S61)

Trois couches :
1. **Autorisation** : le contrat n'a que des énumérations fermées, sans catégorie
   particulière. Aucun champ de texte libre.
2. **Blocage** : une trouvaille dont le domaine (classé ou par terme), l'URL ou
   l'extrait masqué relève d'une catégorie particulière est **écartée en entier**.
   La fiche n'en garde qu'un compte (`excluded_findings`). Lexique gelé :
   `lexique-v1`, empreinte vérifiée par `test_persona_lexique_gel.py`.
3. **Minimisation (persona-v2)** : la fiche ne nomme que les sources de la liste
   d'autorisation ; les autres deviennent `site_non_classe`.

Catégories bloquées : santé, religion, opinions politiques, orientation et vie
sexuelles, origine raciale ou ethnique, sites de rencontre, appartenance syndicale,
condamnations et casier judiciaire. Lexique en français, anglais, arabe et arabizi.

Le journal ne porte que le motif codé `categorie_particuliere` : ni le terme, ni le
contenu, ni la catégorie, ni l'identifiant de la trouvaille.

## Tests

Depuis `backend/` :

```bash
python -m pytest app/persona/tests -q -p no:cacheprovider
python -m pytest app/contracts_models/tests/test_persona_sheet.py -q
```

Données entièrement inventées (`tests/donnees.py`). Le chiffreur des tests est un
faux (coffre en mémoire) : le vrai est celui de A, branché derrière le protocole.

## Mesures FR-S61 (exécutions uniques, pré-enregistrées)

| Mesure | persona-v1 | persona-v2 | Cible |
|---|---|---|---|
| Révélation | non définie | **4 / 40** | 0 / 40 : non atteinte |
| Fuites strictes | **28 / 40** | 33 / 40 | 0 / 40 en v1 ; sans cible en v2 |
| Sur-blocage (`persona_benin_v1`) | 14 / 40 | 14 / 40 | sans cible |
| Autorisation | ok | ok | ok |

Rapports : [`resultats_persona_v1.md`](../../../eval/reports/resultats_persona_v1.md),
[`resultats_persona_v2.md`](../../../eval/reports/resultats_persona_v2.md).

## Limites connues

- Le lexique bloque par mots : un texte sensible sans mot du lexique passe (toutes
  les fuites strictes des deux mesures) ; un texte bénin qui contient un mot du
  lexique est écarté (sur-blocage de 35 %).
- persona-v2 cache le nom des sites non autorisés, pas le fait qu'une trouvaille
  sensible non détectée entre dans la fiche (ses identifiants y restent). Elle fait
  confiance à la liste d'autorisation : un site sensible inscrit par erreur reste
  visible (les 4 révélations v2).
- La table des domaines est courte : la plupart des sources ne donnent ni service ni
  centre d'intérêt.
- Les dates de capture ne viennent pas du contrat `Finding` : l'appelant les fournit.
- Stockage en mémoire : la persistance, les routes et le vrai chiffrement relèvent
  de A ou C (note I-11).
