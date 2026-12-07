# Preuves — FR-D07 : corrélation avec l'exposition de l'utilisateur et source probable

- **Exigence :** relier un message suspect aux données exposées de l'utilisateur et
  indiquer la source probable de la donnée utilisée par l'expéditeur.
- **Porteur :** B. **Décision :** [ADR-0010](../../adr/0010-analyse-de-fraude.md).
- **Code :** `backend/app/fraud/exposition.py` (`correler`, `SourceExposition`,
  `ExpositionFixe`) ; champ `exposure` du contrat I-14 (`ExposureMatch` :
  `finding_id`, `category`, `identifier_type`).
- **Commits :** `864b3c7` (contrat I-14), `ff3fa0d` (moteur), 2026-12-07.

## Fonctionnement

Le masquage remplace les identifiants de l'utilisateur par des jetons `<USER_T>`. Les
types cités par le message sont croisés avec ceux des trouvailles **confirmées**. Les
correspondances sont triées par vraisemblance : fuite de données d'abord, puis
catégorie, puis identifiant. La première est la source la plus probable. Aucune valeur
ne sort : seulement l'identifiant de la trouvaille, sa catégorie et le type de donnée.

**0 point de score** (décision de la Phase 0) : un message légitime cite aussi les
données de l'utilisateur.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Seuls les jetons de l'utilisateur comptent | `test_types_cited_only_user_tokens`, `test_no_user_token_no_exposure` (`test_fraude_exposition.py`) |
| Correspondance par type, trouvailles confirmées seulement | `test_match_on_common_identifier_type`, `test_only_confirmed_findings` |
| Source la plus probable en premier, ordre déterministe | `test_breach_is_most_probable_source`, `test_order_is_deterministic` |
| De bout en bout : identifiant masqué, corrélé, sans point | `test_user_identifiers_are_masked_and_correlated` (`test_fraude_moteur.py`) ; masquage réel : `test_user_identifier_becomes_user_token` |

## Mesure

Aucune. Le jeu `fraude_v1` ne porte aucun identifiant d'utilisateur (voir sa
datasheet) : la corrélation n'y est pas exercée.

## Verdict : **partiel**

La corrélation est implémentée et testée avec des trouvailles fictives. Elle n'est pas
branchée sur une vraie source : la source par défaut (`AUCUNE_EXPOSITION`) est vide.
La fiche persona fournit `SourceExpositionPersona` (B4,
[ADR-0011](../../adr/0011-fiche-persona.md)), testée dans
`backend/app/persona/tests/test_persona_stockage.py`
(`test_persona_source_feeds_fraud_correlation`,
`test_persona_source_ignores_other_users_and_unconfirmed`,
`test_persona_source_after_deletion_is_empty`, `test_persona_source_from_store`,
`test_unused_kind_is_irrelevant`). Le branchement réel relève de A ou C.

## Reproduire

```bash
cd backend
python -m pytest app/fraud/tests/test_fraude_exposition.py -q
python -m pytest app/fraud/tests/test_fraude_moteur.py -q -k correlated
```
