# ADR-0004 — Interface de la passerelle LLM et écart au squelette

- **Statut :** Proposé — la défense contre l'injection est désormais décidée en [ADR-0009](0009-politique-de-la-passerelle-llm.md) (voir la note du 2026-12-07 en fin de document)
- **Date :** 2026-12-04 (révisé le 2026-12-05 : ajout du paramètre `reprise`)
- **Décideurs :** membre B, à valider par A (chemin sensible, deux approbations)
- **Membre porteur :** B
- **Exigences liées :** FR-S32 (politique de choix du LLM), FR-S33 (sorties JSON validées par schéma), NFR-06 (performance), ADR-0002 (choix du modèle local)

## Contexte et problème

Le chantier B0 implémente `backend/app/llm_gateway/`, seule porte du projet vers un modèle de langage. Un squelette de ce paquet avait été committé en amont — signatures et docstrings, sans logique. En écrivant le corps, deux écarts avec ce squelette se sont imposés. Cet ADR les fige, car le paquet est co-détenu A et B et chaque appelant futur (B2, B4, B6, B7) dépendra de cette interface.

Il ne s'agit pas de rediscuter le choix du modèle : il est tranché en ADR-0002 (qwen2.5:7b via Ollama, température 0, graine 42, sortie JSON forcée, un seul appel par message). Cet ADR porte uniquement sur l'**interface** de la passerelle et sa **mise en œuvre**.

## Ce que le squelette prévoyait

- Deux fonctions : `generate(masked_prompt, schema)` et `validate_output(raw, schema)`.
- Dépendances d'exécution annoncées : `httpx`, `pydantic`, `tenacity`.

## Décision — ce qui est retenu

**Interface : deux fonctions, pas une.**

- `interroger_modele(prompt, …) -> str` — accès bas niveau, renvoie la **réponse brute** du modèle.
- `interroger_modele_valide(prompt, schema, …) -> schema` — **point d'entrée recommandé** : impose le schéma au niveau de l'API Ollama, appelle `interroger_modele`, puis **valide** la sortie. Une sortie non conforme lève `SortieNonConforme`, **sans relance**.

Ce découpage conserve la garantie du squelette — « seule porte vers un modèle, sortie validée par schéma JSON strict » — en la **centralisant** dans `interroger_modele_valide`, plutôt que de la confier à chaque appelant. La fonction `validate_output` isolée du squelette disparaît : la validation n'est pas une étape que l'appelant orchestre, c'est une propriété de la passerelle.

**Transport : `urllib` de la bibliothèque standard, pas `httpx`.**

Le harnais `eval/metrics/bench_models.py`, d'où le code est extrait, parle déjà à Ollama avec `urllib`. Un seul point de terminaison (`/api/chat`), des appels synchrones : `httpx` n'apporte rien ici et ajouterait une dépendance. La couche HTTP se simule trivialement dans les tests (`urllib.request.urlopen`), qui tournent donc sans Ollama.

**Reprise : écrite à la main, pas `tenacity`.**

La politique est volontairement minimale — **une seule** nouvelle tentative, sur erreur réseau, délai dépassé ou erreur serveur 5xx ; **aucune** sur une erreur 4xx (modèle absent, requête invalide → `ModeleIndisponible`) ni sur un contenu mal formé. Une boucle maigre exprime cela en quelques lignes. `tenacity` est une bibliothèque de politiques de reprise riches (back-off, jitter, conditions) : surdimensionnée pour une reprise unique, et une dépendance de plus.

**Validation : `pydantic`, pas `jsonschema`.**

Le dépôt valide avec `pydantic` : `backend/app/contracts_models` définit les modèles, et `contracts/jsonschema/*.json` en est **exporté** (`export_schemas.py`). Aucun code du dépôt n'importe `jsonschema` et il n'est déclaré nulle part. Réutiliser `pydantic` — déjà présent — respecte la consigne « aucune dépendance nouvelle » et aligne la passerelle sur les contrats du projet. Le `schema` attendu est donc un **modèle pydantic**, dont `model_json_schema()` sert aussi à contraindre Ollama.

**Rejet sans boucle.** Conformément à ADR-0002 (« rejeter sans réessai infini ce qui reste non conforme »), une sortie non conforme au schéma n'est **jamais** une occasion de relancer le modèle : elle lève `SortieNonConforme`. La reprise ne concerne que le transport, pas le contenu.

## Révision 2026-12-05 — reprise désactivable (`reprise=False`), additive

Besoin venu de **B2** (classification des signalements), dont le budget par document est serré. Par défaut, la passerelle retente **une fois** sur délai dépassé, ce qui porte le pire cas à **deux** fois `delai_s`. Or l'appel est **local et déterministe** (température 0, graine fixe) : un délai dépassé se reproduit à l'identique à la reprise. On doublerait donc le pire cas **sans aucune chance** de succès — la reprise, utile sur une panne réseau passagère, n'a pas de sens ici.

**Décision :** ajout d'un paramètre **`reprise: bool = True`** à `interroger_modele` et `interroger_modele_valide`. L'ajout est **purement additif** : le défaut `True` conserve exactement la politique décrite plus haut et **aucun appelant existant n'est touché**. À `reprise=False`, l'unique reprise est supprimée et l'erreur passagère (réseau, délai, 5xx) remonte au **premier** échec ; le pire cas redevient un seul `delai_s`. Une erreur 4xx et une sortie non conforme restent, comme avant, sans reprise.

B2 appelle donc avec `reprise=False` et `delai_s=25`, ce qui plafonne le traitement d'un document à **25 s** — dans le budget du cahier des charges, avec une marge confortable sur la latence médiane mesurée en ADR-0002. La politique par défaut reste inchangée pour tout autre appelant.

## Conséquences

- Les appelants utilisent `interroger_modele_valide` avec un modèle pydantic décrivant leur sortie attendue (par ex. un modèle de `contracts_models`). `interroger_modele` reste disponible pour les cas qui veulent gérer la sortie eux-mêmes.
- Les dépendances de la passerelle se réduisent à `pydantic` (déjà présent dans `backend/requirements.txt`) ; `httpx`, `tenacity` et `jsonschema` ne sont pas introduits. Depuis la réorganisation (ADR-0005), elles ne sont plus déclarées dans un `requirements.txt` propre au paquet.
- Le squelette `gateway.py` et son test placeholder sont supprimés (rien ne les importait).
- Le paramètre `reprise` (révision du 2026-12-05) est additif et sans effet par défaut ; seul B2 l'active à `False`. Deux tests couvrent `reprise=False` (pas de seconde tentative sur erreur réseau et sur délai dépassé) et sa transmission par `interroger_modele_valide`.
- Le paquet est co-détenu A et B : ces choix — y compris la révision `reprise` — passent en revue à deux approbations.

## Limite assumée et datée — l'injection de prompt n'est pas encore traitée

La défense contre l'**injection de prompt** n'est **pas** mise en œuvre dans B0 à la date de cet ADR (2026-12-04). La passerelle transmet le prompt tel quel ; elle suppose que l'entrée est déjà masquée (responsabilité de `backend/app/masking`, en amont) mais ne se défend pas contre un contenu hostile cherchant à détourner la consigne.

Ce traitement relèvera du chantier **B2** : **délimiteurs** encadrant le contenu non fiable et **consigne système** explicite isolant les instructions des données. C'est une limite **assumée et datée**, consignée ici pour qu'elle soit traitée au bon endroit, pas un oubli.

## Suivi

La passerelle sera reconfrontée aux chiffres de performance d'ADR-0002 lors des mesures de la semaine 13 (chantier B8). Si B2 déplace la frontière entre « valider » et « se défendre », cet ADR sera mis à jour.

## Note du 2026-12-07 — la défense d'injection relève désormais de B0 (ADR-0009)

La « limite assumée et datée » ci-dessus est levée. La défense contre l'injection
de prompt a été traitée dans la passerelle même (chantier **B0**), et non
seulement dans B2, par une politique de forme appliquée à chaque appel :
- jetons et PII de forme fixe contrôlés en entrée ;
- structure des délimiteurs vérifiée ;
- URL et PII refusées en sortie ;
- longueurs bornées ;
- aucun outil transmis.

B2 garde sa part : la consigne système, et le gabarit qui délimite la donnée et la
neutralise avant insertion.

L'interface décrite ici reste valable. Les nouveaux paramètres de
`interroger_modele` et `interroger_modele_valide` (`destination`, `utilisateur`,
`consentement`, `limites`, `sur_consommation`) sont **additifs**, et leurs
défauts conservent le comportement d'origine pour tout appel conforme.
Décision, limites connues et résultats mesurés :
[ADR-0009](0009-politique-de-la-passerelle-llm.md).
