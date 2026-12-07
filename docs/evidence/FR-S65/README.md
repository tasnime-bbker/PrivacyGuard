# Preuves — FR-S65 : données du graphe d'exposition

- **Exigence :** représenter l'exposition de l'utilisateur sous forme de graphe
  (utilisateur, attributs, sources, relations).
- **Porteur :** B (données) ; C (rendu). **Décision :**
  [ADR-0011](../../adr/0011-fiche-persona.md).
- **Code :** `backend/app/persona/graphe.py` (`construire_graphe`,
  `libelle_attribut`) ; champ `graph` du contrat I-11 (`GraphNodeKind` :
  `utilisateur`, `attribut`, `source`, `relation` ; `GraphEdgeKind` : `expose`,
  `trouve_sur`, `relation`).
- **Commits :** `3b87ea4`, `b2a8f56`, `7d6b379` (sources minimisées en v2),
  2026-12-07.

## Fonctionnement

Le graphe relie l'utilisateur à ses attributs (`expose`), chaque attribut à ses
sources (`trouve_sur`) et l'utilisateur aux types de relations visibles
(`relation`). Les libellés sont des codes ou des domaines, jamais des valeurs. Sous
persona-v2, un nœud `source` est une entrée de la liste d'autorisation ou
`site_non_classe` ; plusieurs attributs peuvent pointer vers ce nœud générique sans
venir du même site.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Nœuds et arêtes attendus | `test_graph_links_user_attributes_sources_and_relations` (`test_persona_vues.py`) |
| Libellés : codes, jamais des valeurs | `test_graph_labels_are_codes_never_values` |
| Arêtes vers des nœuds connus ; pas de PII dans un libellé | `test_graph_edges_must_reference_known_nodes`, `test_cleartext_pii_in_graph_label_is_refused` (`test_persona_sheet.py`) |
| v2 : nœuds source minimisés, jamais de chemin | `test_unclassified_domain_becomes_generic_label`, `test_mixed_sources_keep_allowed_and_generic`, `test_never_any_url_path` (`test_persona_regles_v2.py`) |

## Mesure

Indirecte : la définition « révélation » de la mesure FR-S61 v2 contrôle les
libellés du graphe. Motif `libelle_graphe` relevé dans 4 cas sur 40, les 4 erreurs de
la liste d'autorisation (`eval/reports/resultats_persona_v2.md`).

## Verdict : **partiel**

Atteint pour la part de B (données du graphe). Le rendu relève de C. Les 4 libellés
révélateurs viennent de la limite FR-S61 (liste d'autorisation), pas du graphe.

## Reproduire

```bash
cd backend
python -m pytest app/persona/tests/test_persona_vues.py -q -k graph
```
