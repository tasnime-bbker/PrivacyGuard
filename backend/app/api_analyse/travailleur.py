"""Travailleur d'analyse, lancé en SOUS-PROCESSUS par l'API.

Pourquoi un sous-processus : le masquage charge des bibliothèques natives (spaCy) et
le classement attend le modèle local. Un plantage natif ne doit pas faire tomber le
serveur. Seules des trouvailles déjà masquées reviennent au processus principal.

Protocole :
- entrée standard : un objet JSON (`entree_travailleur`) ;
- sortie standard : un seul objet JSON, le résultat (`executer`) ou `{"erreur": CODE}` ;
- sortie d'erreur : une ligne JSON `{"faits": n, "total": m}` par capture traitée, et
  une ligne `{"repli": "<NomErreur>"}` par capture classée en repli (nom de classe
  d'erreur seulement, jamais de texte) ; les autres lignes éventuelles des
  bibliothèques sont ignorées par l'appelant.

Coupe-circuit de débit : au premier `LimiteDebitAtteinte` d'une analyse, les captures
restantes passent directement en repli (même motif), sans nouvel appel au fournisseur.
Chaque analyse est un nouveau travailleur : la suivante repart normalement.

Lancement : `python -m app.api_analyse.travailleur` depuis `backend/`.
"""

from __future__ import annotations

import io
import json
import re
import sys
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from functools import partial
from typing import IO, Any

from app.contracts_models import Finding, FindingCategory, VerifiedIdentifier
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

# Motif d'un repli : le nom de la classe d'erreur de la passerelle, ou un code fixe.
_MOTIF_PASSERELLE = re.compile(r"passerelle : ([A-Z][A-Za-z]{1,63})(?: \(|$)")
_MOTIFS_FIXES = (("sortie de type inattendu", "SortieInattendue"),
                 ("catégorie inconnue", "CategorieInconnue"))


def motif_repli(raison: str | None) -> str:
    """Réduit la raison d'un repli de classement à un nom de classe, sans aucun texte."""
    raison = raison or ""
    trouve = _MOTIF_PASSERELLE.match(raison)
    if trouve:
        return trouve.group(1)
    for debut, motif in _MOTIFS_FIXES:
        if raison.startswith(debut):
            return motif
    return "Autre"


MOTIF_LIMITE_DEBIT = "LimiteDebitAtteinte"


def classeur_avec_coupe_circuit(classer: Classeur,
                                signaler: Callable[[str], None]) -> Classeur:
    """`classer`, qui signale le motif de chaque repli ; au premier repli
    `LimiteDebitAtteinte`, il ne l'appelle plus : chaque capture suivante est classée en
    repli avec ce motif. Les autres replis ne changent rien. Un coupe-circuit par analyse.
    """
    from app.classification import ResultatClassification

    coupe: dict[str, Any] = {}

    def classer_et_signaler(document):
        classement = coupe.get("repli") or classer(document)
        if classement.repli:
            motif = motif_repli(classement.raison)
            if motif == MOTIF_LIMITE_DEBIT and "repli" not in coupe:
                coupe["repli"] = ResultatClassification(
                    categorie=FindingCategory.other, confiance=0.0, repli=True,
                    raison=f"passerelle : {MOTIF_LIMITE_DEBIT}")
            signaler(motif)
        return classement

    return classer_et_signaler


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
            "rubrique": t.rubrique,
            "regle": t.regle,
            "homonyme_probable": t.homonyme_probable,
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
            rubrique=str(b.get("rubrique") or "autre"),
            regle=str(b["regle"]) if b.get("regle") else None,
            homonyme_probable=bool(b.get("homonyme_probable", False)),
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

    def signaler_repli(motif: str) -> None:
        flux_progression.write(json.dumps({"repli": motif}) + "\n")
        flux_progression.flush()

    try:
        resultat = executer(donnees, masquer=masquer,
                            classer=classeur_avec_coupe_circuit(classer, signaler_repli),
                            progression=progresser,
                            masquer_nom_seul=masquer_nom_seul)
    except Exception:  # noqa: BLE001 - aucun détail ne sort : il pourrait contenir du texte
        return repondre({"erreur": "ANALYSE_ECHOUEE"}, CODE_ECHEC)
    return repondre(resultat, 0)


if __name__ == "__main__":  # pragma: no cover - lancé par l'API en sous-processus
    vraie_sortie = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stdout = sys.stderr  # les bibliothèques n'écrivent jamais dans le canal du résultat
    sys.exit(main(io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8"), vraie_sortie,
                  sys.stderr))
