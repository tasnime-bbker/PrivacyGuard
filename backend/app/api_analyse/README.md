# Espace d'analyse — `app/api_analyse`

Routes qui nourrissent les pages de l'espace d'analyse : trouvailles, fiche persona,
risque et mesures. Elles partent des sessions de collecte de A, qui ne sont que lues ici.

## Chaîne

Pour chaque capture d'une session (`integration.depuis_results_json`) :

1. texte vide → ignoré ;
2. identité (`resoudre_entite_amont`) : un homonyme est écarté ;
3. masquage avec portillon : sans donnée de l'utilisateur, rien ne part ;
4. contrôle `MaskedDocument` : un texte encore en clair est bloqué ;
5. classement par le modèle local, avec un repli déterministe sur `other` ;
6. gravité (`scorer_risque`), puis `Finding`.

Le chemin d'URL n'est jamais gardé : seule la racine du domaine reste.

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
| GET | `/api/analyse/{session}/fiche` | Fiche masquée : jetons, codes, comptes de relations, scénarios, graphe. |
| GET | `/api/analyse/{session}/risque` | Évaluation courante, historique des recalculs, actions faites. |
| POST | `/api/analyse/{session}/risque/simuler` | `{"rangs": [...]}` : score si ces actions étaient faites, rien n'est enregistré. |
| POST | `/api/analyse/{session}/actions/{rang}/fait` | Marque une action comme faite ; recalcule. |

Aucune réponse ne contient de valeur en clair, d'URL ni de référence HMAC
(`identifier_ref`). Un domaine qui ressemble à une donnée personnelle devient
`site_non_classe`.

## Codes d'erreur

Forme commune à A : `{"error": {"code": "...", "message": "..."}}`.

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
pas utilisé (`use_gliner=False`). Limite connue : sans GLiNER, le nom d'un tiers n'est
pas toujours masqué.

## Classement

Le modèle local (Ollama) est appelé avec un délai. S'il est absent, chaque document passe
par le repli `other` : `/etat` indique alors `classement: "degrade"` et la page affiche un
bandeau.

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
