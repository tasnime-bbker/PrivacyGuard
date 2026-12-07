# Preuves — FR-S62 : fiche persona stockée chiffrée, effaçable en entier

- **Exigence :** la fiche persona est stockée chiffrée et l'utilisateur peut
  l'effacer en totalité.
- **Porteur :** B (dépôt et protocole) ; A (chiffreur réel, table, clé). **Décision :**
  [ADR-0011](../../adr/0011-fiche-persona.md).
- **Code :** `backend/app/persona/stockage.py` (`Chiffreur`, `DepotPersona`,
  `AccesRefuse`, `BUT_PERSONA = "persona-sheet-v1"`).
- **Commits :** `b2a8f56`, 2026-12-07.

## Fonctionnement

`DepotPersona` ne garde que le chiffré produit par un `Chiffreur`
(`encrypt` / `decrypt(owner, value, purpose)`, même signature que `ScanArchive` de
A), lié au propriétaire et à la finalité `persona-sheet-v1`. `effacer` supprime la
fiche en entier ; une source d'exposition construite ensuite est vide. Effacer la
clé HMAC de l'utilisateur (côté A) rend en plus ses références inutilisables.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Le dépôt ne garde que du chiffré lié au propriétaire | `test_stored_sheet_is_encrypted_for_its_owner` (`test_persona_stockage.py`) |
| Un lien de propriété altéré est refusé | `test_tampered_owner_binding_is_refused` |
| Effacement total, puis lecture vide | `test_total_deletion`, `test_missing_sheet_reads_none` |
| Après effacement, plus aucune exposition pour `app.fraud` | `test_persona_source_after_deletion_is_empty` |
| Le journal du dépôt ne porte aucun contenu | `test_store_logs_hold_no_content` |

## Mesure

Test d'autorisation des deux mesures FR-S61 : « propriétaire : effacement total »
= vrai (v1 et v2, `eval/reports/resultats_persona_v*.md`).

## Verdict : **partiel**

Atteint pour la part de B (dépôt, protocole, effacement), testé avec un chiffreur
**factice** en mémoire. Restent à A : le chiffreur AES-GCM réel branché derrière le
protocole, une table chiffrée (une ligne par utilisateur), la clé HMAC dérivée par
utilisateur et la route `DELETE /persona`
([note I-11](../../contrats/notes-changement-I-11.md)).

## Reproduire

```bash
cd backend
python -m pytest app/persona/tests/test_persona_stockage.py -q
```
