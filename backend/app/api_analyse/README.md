# Espace d'analyse — `app/api_analyse`

Routes qui nourrissent les pages de l'espace d'analyse : trouvailles, fiche persona,
risque et mesures. Elles partent des sessions de collecte de A, qui ne sont que lues ici.

## Chaîne

Pour chaque capture d'une session (`integration.depuis_results_json`) :

1. texte vide → ignoré ;
2. identité (`resoudre_entite_amont`) : un homonyme est écarté ;
3. masquage avec portillon : sans donnée de l'utilisateur, rien ne part ; les noms de
   tiers restés en clair deviennent `<OTHER_PERSON_n>` (NER spaCy) ;
4. contrôle `MaskedDocument` : un texte encore en clair est bloqué ;
5. classement : d'abord les règles déterministes (`regles.py`, sans appel au modèle),
   sinon le modèle local, avec un repli déterministe sur `other` ;
6. gravité (`scorer_risque`), puis `Finding`.

Le chemin d'URL n'est jamais gardé : seule la racine du domaine reste.

Une découverte que le barème rejette mais qui contient un mot entier du nom vérifié
devient « à revoir » avec le signal `nom_seul` (homonyme possible) : elle est masquée
mot par mot (`masqueur_nom_seul`, bloquée si un mot reste en clair) et montrée, mais
sa probabilité reste 0,0 et elle ne compte pas dans le risque tant que l'utilisateur
ne l'a pas confirmée ; confirmée, elle passe à 0,85. Le bilan de `/etat` (comptes
seuls) vérifie vides + écartées + sans donnée + bloquées + classées = captures.

La chaîne tourne dans un **sous-processus** (`python -m app.api_analyse.travailleur`) :
un plantage natif de spaCy ne fait pas tomber le serveur. Seules des trouvailles déjà
masquées reviennent au processus principal.

## Identifiants de l'utilisateur

Ne servent d'identifiants que :

- le nom, l'e-mail et le téléphone que l'utilisateur a saisis ;
- le nom affiché et le pseudo des comptes qu'il a confirmés.

Un attribut seulement collecté ne devient jamais un identifiant.

## Routes

| Méthode | Chemin | Rôle |
|---|---|---|
| POST | `/api/analyse/{session}` | Lance l'analyse (202). |
| GET | `/api/analyse/{session}/etat` | `non_lancee`, `en_cours`, `terminee` ou `echouee` ; progression ; `classement` (`ok`, `degrade`, `partiel`). |
| GET | `/api/analyse/{session}/trouvailles` | Trouvailles masquées : domaine, catégorie, gravité, probabilité, statut, extrait, dates. |
| PUT | `/api/analyse/{session}/trouvailles/{id}/decision` | `{"decision": "moi" \| "pas_moi"}` ; recalcule la fiche et le risque. |
| GET | `/api/analyse/{session}/origines` | Texte d'origine des trouvailles, identifiants de la session et comptes choisis, pour l'affichage au propriétaire seul. `Cache-Control: no-store`, rien journalisé, jamais envoyé au modèle. Les textes sont relevés à la fin de l'analyse dans l'instantané analysé (empreinte vérifiée) et gardés en mémoire avec elle : la route ne relit jamais la collecte de A. `relations` : une entrée par apparition d'un tiers (`plateforme`, `contexte` : `commentaires`, `mentions` ou `textes`, `personne` : clé HMAC opaque, sel aléatoire propre à l'analyse et jamais transmis) ; aucun nom de tiers ne sort, les noms de l'utilisateur sont exclus. |
| GET | `/api/analyse/{session}/fiche` | Fiche masquée : jetons, codes, comptes de relations, scénarios, graphe. |
| GET | `/api/analyse/{session}/risque` | Évaluation courante, historique des recalculs, actions faites. |
| POST | `/api/analyse/{session}/risque/simuler` | `{"rangs": [...]}` : score si ces actions étaient faites, rien n'est enregistré. |
| POST | `/api/analyse/{session}/actions/{rang}/fait` | Marque une action comme faite ; recalcule. |

| POST | `/api/simulation/{session}/message` | `{"lang", "autorises"}` : message d'entraînement en aperçu, avec le niveau courant. |
| POST | `/api/simulation/{session}/{simulation}/resultat` | `{"issue", "indices"?}` : débrief et nouveau niveau. |
| GET | `/api/simulation/{session}/historique` | Niveau, résultats passés et état de l'accès (`acces`). |
| POST | `/api/fraude/analyse` | `{"texte", "lang", "session_id"?}` : verdict `FraudVerdict`. |
| GET | `/api/evaluations` | Mesures enregistrées, critère par critère. |
| GET | `/api/evaluations/{rapport}` | Texte du rapport (`.md`) d'une mesure du registre. |

`main.py` n'a qu'un routeur à inclure : `app.api_analyse.routes.router` (il contient
les routeurs de la simulation, de la fraude et des mesures).

Aucune réponse ne contient de valeur en clair, d'URL ni de référence HMAC
(`identifier_ref`). Un domaine qui ressemble à une donnée personnelle devient
`site_non_classe`.

### Entraînement

- **Aperçu seulement** : B produit le message (jetons `<USER_…>`, jamais une valeur) et
  l'affiche dans l'application. Aucun message n'est envoyé d'ici. L'envoi, le
  remplacement des jetons (`assembler`) et la page du lien relèvent de C.
- **Accès** : en local (`AUTH_ENABLED=false`), l'aperçu est permis. Avec
  l'authentification, il faut l'âge vérifié (A, `age_verified`) **et** le consentement
  (C). Tant que C n'a pas branché le sien (`ServicesSimulation.consentement`), la réponse
  est 403 `CONSENTEMENT_ABSENT`.
- **Personnalisation** : la fiche masquée (trouvailles confirmées) et les attributs que
  l'utilisateur coche (`autorises`). Sans fiche, le message reste générique.
- **Niveau** : commence à 1 et suit `niveau_suivant`. Il ne baisse jamais en silence :
  sans scénario possible au niveau courant, la réponse est 409 `AUCUN_SCENARIO`.
- **Modèle** : il n'écrit que l'objet et une accroche ; sinon, le message vient du
  gabarit (`generation: "gabarit"`).
- L'état (niveau, résultats) vit en mémoire et disparaît avec la session de A.

### Vérifier un message

- Refusé (503) si le masquage n'est pas installé : aucun texte ne part vers le modèle.
- Avec `session_id`, les identifiants de l'utilisateur deviennent des jetons et les
  trouvailles confirmées indiquent la source probable (`exposure`). Sans session,
  l'analyse marche quand même.
- Le texte n'est ni gardé ni journalisé. Limite : 20 000 caractères.

### Mesures

Registre fermé dans `evaluations.py` : pour chaque rapport, le fichier et les critères
(chemin dans le JSON, comparaison, objectif). Les objectifs viennent du cahier des
charges ou du pré-enregistrement de la mesure ; un critère « publié sans cible » a
`objectif: null`. Le détail `cas` / `messages` des rapports ne sort jamais. Un test
vérifie que chaque critère se lit dans les vrais rapports du dépôt.

## Codes d'erreur

Forme commune à A : `{"error": {"code": "...", "message": "..."}}` (voir `erreurs.py`).

| Code | HTTP | Cas |
|---|---|---|
| `SESSION_ABSENTE` | 404 | Session inconnue ou appartenant à un autre compte. |
| `TROUVAILLE_INCONNUE` | 404 | Identifiant de trouvaille inconnu. |
| `ACTION_INCONNUE` | 404 | Rang d'action absent de l'évaluation courante. |
| `ANALYSE_NON_LANCEE` | 409 | Résultats demandés avant le lancement. |
| `ANALYSE_EN_COURS` | 409 | Analyse en cours (résultats, ou second lancement). |
| `ANALYSE_ECHOUEE` | 409 | Le travailleur a échoué ; le code précis est dans `/etat`. |
| `COLLECTE_EN_COURS` | 409 | La collecte de A n'est pas finie. |
| `AUCUNE_CONFIRMATION` | 409 | Aucune trouvaille confirmée : pas de fiche. |
| `MASQUAGE_INDISPONIBLE` | 503 | Presidio, spaCy ou leurs modèles sont absents : rien n'est lancé. |
| `CLES_MANQUANTES` | 503 | Clé absente ou invalide ; le message nomme la variable. |
| `AGE_NON_VERIFIE` | 403 | Entraînement, authentification active, âge non vérifié. |
| `CONSENTEMENT_ABSENT` | 403 | Entraînement, authentification active, sans consentement (C). |
| `AUCUN_SCENARIO` | 409 | Aucun scénario au niveau courant avec les attributs cochés. |
| `SIMULATION_INCONNUE` | 404 | Identifiant de simulation inconnu. |
| `DEJA_REPONDU` | 409 | La simulation a déjà une réponse. |
| `INDICES_INVALIDES` | 422 | Une case cochée ne correspond à aucun indice du message. |
| `RAPPORT_INCONNU` | 404 | Rapport hors du registre. |
| `RAPPORT_ABSENT` | 404 | Rapport du registre dont le texte manque. |

Codes possibles dans `/etat` → `erreur` : `MASQUAGE_INDISPONIBLE`, `DELAI_DEPASSE`,
`ANALYSE_ECHOUEE`, `RECALCUL_ECHOUE`.

## Clés

Deux variables **dédiées**, sans valeur par défaut (voir `.env.example`) :

- `ANALYSE_ENCRYPTION_KEY` : 32 octets en base64 URL. Sert au chiffrement AES-GCM de
  la fiche et de l'historique, avec une clé dérivée (HKDF) par propriétaire.
- `PERSONA_HMAC_KEY` : au moins 32 octets en base64 URL. Sert de clé maîtresse des
  références HMAC, avec une clé dérivée par utilisateur.

```
python -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Elles ne sont pas dérivées de `SCAN_ENCRYPTION_KEY`.

## Masquage

```
pip install -r requirements-masquage.txt
python -m spacy download fr_core_news_md
python -m spacy download en_core_web_md
```

La disponibilité est vérifiée sans importer spaCy (`masquage_disponible`). GLiNER n'est
pas utilisé (`use_gliner=False`). Les noms de tiers sont donc repris après le masquage
par la reconnaissance d'entités spaCy (`masquer_tiers`, modèles partagés avec le masquage) :
chaque personne restée en clair devient `<OTHER_PERSON_n>`, même nom → même jeton, sans
toucher aux jetons existants. spaCy rate des noms dans les textes mêlant français et
dialecte tunisien en alphabet latin : un complément (`noms_en_majuscules`) masque aussi
toute suite d'au moins deux mots à majuscule, hors liste d'exclusions (titres, mots de
début de phrase, écoles, villes, plateformes, mois, jours). Masquer un peu trop est
accepté. Limite : un nom tout en minuscules que spaCy ne reconnaît pas reste en clair.

## Classement

**Règles d'abord.** Une capture reconnue reçoit sa catégorie sans appel au modèle :
réseau social (profil, profil choisi, section IDCrawl de plateforme) → `identity` avec la
rubrique `comptes` (aucune règle ne décide `old_account`, « ancien compte »),
annuaire et courtier → `contact`, certificat → `identity`, événement → `other` ; chaque
trouvaille reçoit aussi une `rubrique` de l'espace (`comptes`, `coordonnees`, `lieux`,
`etudes_travail`, `agenda`, `photos`, `proches`, `fuites`, `identite`, `ancien_compte`,
`autre`), qui
complète les six catégories du contrat sans les changer. Le bilan compte ces trouvailles
dans `regles`. Une trouvaille `nom_seul` venue d'un agrégateur est marquée
`homonyme_probable`, jamais si elle porte un autre identifiant vérifié (e-mail,
téléphone, pseudo) ni si elle vient d'un profil choisi. La vue d'une trouvaille donne
aussi l'`agent` qui l'a trouvée, utile quand le domaine est inconnu.

Le modèle local (Ollama) est appelé avec un délai. S'il est absent, chaque document passe
par le repli `other` : `/etat` indique alors `classement: "degrade"` (les trouvailles
classées par règle ne comptent pas) et la page affiche un
bandeau. Le travailleur signale chaque repli par une ligne `{"repli": "<NomErreur>"}`
sur sa sortie d'erreur ; le lanceur journalise le nombre de replis par motif (nom de
classe d'erreur seulement, jamais de texte).
Au premier `LimiteDebitAtteinte` (fournisseur externe saturé) d'une analyse, les captures
restantes passent directement en repli avec ce motif, sans nouvel appel ; les autres
erreurs ne changent rien, et l'analyse suivante repart normalement.

## Conservation et effacement

- L'état d'une analyse vit **en mémoire**, rattaché à la session de A. Quand A efface
  une session, l'analyse est effacée à la lecture suivante. A n'a rien à appeler.
- La fiche et l'historique du risque ne sont gardés que **chiffrés**, en mémoire.
- Les réponses « c'est moi / pas moi » sont gardées dans
  `<PRIVACYGUARD_STATE_DIR>/analyse/decisions.jsonl` : une ligne par réponse, avec
  l'empreinte du contenu, sans texte. Elles sont reprises à l'analyse suivante.
- L'instantané des résultats est lu par la même fonction que l'export JSON de A
  (`save_session_results`), qui réécrit le fichier de résultats de la session.

**Appel à ajouter côté A** lors de l'effacement d'un compte (`DELETE /api/me/data`) :

```python
from app.api_analyse.routes import obtenir_services

obtenir_services().journal.effacer(account.id)
```

`JournalAnalyse.effacer(user_id)` réécrit le journal de façon atomique et rend le nombre
de réponses retirées.

## Limites

- **Historique** : la courbe ne montre que les recalculs réels de la session (lancement,
  décisions, actions faites). Aucun point n'est inventé ; une relance repart de zéro.
- **Docker** : l'image du backend ne copie pas `eval/reports`. Les rapports d'évaluation
  ne sont donc pas lisibles dans le conteneur, et la page correspondante affiche un état
  vide explicite.

## Tests

```
python -m pytest app/api_analyse/tests
```

Sessions, lanceur, masqueur et classeur sont doublés, et les données sont inventées. Les
tests du lanceur démarrent un vrai sous-processus, avec un script factice.
