"""Vues JSON de l'espace d'analyse : seulement des jetons, des codes et des comptes.

Aucune valeur en clair, aucune URL, aucune référence HMAC (`identifier_ref`) ne sort.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from app.contracts_models import PersonaSheet, RiskAssessment
from app.contracts_models.pii import contains_cleartext_pii
from app.llm_gateway import fournisseur_externe_actif
from app.persona import vue_masquee

from .chaine import TrouvailleAnalysee, est_nom_seul
from .etat import Analyse
from .regles import agent_de_capture

SITE_NON_CLASSE = "site_non_classe"


def _domaine(domaine: str) -> str:
    """Un domaine qui ressemble à une donnée personnelle n'est pas montré."""
    return SITE_NON_CLASSE if contains_cleartext_pii(domaine) else domaine


def vue_trouvaille(t: TrouvailleAnalysee) -> dict[str, Any]:
    """`nom_seul: true` n'apparaît que sur les trouvailles qui ne portent que le nom.

    `agent` dit quel agent a trouvé la capture (utile quand le domaine est inconnu) ;
    `rubrique` range la trouvaille dans l'espace ; `regle` vaut le code de la règle
    déterministe qui l'a classée, None si c'est le modèle.
    """
    f = t.finding
    vue = {
        "id": f.id,
        "domaine": _domaine(f.source.domain),
        "mode": f.source.mode.value,
        "categorie": f.category.value,
        "gravite": f.severity.value,
        "probabilite": f.er.probability,
        "statut": f.status.value,
        "extrait": f.masked_excerpt,
        "observee_le": t.fetched_at.isoformat(),
        "publiee_le": t.publiee_le.isoformat() if t.publiee_le else None,
        "agent": agent_de_capture(f.capture_id),
        "rubrique": t.rubrique,
        "regle": t.regle,
        "homonyme_probable": t.homonyme_probable,
    }
    if est_nom_seul(f):
        vue["nom_seul"] = True
    return vue


def classement(analyse: Analyse) -> str | None:
    """`ok` : pas de repli ; `degrade` : repli pour tout ce qui devait aller au modèle ;
    `partiel` sinon. Les trouvailles classées par une règle ne comptent pas."""
    bilan = analyse.bilan
    if bilan is None:
        return None
    if bilan.replis == 0:
        return "ok"
    return "degrade" if bilan.replis == bilan.classees - bilan.regles else "partiel"


def vue_etat(analyse: Analyse | None) -> dict[str, Any]:
    if analyse is None:
        return {"etat": "non_lancee", "erreur": None, "classement": None, "trouvailles": 0,
                "faits": 0, "total": 0, "bilan": None,
                "fournisseur_externe": fournisseur_externe_actif()}
    with analyse.verrou:
        bilan = asdict(analyse.bilan) if analyse.bilan is not None else None  # comptes seuls
        return {"etat": analyse.etat.value, "erreur": analyse.erreur,
                "classement": classement(analyse), "trouvailles": len(analyse.trouvailles),
                "faits": analyse.faits, "total": analyse.total, "bilan": bilan,
                # Un booléen seulement (ADR-0014) : jamais l'URL, le modèle ni la clé.
                "fournisseur_externe": fournisseur_externe_actif()}


def vue_fiche(fiche: PersonaSheet) -> dict[str, Any]:
    masquee = vue_masquee(fiche).en_dict()
    attributs = [{
        "type": a.kind.value,
        "centre_interet": a.interest.value if a.interest else None,
        "service": a.service.value if a.service else None,
        "trouvailles": list(a.finding_ids),
        "domaines": [_domaine(d) for d in a.source_domains],
        "modes": [m.value for m in a.source_modes],
        "observe_le": a.observed_at.isoformat(),
        "confiance": a.confidence,
    } for a in fiche.attributes]
    graphe = {
        "noeuds": [{"id": n.id, "type": n.kind.value, "libelle": _domaine(n.label)}
                   for n in fiche.graph.nodes],
        "aretes": [{"source": e.source, "cible": e.target, "type": e.kind.value}
                   for e in fiche.graph.edges],
    }
    return {
        **masquee,
        "relations": [{"type": r.relation_type.value, "mentions": r.mentions,
                       "trouvailles": r.findings} for r in fiche.relations],
        "scenarios": [{"code": s.code.value, "types": [k.value for k in s.attribute_kinds],
                       "explication": s.explanation} for s in fiche.scenarios],
        "attributs": attributs,
        "graphe": graphe,
        "trouvailles_ecartees": fiche.excluded_findings,
        "construite_le": fiche.built_at.isoformat(),
    }


def point_historique(evaluation: RiskAssessment) -> dict[str, Any]:
    return {"date": evaluation.assessed_at.isoformat(), "score": evaluation.global_score,
            "niveau": evaluation.level.value}


def vue_risque(evaluation: RiskAssessment, historique: list[RiskAssessment],
               actions_faites: list[Any]) -> dict[str, Any]:
    return {
        "evaluation": evaluation.model_dump(mode="json"),
        "historique": [point_historique(e) for e in historique],
        "actions_faites": [a.model_dump(mode="json") for a in actions_faites],
    }
