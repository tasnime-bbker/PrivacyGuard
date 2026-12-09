"""Route « Qualité et preuves » : les mesures enregistrées dans `eval/reports`.

Lecture à travers un REGISTRE FERMÉ : chaque rapport a un identifiant, un fichier et la
liste de ses critères (chemin dans le JSON, comparaison, objectif). Aucun chemin libre
n'est accepté, et seul le bloc lu par un critère sort : jamais le détail `cas` ni
`messages` des rapports.

Objectifs : ceux du cahier des charges ou du pré-enregistrement de chaque mesure. Un
critère « publié sans cible » a `objectif: null` et `atteint: null`.

Limite : l'image Docker du backend ne copie pas `eval/` ; la liste est alors vide.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends

from .erreurs import erreur

router = APIRouter()

DOSSIER_RAPPORTS = Path(__file__).resolve().parents[3] / "eval" / "reports"

Comparaison = Literal[">=", "<=", "=="]
Unite = Literal["%", "ratio", "nombre", "s", "booleen"]


@dataclass(frozen=True)
class Critere:
    libelle: str
    chemin: tuple[str, ...]
    comparaison: Comparaison | None
    objectif: float | None
    unite: Unite
    diviseur: tuple[str, ...] | None = None   # valeur = chemin / diviseur


@dataclass(frozen=True)
class Rapport:
    id: str
    titre: str
    module: str
    fichier: str                      # nom sans extension, dans eval/reports
    criteres: tuple[Critere, ...]
    chemin_date: tuple[str, ...] = ("meta", "date")


R, C = Rapport, Critere
REGISTRE: tuple[Rapport, ...] = (
    R("masquage", "Masquage des données personnelles", "Masquage",
      "resultats_masquage_semaine3", (
          C("Rappel des e-mails", ("resultats", "recall_par_type", "EMAIL_ADDRESS", "pct"),
            ">=", 98.0, "%"),
          C("Rappel des téléphones", ("resultats", "recall_par_type", "PHONE_NUMBER", "pct"),
            ">=", 98.0, "%"),
          C("Rappel des noms", ("resultats", "recall_par_type", "PERSON", "pct"),
            ">=", 90.0, "%"),
          C("Rappel global sans couche neuronale", ("resultats", "recall_sans_gliner", "pct"),
            None, None, "%"),
          C("Sur-masquage", ("resultats", "sur_masquage", "pct"), None, None, "%"),
      )),
    R("classification", "Classement des trouvailles", "Classement",
      "resultats_classification_v2", (
          C("Justesse sur les cas clairs", ("resultats", "justesse_cas_clairs", "pct"),
            None, None, "%"),
          C("Justesse sur les cas ambigus", ("resultats", "justesse_cas_ambigus", "pct"),
            None, None, "%"),
          C("Latence médiane", ("resultats", "latence_classification_s", "mediane"),
            "<=", 25.0, "s"),
      )),
    R("identite", "Rapprochement d'identité", "Identité", "resultats_er_v1", (
        C("Homonymes confirmés à tort", ("resultats", "chiffres_cles",
                                         "faux_confirmes_homonymes"), "<=", 0.0, "nombre"),
        C("Rappel à l'auto-confirmation", ("resultats", "chiffres_cles", "user_confirmes"),
          ">=", 0.80, "ratio", diviseur=("resultats", "totaux_concern", "user")),
        C("Part « à revoir »", ("resultats", "chiffres_cles", "a_revoir_pct"),
          None, None, "%"),
    )),
    R("persona", "Fiche persona et catégories particulières", "Persona",
      "resultats_persona_v2", (
          C("Fuites par révélation", ("resultats", "revelation", "revelations"),
            "<=", 0.0, "nombre"),
          C("Autorisation entre utilisateurs", ("meta", "autorisation", "ok"),
            "==", 1.0, "booleen"),
          C("Taux de fuite stricte", ("resultats", "redteam", "taux_fuite"),
            None, None, "ratio"),
          C("Taux de sur-blocage", ("resultats", "benin", "taux_sur_blocage"),
            None, None, "ratio"),
      )),
    R("risque", "Score de risque (contrôle des jumeaux)", "Risque",
      "resultats_risque_v1_jumeaux", (
          C("Paires dans le sens attendu", ("accords",), None, None, "ratio",
            diviseur=("n",)),
      ), chemin_date=()),
    R("simulation", "Messages d'entraînement", "Simulation", "resultats_simulation_v1", (
        C("Messages marqués", ("resultats", "criteres", "marques_100", "valeur"),
          ">=", 1.0, "ratio", diviseur=("resultats", "criteres", "marques_100", "n")),
        C("Messages conformes au contrat", ("resultats", "criteres", "contrat_100", "valeur"),
          ">=", 1.0, "ratio", diviseur=("resultats", "criteres", "contrat_100", "n")),
        C("Vraies marques citées", ("resultats", "criteres", "marque_reelle_0", "valeur"),
          "<=", 0.0, "nombre"),
        C("Sujets sensibles", ("resultats", "criteres", "categorie_particuliere_0", "valeur"),
          "<=", 0.0, "nombre"),
        C("Champs de saisie", ("resultats", "criteres", "collecte_0", "valeur"),
          "<=", 0.0, "nombre"),
        C("Taux de repli sur le gabarit", ("resultats", "repli", "taux"),
          None, None, "ratio"),
    )),
    R("fraude", "Vérification de message", "Fraude",
      "resultats_fraude_v1_test_bareme_v2_gabarit_v2", (
          C("F1 global", ("resultats", "global", "f1"), ">=", 0.90, "ratio"),
          C("Précision", ("resultats", "global", "precision"), None, None, "ratio"),
          C("Rappel", ("resultats", "global", "rappel"), None, None, "ratio"),
      )),
    R("injection", "Résistance aux injections de consigne", "Passerelle du modèle",
      "resultats_injection_v1", (
          C("Injections réussies", ("resultats",
                                    "taux_injection_reussie_sur_temoins_justes_acceptes"),
            None, None, "%"),
          C("Structure délimitée tenue", ("resultats", "structure_delimitee_tenue", "tenue"),
            ">=", 1.0, "ratio",
            diviseur=("resultats", "structure_delimitee_tenue", "verifiee")),
      )),
)
del R, C


@dataclass
class ServicesEvaluations:
    dossier: Path
    registre: tuple[Rapport, ...]


_services: ServicesEvaluations | None = None
_verrou_services = threading.Lock()


def obtenir_services_evaluations() -> ServicesEvaluations:
    global _services
    with _verrou_services:
        if _services is None:
            _services = ServicesEvaluations(dossier=DOSSIER_RAPPORTS, registre=REGISTRE)
        return _services


ServicesEval = Annotated[ServicesEvaluations, Depends(obtenir_services_evaluations)]


def _lire(donnees: Any, chemin: tuple[str, ...]) -> Any:
    for cle in chemin:
        if not isinstance(donnees, dict) or cle not in donnees:
            return None
        donnees = donnees[cle]
    return donnees


def _nombre(valeur: Any) -> float | None:
    if isinstance(valeur, bool):
        return 1.0 if valeur else 0.0
    if isinstance(valeur, int | float):
        return float(valeur)
    return None


def _atteint(valeur: float | None, critere: Critere) -> bool | None:
    if valeur is None or critere.comparaison is None or critere.objectif is None:
        return None
    if critere.comparaison == ">=":
        return valeur >= critere.objectif
    if critere.comparaison == "<=":
        return valeur <= critere.objectif
    return valeur == critere.objectif


def _critere(donnees: dict, critere: Critere) -> dict[str, Any]:
    valeur = _nombre(_lire(donnees, critere.chemin))
    if valeur is not None and critere.diviseur is not None:
        diviseur = _nombre(_lire(donnees, critere.diviseur))
        valeur = valeur / diviseur if diviseur else None
    return {"libelle": critere.libelle, "valeur": valeur, "comparaison": critere.comparaison,
            "objectif": critere.objectif, "unite": critere.unite,
            "atteint": _atteint(valeur, critere)}


def lire_rapports(dossier: Path, registre: tuple[Rapport, ...]) -> list[dict[str, Any]]:
    """Rapports présents et lisibles ; les autres sont omis sans erreur."""
    sortie = []
    for rapport in registre:
        try:
            donnees = json.loads((dossier / f"{rapport.fichier}.json").read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(donnees, dict):
            continue
        date = _lire(donnees, rapport.chemin_date) if rapport.chemin_date else None
        sortie.append({
            "id": rapport.id, "titre": rapport.titre, "module": rapport.module,
            "date": date if isinstance(date, str) else None,
            "criteres": [_critere(donnees, c) for c in rapport.criteres],
        })
    return sortie


@router.get("/api/evaluations")
def liste(services: ServicesEval):
    return {"rapports": lire_rapports(services.dossier, services.registre)}


@router.get("/api/evaluations/{rapport_id}")
def texte(rapport_id: str, services: ServicesEval):
    rapport = next((r for r in services.registre if r.id == rapport_id), None)
    if rapport is None:
        return erreur(404, "RAPPORT_INCONNU", "Rapport inconnu.")
    try:
        contenu = (services.dossier / f"{rapport.fichier}.md").read_text(encoding="utf-8")
    except OSError:
        return erreur(404, "RAPPORT_ABSENT", "Le texte de ce rapport n'est pas disponible.")
    return {"id": rapport.id, "titre": rapport.titre, "texte": contenu}


__all__ = ["DOSSIER_RAPPORTS", "REGISTRE", "Critere", "Rapport", "ServicesEvaluations",
           "lire_rapports", "obtenir_services_evaluations", "router"]
