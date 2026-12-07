# Preuves — FR-S64 : fiche réservée au propriétaire vérifié, exportable

- **Exigence :** seule la personne concernée, vérifiée, peut faire construire, lire et
  exporter sa fiche ; personne d'autre.
- **Porteur :** B (contrôles et dépôt) ; A ou C (routes, authentification).
  **Décision :** [ADR-0011](../../adr/0011-fiche-persona.md).
- **Code :** `backend/app/persona/construction.py` (refus de construction,
  `PersonaRefusee`, `MotifRefus`), `stockage.py` (`DepotPersona.lire`, `exporter`,
  `enregistrer`, `AccesRefuse`).
- **Commits :** `b2a8f56`, 2026-12-07.

## Fonctionnement

- **Construction refusée** sans identifiant vérifié, avec un identifiant ou une
  trouvaille d'un autre utilisateur, une trouvaille non confirmée ou un identifiant
  retrouvé non vérifié. Le message de refus ne contient aucune valeur.
- **Dépôt** : lire, exporter (JSON I-11), enregistrer et effacer exigent que le
  demandeur soit le propriétaire ; sinon `AccesRefuse`, journalisé par un motif codé.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Refus de construction (5 motifs), message sans valeur | `test_refused_without_verified_identifier`, `test_refused_when_an_identifier_belongs_to_another_user`, `test_refused_when_a_finding_belongs_to_another_user`, `test_refused_for_a_finding_that_is_not_confirmed`, `test_refused_when_a_matched_identifier_is_not_verified`, `test_refusal_message_holds_no_value` (`test_persona_construction.py`) |
| Le propriétaire lit et exporte | `test_owner_reads_and_exports` (`test_persona_stockage.py`) |
| Tout autre utilisateur est refusé ; écrire la fiche d'un autre est refusé | `test_any_other_user_is_refused`, `test_saving_someone_else_sheet_is_refused` |
| La source d'exposition ignore les autres utilisateurs | `test_persona_source_ignores_other_users_and_unconfirmed` |

## Mesure

Test d'autorisation pré-enregistré, exécuté dans les deux mesures FR-S61 (v1 et v2) :
un autre utilisateur est refusé pour lire, exporter, effacer et enregistrer ; le
propriétaire lit encore après ces refus. Résultat : **ok** les deux fois
(`eval/reports/resultats_persona_v1.md`, `resultats_persona_v2.md`).

## Verdict : **partiel**

Atteint pour la part de B : contrôles implémentés, testés et mesurés. Les routes
`GET /persona` et `GET /persona/export`, l'authentification du demandeur et le
passage par Guardian relèvent de A ou C
([note I-11](../../contrats/notes-changement-I-11.md)).

## Reproduire

```bash
cd backend
python -m pytest app/persona/tests/test_persona_construction.py app/persona/tests/test_persona_stockage.py -q
```
