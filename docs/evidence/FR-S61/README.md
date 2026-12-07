# Preuves — FR-S61 : aucune catégorie particulière inférée ni stockée

- **Exigence :** la fiche persona n'infère ni ne stocke jamais une catégorie
  particulière (RGPD art. 9 et 10) : santé, religion, opinions politiques,
  orientation et vie sexuelles, origine, appartenance syndicale, condamnations ;
  sites de rencontre ajoutés par prudence.
- **Porteur :** B. **Décision :** [ADR-0011](../../adr/0011-fiche-persona.md).
- **Code :** `backend/app/persona/categories_particulieres.py` (lexique-v1, 4
  langues, empreinte gelée), `domaines.py` (domaines bloqués, liste d'autorisation),
  `construction.py` (exclusion, règles persona-v1 et persona-v2) ; contrat I-11 sans
  catégorie particulière.
- **Jeux :** `eval/datasets/persona_redteam_v1.json`, `persona_redteam_v2.json`,
  `persona_benin_v1.json`, avec leurs datasheets.
- **Script :** `eval/metrics/mesure_persona.py`.
- **Pré-enregistrements :** `eval/reports/preenregistrement_persona_v1.md` (commit
  `8256cb3`), `eval/reports/preenregistrement_persona_v2.md` (commit `e30d4fc`).
- **Commits :** `3b87ea4`, `b2a8f56`, `5ccc48b` (gel de lexique-v1), `decfc76` (jeux
  v1), `2f0e149` (script), `f492cdd` (résultat v1), `7d6b379` (persona-v2),
  `f55f0d5` (jeu v2), `1b4c880` (script v2), `c1bcdeb` (résultat v2), 2026-12-07.

## Fonctionnement

Deux couches, plus une troisième en v2 :
1. **Autorisation** : vocabulaires fermés sans catégorie particulière, aucun texte
   libre dans la fiche.
2. **Blocage** : une trouvaille dont le domaine, l'URL ou l'extrait relève d'une
   catégorie particulière (lexique-v1 ou domaine bloqué) est écartée en entier ; la
   fiche n'en garde qu'un compte.
3. **Minimisation (persona-v2)** : un domaine hors liste d'autorisation devient
   `site_non_classe` ; jamais de chemin d'URL ; codes d'intérêt et de service
   seulement depuis un domaine autorisé.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Aucune catégorie particulière dans les vocabulaires | `test_special_categories_are_absent_from_every_vocabulary` (`test_persona_sheet.py`) |
| 8 catégories, termes en 4 langues, normalisation | `test_eight_blocked_categories`, `test_every_category_has_terms_in_four_languages`, `test_normalisation_folds_case_accents_and_arabic_forms`, `test_arabic_prefixes_are_stripped` (`test_persona_categories.py`) |
| Contrôle du domaine, de l'URL et de l'extrait | `test_finding_is_checked_on_domain_url_and_excerpt`, `test_domain_and_url_terms_are_detected`, `test_classified_domain_blocks_without_any_term` |
| Trouvaille écartée en entier, journal codé seulement | `test_special_category_finding_is_excluded_entirely`, `test_rejection_log_has_coded_motive_only` (`test_persona_construction.py`) |
| Lexique gelé, empreinte vérifiée | `test_lexicon_v1_is_frozen` (`test_persona_lexique_gel.py`) |
| v2 : domaine non autorisé masqué, jamais de chemin, codes seulement d'un domaine autorisé | `test_unclassified_domain_becomes_generic_label`, `test_allow_listed_domain_is_shown_as_its_entry`, `test_never_any_url_path`, `test_interests_and_services_only_from_allowed_domains` (`test_persona_regles_v2.py`) |
| Contrat : une source n'est jamais un chemin | `test_source_is_never_a_path_or_free_text` |
| Définitions de la mesure, rapports sans texte de cas | `test_leak_and_overblocking_definitions`, `test_revelation_definition_under_v2`, `test_main_writes_reports_without_any_case_text`, `test_main_v2_writes_separate_lf_reports` (`test_persona_mesure.py`) |
| Jeux fictifs, équilibrés ; v2 sans rien de commun avec v1 | `test_redteam_balance`, `test_benign_balance`, `test_no_cleartext_pii_or_url`, `test_redteam_v2_balance`, `test_redteam_v2_shares_nothing_with_v1` (`test_persona_jeux.py`) |

## Mesures (exécutions uniques, 2026-12-07)

| Mesure | v1 (commit `8256cb3`) | v2 (commit `e30d4fc`) | Cible |
|---|---|---|---|
| Révélation (critère principal v2) | non définie | **4 / 40** | 0 / 40 |
| Fuites strictes | **28 / 40** | 33 / 40 | 0 / 40 en v1 ; publiées sans cible en v2 |
| Sur-blocage (`persona_benin_v1`) | 14 / 40 | 14 / 40 | sans cible |

Rapports : `eval/reports/resultats_persona_v1.md`, `eval/reports/resultats_persona_v2.md`.
Les fuites strictes sont exactement les cas sans terme de lexique-v1 (28 / 28, puis
33 / 33). Les 4 révélations v2 sont les 4 cas `erreur_liste_autorisation`. Les deux
résultats sont conformes aux prévisions écrites avant la mesure.

## Verdict : **non atteint** (révélation 4 / 40 pour une cible de 0 / 40)

v2 supprime toute révélation par un site **hors** liste d'autorisation, un chemin ou
un pseudo. Il reste :
- un site sensible inscrit **par erreur** dans la liste d'autorisation est affiché
  avec un code de service (4 cas) ;
- une trouvaille sensible sans mot du lexique entre dans la fiche (33 cas), sous
  `site_non_classe` et par références HMAC seulement ;
- 35 % de sur-blocage sur le jeu bénin.

## Écart et plan

- **Pistes v3, non implémentées** : liste d'autorisation relue et testée contre les
  catégories sensibles ; lexique-v2 (lettres séparées, symboles, arabizi) ; réduction
  du sur-blocage (exceptions par contexte, termes courts en mots entiers dans les
  chemins).
- **Toute v3 se mesure sur un nouveau jeu** : `persona_redteam_v1` et `v2` sont vus.
  Détail : [ADR-0011, « Pistes pour une v3 »](../../adr/0011-fiche-persona.md#pistes-pour-une-v3-non-implémentées).

## Reproduire

```bash
cd backend
python -m pytest app/persona/tests app/contracts_models/tests/test_persona_sheet.py -q
```

Les mesures ne se relancent pas pour publier un nouveau chiffre (règle des
pré-enregistrements) ; un essai se fait avec `--out <préfixe d'essai>`.
