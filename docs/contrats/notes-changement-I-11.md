# Notes de changement de contrat — I-11 Persona

- **Émetteur** : Membre B, producteur du contrat (chantier B4, fiche persona).
- **Destinataires** : Membre C (consommateur : fiche, vue attaquant, graphe) et
  Membre A (routes, chiffrement, Guardian).
- **Statut** : nouveau contrat, `contracts/jsonschema/persona.v1.json`. La partie
  « risque » d'I-11 (GET /risk) : contrat `risk.v1.json` créé avec B5 (section
  ci-dessous), moteur à venir.
- **Exigences** : FR-S60 à FR-S65.

## 2026-12-07 — création de `PersonaSheet` v1

**Contenu.** `backend/app/contracts_models/persona.py` :

| Champ | Contenu |
|---|---|
| `user_id`, `built_at` (UTC), `rules_version` | propriétaire, date de construction, version des règles (`persona-v1`) |
| `attributes[]` | `kind` (énumération fermée), **une** valeur : `identifier_ref` (HMAC hex), `interest` ou `service` (vocabulaires fermés), puis `finding_ids`, `source_domains`, `source_modes`, `observed_at` (UTC), `confidence` |
| `relations[]` | `relation_type` (type de jeton de tiers), `mentions`, `findings` : des comptes |
| `scenarios[]` | `code` (4 scénarios), `attribute_kinds`, `explanation` (phrase figée, FR) |
| `graph` | `nodes` (`id`, `kind`, `label`) et `edges` (`source`, `target`, `kind`) |
| `excluded_findings` | nombre de trouvailles écartées (aucun motif) |

**Garanties du contrat.**
- Aucun champ de texte libre. Domaines, libellés et phrases passent le validateur
  anti-PII en clair (comme `Finding.masked_excerpt`).
- Aucune URL, aucune valeur d'identifiant : seulement une référence HMAC-SHA256 avec
  une clé propre à l'utilisateur, absente de la fiche. La référence n'est **pas**
  réversible et ne s'affiche pas telle quelle.
- Aucune catégorie particulière dans les énumérations (test
  `test_special_categories_are_absent_from_every_vocabulary`).
- Énumérations en `StrEnum` : aucune ligne `per-file-ignores` ajoutée.

**Demande à C.**
1. Afficher les attributs par **type** et par **preuve** (domaine, date, confiance).
   Pour montrer à l'utilisateur sa propre valeur, comparer `identifier_ref` aux
   références de ses identifiants vérifiés, calculées côté serveur : jamais l'inverse.
2. Traduire `scenarios[].explanation` par `code` (AR, EN).
3. Rendre le graphe à partir de `graph.nodes` et `graph.edges` (FR-S65) ; les
   libellés sont des codes ou des domaines.
4. Afficher `excluded_findings` comme « N trouvailles non prises en compte (données
   sensibles) », sans plus de détail.

## 2026-12-07 — règles persona-v2 : minimisation des sources (non encore fusionné)

**Résultat mesuré** (`eval/reports/resultats_persona_v2.md`) : 4 cas sur 40 révèlent
encore une catégorie particulière, tous dus à un site sensible inscrit par erreur
dans la liste d'autorisation ; aucun par un site hors liste, un chemin ou un pseudo.
Détail : [ADR-0011](../adr/0011-fiche-persona.md).

**Pourquoi.** La mesure v1 (`eval/reports/resultats_persona_v1.md`) montre qu'un
filtre par mots laisse passer 28 cas sur 40. En v1, une trouvaille retenue apporte
son **domaine** dans la fiche : le nom d'un site sensible (forum de patients,
application de rencontre…) suffit à révéler la catégorie (FR-S61). persona-v2
applique la minimisation (RGPD art. 5.1.c) : la fiche ne nomme que les sources
qu'elle a le droit de nommer.

**Changements du contrat** (`backend/app/contracts_models/persona.py`, schéma
`persona.v1.json` régénéré, même nom de fichier) :

| Élément | Changement |
|---|---|
| `UNCLASSIFIED_SOURCE = "site_non_classe"` | nouvelle constante exportée : libellé générique d'une source hors liste d'autorisation |
| `attributes[].source_domains[]` | chaque élément : longueur ≥ 1, motif `^[^/\s]+$` (jamais un chemin ni un texte avec espace) |
| `rules_version` | `persona-v2` par défaut ; `persona-v1` reste possible |

Le changement est **compatible** pour un consommateur : les champs et leurs types ne
changent pas. Le motif refuse seulement des valeurs que v1 ne produisait déjà pas.

**Règles v2** (`app.persona.construction`, `REGLES_VERSION = "persona-v2"`) :
- un domaine n'apparaît (preuves, nœuds `source` du graphe) que s'il figure dans la
  liste d'autorisation (`ClassementDomaines`, catégorie non bloquée), sous la forme
  **de son entrée** (`fr.linkedin.com` -> `linkedin.com`) ; sinon `site_non_classe` ;
- jamais de chemin d'URL (inchangé) ;
- centres d'intérêt et services : seulement d'un domaine autorisé, et seulement si
  le filtre n'écarte pas la trouvaille (inchangé) ;
- `finding_ids` conservés : identifiants opaques, nécessaires comme preuve (FR-S60).

**Demande à C.**
1. Afficher `site_non_classe` comme « site non classé » (AR, EN à traduire), sans
   chercher à retrouver le domaine.
2. Dans le graphe, plusieurs attributs peuvent pointer vers **un seul** nœud source
   `site_non_classe` : ne pas en déduire que les trouvailles viennent du même site.
3. Pour montrer à l'utilisateur la page d'origine d'une preuve, passer par
   `finding_ids` et les trouvailles de son propre scan, jamais par la fiche.

**Vérification.** `test_persona_sheet.py` (libellé générique accepté, chemin refusé),
`app/persona/tests/test_persona_regles_v2.py`, `test_export_schemas.py`.

## 2026-12-07 — partie risque : création de `RiskAssessment` v1 (B5)

**Nouveau contrat, rien ne casse.** `backend/app/contracts_models/risk.py`, schéma
`contracts/jsonschema/risk.v1.json` (nouveau fichier). `PersonaSheet` et les autres
schémas ne changent pas. Exigences : FR-S70, FR-S71, FR-S72, FR-S74. Le moteur de
calcul n'existe pas encore : il viendra en phase 2 de B5. Un exemple complet est
fourni dans `docs/contrats/exemples/risk.v1.R02.json` (cas R02 de
`eval/reports/cas_reference_risque_v1.md`, données fictives).

| Champ | Contenu |
|---|---|
| `user_id`, `assessed_at` (UTC), `bareme_version` | propriétaire, date, version du barème (`exposition-v1`) |
| `status` | `ok` ; `partiel` (sans fiche persona) ; `vide` (aucune trouvaille retenue) |
| `global_score`, `level` | entier de 0 à **99** ; `low` < 25 ≤ `medium` < 50 ≤ `high` < 75 ≤ `critical` |
| `scenarios[]` | exactement 5, dans l'ordre : `usurpation`, `phishing_cible`, `harcelement`, `reputation`, `fraude_financiere` ; `score`, `level` |
| `contributions[]` | une par trouvaille retenue : `finding_id`, `er_status` (`confirmed` ou `to_review`), `er_confidence` ≥ 0,5, `visibility`, `freshness`, `freshness_known`, `data_types`, puis l'entrée dominante (`scenario`, `data_type`, `sensitivity`, `exploitability`, `risk`), `points` (part du score) et `per_scenario` (5 entrées) |
| `actions[]` | `rank`, `code` (4 codes), `finding_ids`, `effort` (`faible`, `moyen`, `eleve`), `gain`, `gains_by_scenario` (5) |
| `flags` | `fraicheur_inconnue` (nombre), `sans_persona` |
| `excluded_findings` | trouvailles écartées par FR-S61 (nombre seulement, aucun motif) |

**Garanties du contrat (validateurs).**
- **Aucun texte libre** : codes fermés, nombres, dates, identifiants opaques
  (anti-PII). Un test parcourt le schéma pour le vérifier.
- **Parts = score** à ±1, au global et pour chaque scénario.
- **Risque recalculable** : chaque `risk` est égal à
  min(0,99, sensibilité × exploitabilité × visibilité × fraîcheur × confiance ER).
- **Entrée dominante cohérente** : elle correspond au risque maximal.
- **Score borné** : aucun scénario au-dessus du global ; jamais 100.
- **Actions triées** par gain décroissant, puis par effort croissant. Les rangs se
  suivent, sans doublon, et ne visent que des trouvailles listées.
- **Statut et indicateurs cohérents** : `vide` signifie aucune contribution et un
  score de 0 ; `partiel` va avec `sans_persona` ; `fraicheur_inconnue` compte les
  `freshness_known` faux.

**Correspondance avec la fiche persona (Q1).** Les 4 scénarios de la vue attaquant
(`AttackerScenarioCode`) ne sont pas ceux du score. Le barème fixe la table
suivante :

| Scénario de la fiche | Scénario du score |
|---|---|
| `usurpation_identite` | `usurpation` |
| `hameconnage_cible` | `phishing_cible` |
| `reinitialisation_compte` | `usurpation` |
| `harcelement` | `harcelement` |

**Demande à C** (l'interface reste à C, Q8).
1. Traduire les codes (scénarios, niveaux, actions, efforts, types de donnée) en
   FR, AR et EN. Le contrat ne porte aucune phrase.
2. Afficher le score avec son niveau, puis les 5 scénarios.
3. Afficher les contributions avec leurs parts (FR-S72). Pour montrer une trouvaille,
   passer par `finding_id` et le scan de l'utilisateur.
4. Afficher le plan d'action dans l'ordre de `rank` (FR-S74).
5. Pour `to_review`, afficher « à confirmer ». Pour `fraicheur_inconnue` > 0,
   indiquer que la date est inconnue et que le score est un majorant.
6. Pour `partiel`, indiquer que l'évaluation est incomplète sans fiche persona.

**Propositions à A (non bloquantes, Q4 et Q5).**
1. **`published_at` optionnel** : une date de publication de la source, distincte de
   `fetched_at`, à ajouter à `RawCapture` ou à fournir à côté du `Finding`. Sans cette
   date, la fraîcheur vaut 1,0 (pire cas) et l'indicateur `fraicheur_inconnue` est
   levé. Le moteur la recevra par `EntreeRisque(publiee_le=...)`, comme
   `TrouvailleDatee` pour la fiche persona. Le contrat `Finding` n'est pas modifié.
2. **Mode « archive »** : un `CaptureMode.archive` (pages d'archives du web) pour
   appliquer la visibilité 0,3 du cahier des charges §4.8. La constante
   `VISIBILITE_ARCHIVE` est déjà réservée dans le barème ; aucun mode ne la produit
   aujourd'hui. Ajouter une valeur à `CaptureMode` change un contrat à trois
   propriétaires : c'est à décider ensemble.
3. **Indexation** : savoir si une `public_page` est indexée par un moteur de recherche
   (visibilité 1,0 au lieu de 0,7). Le moteur la recevra par
   `EntreeRisque(indexee=...)` ; par défaut, la page est considérée non indexée.
4. **Route** `GET /risk` : le demandeur doit être le propriétaire, comme pour
   `GET /persona`. Elle viendra avec le moteur.

**Vérification.** `backend/app/contracts_models/tests/test_risk_assessment.py`,
`test_export_schemas.py` (schéma à jour), `backend/app/risk/tests/test_bareme_exposition.py`.

**Mise à jour (B5, phases 2 à 4).** Le contrat n'a **pas changé** depuis sa création :
même `risk.v1.json`, même barème (empreinte `891fb14e…`).
- **Moteur** : `app.risk.evaluer_risque` produit le `RiskAssessment`, et
  `app.risk.simuler_action` l'évaluation après une action.
- **Branchement de la fiche persona** : `types_depuis_persona(fiche)`.
- **Historique (FR-S73)** : `DepotRisque`, sur le modèle de `DepotPersona`, avec le
  même protocole `Chiffreur` et la finalité `risk-assessment-v1`. Il est réservé au
  propriétaire, et son effacement est total.
- **`RapportMensuel.en_dict()`** : codes et chiffres pour A (déclenchement A4) et C
  (rendu).
- **Parts** : arrondies par la méthode des plus forts restes. Elles somment
  exactement à S arrondi au centième, donc toujours au score à ±1.
- **Décision** : [ADR-0012](../adr/0012-score-exposition.md).

Pour A, en plus des propositions ci-dessus :
1. **Route `GET /risk`** : la dernière évaluation, réservée au propriétaire.
2. **Route `GET /risk/history`** : l'historique ou son export.
3. **Route `DELETE /risk`** : effacement total, comme pour `/persona`.
4. **Branchement** du chiffreur réel et d'une table chiffrée.

## Routes, chiffrement et accès : hors du périmètre de B

Ces points ne changent pas le contrat. Ils touchent du code de A ou C : B ne le
modifie pas.

**1. Routes (A ou C).** À exposer :
- `GET /persona` : `DepotPersona.lire(demandeur, user_id)` ;
- `GET /persona/export` : `DepotPersona.exporter(...)` (FR-S64), JSON I-11 ;
- `DELETE /persona` : `DepotPersona.effacer(...)` (FR-S62), effacement total.
Le demandeur est l'utilisateur authentifié ; `AccesRefuse` -> 403 (ou 404 pour ne
pas révéler l'existence). Toute autre personne que le propriétaire est refusée.
Proposition : faire passer ces routes par Guardian (`check`, `audit`) avec une
action « persona.read / export / delete », sans contenu dans l'audit.

**2. Chiffrement (A).** `DepotPersona` attend un `Chiffreur` de même signature que
`ScanArchive.encrypt` / `decrypt` (AES-GCM, clé dérivée par propriétaire). Finalité :
`BUT_PERSONA = "persona-sheet-v1"`. Le dépôt en mémoire est à remplacer par une
table chiffrée (une ligne par utilisateur), effacée en entier par `DELETE`.

**3. Clé HMAC (A).** `construire_persona(..., cle=...)` attend une clé de 32 octets
au moins **par utilisateur**, stockée hors de la fiche (par exemple dérivée par HKDF
de la clé maîtresse, avec une information distincte de celle du chiffrement).
Effacer cette clé rend toutes les références de l'utilisateur inutilisables.

**4. Dates de capture.** `Finding` n'a pas de date. La construction reçoit
`TrouvailleDatee(finding, fetched_at, identifiants)` : `fetched_at` vient de la
`RawCapture`, `identifiants` des correspondances de la porte d'occurrence. Le
contrat `Finding` n'est pas modifié.

**5. CI (fichier partagé).** Le job `backend` de `.github/workflows/ci.yml` lance
pytest sur `app/risk/tests` et `app/integration/tests` seulement. Proposition :
ajouter `app/persona/tests` et `app/contracts_models/tests`. Les tests persona ne
chargent ni spaCy ni Ollama.

**6. `backend/pyproject.toml` (fichier partagé, modifié par B).** Une ligne ajoutée
à la liste `include` de ruff : `"app/persona/**/*.py"`, et le commentaire mis à jour.
`backend/app/persona/pyproject.toml` est supprimé, comme ceux de `er` et `risk`.
CODEOWNERS a déjà `/backend/app/persona/  @membre-b` : rien à changer.

**Vérification.** `backend/app/contracts_models/tests/test_persona_sheet.py`,
`test_export_schemas.py` (schéma exporté à jour) et `backend/app/persona/tests/`.
