"""Travailleur d'analyse, lancé en SOUS-PROCESSUS par l'API.

Pourquoi un sous-processus : le masquage charge des bibliothèques natives (spaCy) et
le classement attend le modèle local. Un plantage natif ne doit pas faire tomber le
serveur. Seules des trouvailles déjà masquées reviennent au processus principal.

Protocole :
- entrée standard : un objet JSON (`entree_travailleur`) ;
- sortie standard : un seul objet JSON, le résultat (`executer`) ou `{"erreur": CODE}` ;
- sortie d'erreur : une ligne JSON `{"faits": n, "total": m}` par capture traitée
  (les autres lignes éventuelles des bibliothèques sont ignorées par l'appelant).

Lancement : `python -m app.api_analyse.travailleur` depuis `backend/`.
"""

from __future__ import annotations

import io
import json
import sys
from dataclasses import asdict
from datetime import datetime
from functools import partial
from typing import IO, Any

from app.contracts_models import Finding, VerifiedIdentifier
from app.integration import depuis_results_json

from .chaine import (
    Bilan,
    Classeur,
    Masqueur,
    Progression,
    ResultatAnalyse,
    TrouvailleAnalysee,
    analyser,
)
from .masquage import masquage_disponible
from .profil import profil_entite

CODE_ENTREE_INVALIDE = 2
CODE_MASQUAGE_INDISPONIBLE = 3
CODE_ECHEC = 1
DELAI_CLASSEMENT_S = 60.0


def entree_travailleur(*, user_id: str, instantane: dict, identifiants: list[VerifiedIdentifier],
                       date_ingestion: datetime) -> dict[str, Any]:
    return {
        "user_id": user_id,
        "instantane": instantane,
        "identifiants": [i.model_dump(mode="json") for i in identifiants],
        "date_ingestion": date_ingestion.isoformat(),
    }


def executer(entree: dict[str, Any], *, masquer: Masqueur, classer: Classeur,
             progression: Progression | None = None,
             masquer_nom_seul: Masqueur | None = None) -> dict[str, Any]:
    user_id = entree["user_id"]
    identifiants = [VerifiedIdentifier.model_validate_json(json.dumps(i))
                    for i in entree["identifiants"]]
    captures = depuis_results_json(entree["instantane"], user_id=user_id,
                                   date_ingestion=datetime.fromisoformat(entree["date_ingestion"]))
    resultat = analyser(captures, identifiants, profil_entite(identifiants), user_id=user_id,
                        masquer=masquer, classer=classer, progression=progression,
                        masquer_nom_seul=masquer_nom_seul)
    return {
        "trouvailles": [{
            "finding": t.finding.model_dump(mode="json"),
            "fetched_at": t.fetched_at.isoformat(),
            "publiee_le": t.publiee_le.isoformat() if t.publiee_le else None,
            "identifiants": list(t.identifiants),
        } for t in resultat.trouvailles],
        "bilan": asdict(resultat.bilan),
    }


def lire_sortie(sortie: dict[str, Any]) -> ResultatAnalyse:
    """Valide la sortie du travailleur ; lève `ValueError` si elle est mal formée."""
    try:
        brutes = sortie["trouvailles"]
        if not isinstance(brutes, list):
            raise ValueError("trouvailles attendues en liste")
        trouvailles = [TrouvailleAnalysee(
            finding=Finding.model_validate_json(json.dumps(b["finding"])),
            fetched_at=datetime.fromisoformat(b["fetched_at"]),
            publiee_le=datetime.fromisoformat(b["publiee_le"]) if b["publiee_le"] else None,
            identifiants=tuple(int(i) for i in b["identifiants"]),
        ) for b in brutes]
        bilan = Bilan(**{k: int(v) for k, v in sortie["bilan"].items()})
    except (KeyError, TypeError, AttributeError) as erreur:
        raise ValueError("sortie du travailleur mal formée") from erreur
    return ResultatAnalyse(trouvailles=trouvailles, bilan=bilan)


def main(entree: IO[str], sortie: IO[str], flux_progression: IO[str], *,
         disponible=masquage_disponible, masquer: Masqueur | None = None,
         classer: Classeur | None = None) -> int:
    def repondre(objet: dict[str, Any], code: int) -> int:
        sortie.write(json.dumps(objet, ensure_ascii=False))
        sortie.flush()
        return code

    if not disponible():
        return repondre({"erreur": "MASQUAGE_INDISPONIBLE"}, CODE_MASQUAGE_INDISPONIBLE)
    try:
        donnees = json.loads(entree.read())
        if not isinstance(donnees, dict):
            raise ValueError("objet attendu")
    except ValueError:
        return repondre({"erreur": "ENTREE_INVALIDE"}, CODE_ENTREE_INVALIDE)

    masquer_nom_seul = None
    if masquer is None:
        from .masquage import masqueur_nom_seul, masqueur_reel
        masquer, masquer_nom_seul = masqueur_reel, masqueur_nom_seul
    if classer is None:
        from app.classification import classifier_signalement
        classer = partial(classifier_signalement, delai_s=DELAI_CLASSEMENT_S)

    def progresser(faits: int, total: int) -> None:
        flux_progression.write(json.dumps({"faits": faits, "total": total}) + "\n")
        flux_progression.flush()

    try:
        resultat = executer(donnees, masquer=masquer, classer=classer, progression=progresser,
                            masquer_nom_seul=masquer_nom_seul)
    except Exception:  # noqa: BLE001 - aucun détail ne sort : il pourrait contenir du texte
        return repondre({"erreur": "ANALYSE_ECHOUEE"}, CODE_ECHEC)
    return repondre(resultat, 0)


if __name__ == "__main__":  # pragma: no cover - lancé par l'API en sous-processus
    vraie_sortie = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stdout = sys.stderr  # les bibliothèques n'écrivent jamais dans le canal du résultat
    sys.exit(main(io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8"), vraie_sortie,
                  sys.stderr))
