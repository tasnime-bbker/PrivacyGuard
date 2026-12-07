# Notes de changement de contrat — I-11 Persona

- **Émetteur** : Membre B, producteur du contrat (chantier B4, fiche persona).
- **Destinataires** : Membre C (consommateur : fiche, vue attaquant, graphe) et
  Membre A (routes, chiffrement, Guardian).
- **Statut** : nouveau contrat, `contracts/jsonschema/persona.v1.json`. La partie
  « risque » d'I-11 (GET /risk) viendra avec B5.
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
