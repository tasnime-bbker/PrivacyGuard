"""FR-S65 — données du graphe d'exposition : nœuds et arêtes (le rendu appartient à C).

Utilisateur -> attributs exposés -> domaines où ils ont été trouvés ; utilisateur ->
types de relations visibles. Les libellés sont des codes de type ou des domaines,
jamais une valeur.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.contracts_models import (
    GraphEdge,
    GraphEdgeKind,
    GraphNode,
    GraphNodeKind,
    PersonaAttribute,
    PersonaGraph,
    RelationCount,
)

NOEUD_UTILISATEUR = "utilisateur"


def libelle_attribut(attribut: PersonaAttribute) -> str:
    if attribut.interest is not None:
        return f"{attribut.kind.value}:{attribut.interest.value}"
    if attribut.service is not None:
        return f"{attribut.kind.value}:{attribut.service.value}"
    return attribut.kind.value


def construire_graphe(attributs: Sequence[PersonaAttribute],
                      relations: Sequence[RelationCount]) -> PersonaGraph:
    noeuds = [GraphNode(id=NOEUD_UTILISATEUR, kind=GraphNodeKind.utilisateur,
                        label=NOEUD_UTILISATEUR)]
    aretes: list[GraphEdge] = []
    domaines = sorted({d for attribut in attributs for d in attribut.source_domains})
    id_source = {domaine: f"source-{i}" for i, domaine in enumerate(domaines, start=1)}
    noeuds += [GraphNode(id=id_source[d], kind=GraphNodeKind.source, label=d) for d in domaines]

    for i, attribut in enumerate(attributs, start=1):
        id_attribut = f"attribut-{i}"
        noeuds.append(GraphNode(id=id_attribut, kind=GraphNodeKind.attribut,
                                label=libelle_attribut(attribut)))
        aretes.append(GraphEdge(source=NOEUD_UTILISATEUR, target=id_attribut,
                                kind=GraphEdgeKind.expose))
        aretes += [GraphEdge(source=id_attribut, target=id_source[d],
                             kind=GraphEdgeKind.trouve_sur) for d in attribut.source_domains]

    for relation in relations:
        id_relation = f"relation-{relation.relation_type.value}"
        noeuds.append(GraphNode(id=id_relation, kind=GraphNodeKind.relation,
                                label=relation.relation_type.value))
        aretes.append(GraphEdge(source=NOEUD_UTILISATEUR, target=id_relation,
                                kind=GraphEdgeKind.relation))
    return PersonaGraph(nodes=noeuds, edges=aretes)
