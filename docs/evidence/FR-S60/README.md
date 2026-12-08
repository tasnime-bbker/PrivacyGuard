# Preuves — FR-S60 : fiche persona, chaque attribut avec sa source, sa date et sa confiance

- **Exigence :** construire, à partir des trouvailles confirmées d'un utilisateur
  vérifié, ce qu'un attaquant pourrait déduire (identité, contacts, ville, travail,
  centres d'intérêt, services, relations), chaque attribut portant sa source, sa date
  et sa confiance.
- **Porteur :** B. **Décision :** [ADR-0011](../../adr/0011-fiche-persona.md).
- **Code :** `backend/app/persona/construction.py` (`construire_persona`,
  `TrouvailleDatee`), `references.py` (référence HMAC), `domaines.py` (table des
  domaines) ; contrat I-11 `backend/app/contracts_models/persona.py`
  (`PersonaSheet`, `PersonaAttribute`), schéma `contracts/jsonschema/persona.v1.json`.
- **Commits :** `3b87ea4` (contrat I-11), `b2a8f56` (module), `7d6b379` (règles
  persona-v2), 2026-12-07.

## Fonctionnement

Chaque attribut porte **une** valeur fermée (référence HMAC d'un identifiant, code
d'intérêt ou code de service) et ses preuves : `finding_ids`, `source_domains`,
`source_modes`, `observed_at` (capture la plus récente, UTC) et `confidence`
(meilleure probabilité de résolution d'entité). Sous persona-v2, la source est
l'entrée de la liste d'autorisation ou `site_non_classe` ; la preuve complète reste
par `finding_ids` (identifiants opaques). Aucun appel au modèle.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Jetons et identifiants retrouvés deviennent des attributs | `test_tokens_and_matched_identifiers_become_attributes` (`test_persona_construction.py`) |
| Chaque attribut a source, date et confiance | `test_each_attribute_has_source_date_and_confidence` |
| Références HMAC à clé, jamais un hachage simple ni une valeur | `test_references_are_keyed_hmac_not_plain_hashes`, `test_no_cleartext_value_or_key_in_the_sheet` |
| Construction déterministe | `test_build_is_deterministic` |
| Jeton ambigu ignoré ; relations en comptes seulement | `test_ambiguous_token_without_explicit_match_is_skipped`, `test_visible_relations_are_counts_and_types_only` |
| Preuves obligatoires, uniques ; dates UTC ; confiance bornée | `test_evidence_lists_are_required_and_unique`, `test_naive_or_non_utc_dates_are_refused`, `test_confidence_bounds` (`test_persona_sheet.py`) |
| Sous v2, la preuve reste (`finding_ids`) même quand la source est masquée | `test_unclassified_domain_becomes_generic_label`, `test_same_identifiers_under_both_rules` (`test_persona_regles_v2.py`) |

## Mesure

Aucune mesure de qualité des attributs : aucun jeu de référence d'attributs n'existe.

## Verdict : **partiel**

La construction est implémentée et testée sur données fictives. Elle n'est pas
branchée : aucune route ne la déclenche, et les dates de capture (`fetched_at`) et
les correspondances d'identifiants doivent être fournies par l'appelant
(`TrouvailleDatee`), le contrat `Finding` n'ayant pas de date. Le branchement relève
de A ou C ([note I-11](../../contrats/notes-changement-I-11.md)). La table des
domaines est courte (30 entrées) : peu de centres d'intérêt et de services sortent.

## Reproduire

```bash
cd backend
python -m pytest app/persona/tests/test_persona_construction.py app/contracts_models/tests/test_persona_sheet.py -q
```
