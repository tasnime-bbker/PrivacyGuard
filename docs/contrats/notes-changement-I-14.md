# Notes de changement de contrat — I-14 FraudVerdict

- **Émetteur** : Membre B, producteur du contrat (chantier B7, analyse de fraude,
  ADR-0010).
- **Destinataire** : Membre C, consommateur (interface C7).
- **Statut** : I-14 n'est **pas encore fusionné** dans `main` ; ce changement est
  donc fait directement dans `contracts/jsonschema/fraud_verdict.v1.json`, sans
  nouvelle version de schéma.
- **Exigences** : FR-D05, FR-D08.

## 2026-12-07 — deux valeurs ajoutées à `FraudSignalName`

**Changement.** L'énumération `FraudSignalName` (champ `signals[].name`) gagne deux
valeurs linguistiques, relevées par le gabarit d'analyse `fraude_v2` et notées par le
barème `v2` :

| Valeur | Famille | Points (barème v2) | Phrase d'explication fournie |
|---|---|---|---|
| `promesse_irrealiste` | `linguistic` | 20 | « le message promet un gain, un emploi ou un cadeau trop beau » |
| `secret_ou_isolement` | `linguistic` | 20 | « le message demande le secret ou vous détourne de vos vérifications habituelles » |

**Ce qui ne change pas.**
- Aucun champ ajouté, retiré ou renommé.
- Les valeurs existantes ne changent pas.
- `RecommendationCode` ne change pas : les recommandations existantes couvrent ces
  deux procédés. `verifier_par_canal_officiel` est présente à tous les niveaux.
- Un verdict produit avec le barème `v1` ou `v1.1` ne contient jamais ces deux
  valeurs. Le champ `bareme_version` indique le barème utilisé.

**Demande à C.**
1. Ne pas supposer une liste fermée de signaux dans l'interface : afficher
   `signals[].explanation`, ou une traduction indexée par `signals[].name`, avec un
   repli sur `explanation` pour une valeur inconnue.
2. Prévoir les traductions AR et EN des deux nouvelles phrases si l'interface
   traduit par code.

**Vérification.** `backend/app/contracts_models/tests/test_fraud_verdict.py` (aller-retour
JSON avec les deux valeurs) et `test_export_schemas.py` (schéma exporté à jour).

## 2026-12-07 — consommation du moteur, CODEOWNERS et CI

Ces points ne changent pas le contrat. Ils touchent des fichiers hors du périmètre de
B : B ne les modifie pas et demande à leurs propriétaires de décider.

**1. Consommer le moteur (C, interface C7).**
- Point d'entrée : `app.fraud.analyser_message(MessageSuspect(contenu=<octets>,
  kind="text"|"eml", lang=...))`, qui rend un `FraudVerdict`.
- Appel **synchrone et lent** : environ 21 s sur CPU, 30 s au plus. À exposer derrière
  un traitement asynchrone ou un indicateur d'attente, jamais dans un appel HTTP
  bloquant à délai court.
- Les identifiants vérifiés de l'utilisateur (`identifiants`) et la source de ses
  trouvailles (`exposition`) sont à fournir par l'appelant. Sans eux, `exposure` est
  vide.
- Afficher `linguistic_status` et `technical_status` : un statut `unavailable` signifie
  que le score est **partiel**, pas que le message est sûr.
- `analysed_at` est en UTC ; `duration_ms` est la durée côté moteur.
- Le message soumis ne doit pas être conservé par l'API au-delà de l'analyse : le
  moteur n'en garde rien.
- Le premier appel après le démarrage est lent (chargement du masqueur, 39,3 s mesuré).
  Un appel de préchauffage au démarrage du service est recommandé.

**2. CODEOWNERS (fichier partagé).** `/backend/app/fraud/` n'a pas d'entrée dans
`.github/CODEOWNERS`. Proposition, sur le modèle de `/backend/app/er/` :
`/backend/app/fraud/  @membre-b`. Le squelette `/services/analysis/` (à `@membre-b`)
est remplacé par ce module (ADR-0010) ; sa suppression est laissée à une décision
d'équipe.

**3. CI (fichier partagé).** Le job `backend` de `.github/workflows/ci.yml` lance
`ruff` sur tout `backend/` (le module y est inclus par `pyproject.toml`), mais
pytest seulement sur `app/risk/tests` et `app/integration/tests`. Proposition : ajouter
`app/fraud/tests` et `app/contracts_models/tests`. Points d'attention :
- `test_fraude_masquage_reel.py` charge la pile spaCy (comme les tests de
  `app/masking`) ;
- les tests qui lancent le vrai `safe_inspect` ont besoin de `services/safe_inspect/`
  dans l'arbre (présent dans le dépôt) ;
- aucun test n'appelle Ollama.

**4. `backend/pyproject.toml` (fichier partagé, modifié par B).** Deux lignes ajoutées :
`"app/fraud/**/*.py"` dans la liste `include` de ruff, et
`"app/contracts_models/fraud.py" = ["UP042"]` dans `per-file-ignores`, comme pour
les autres énumérations `str, Enum` du contrat.

**Demande à A.** Relire `backend/app/fraud/technique.py` : lancement de
`services/safe_inspect/safe_inspect.py` en sous-processus `-I`, comme
`/api/safe-inspect`, et traduction des drapeaux en signaux. Le code de A n'est pas
modifié. Toute évolution du format de sortie de `safe_inspect` (contrat I-13) est à
signaler à B : `test_adapter_runs_real_safe_inspect_on_text`, `_on_eml` et
`test_expected_technical_signals_match_real_safe_inspect` la détecteraient.
