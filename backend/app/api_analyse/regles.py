"""Règles de classement déterministes, appliquées AVANT le modèle.

Une capture reconnue par une règle reçoit sa catégorie du contrat et sa rubrique sans
appel au modèle : réseau social → rubrique « comptes », annuaire et courtier →
coordonnées,
certificat → études et travail, événement → agenda. Les autres captures passent par le
modèle ; leur rubrique est alors déduite de la catégorie et de mots du texte masqué.

Les rubriques sont propres à l'espace d'analyse : elles complètent les six catégories
figées du contrat sans les changer. Un profil de réseau social est classé `identity` (il
publie nom, pseudo ou photo) avec la rubrique `comptes` : aucune règle ne décide
`old_account`, qui veut dire « ancien compte » et reste un jugement du modèle (rubrique
`ancien_compte`).

Règle homonyme : une trouvaille qui ne porte que le nom, venue d'un agrégateur
(annuaire, courtier, sections IDCrawl), est marquée « homonyme probable ». Jamais si
elle porte un autre identifiant vérifié (e-mail, téléphone, pseudo), ni si elle vient
d'un profil que l'utilisateur a choisi.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from urllib.parse import urlparse

from app.contracts_models import FindingCategory, IdentifierKind
from app.integration import CaptureAmont

RUBRIQUES = ("comptes", "ancien_compte", "coordonnees", "lieux", "etudes_travail", "agenda", "photos",
             "proches", "fuites", "identite", "autre")

_COURTIER = "people-search / data broker"
_RESEAUX = frozenset({"social network", "code / public repo"})
_PREFIXE = "amont-"
_PREFIXE_IDCRAWL = "amont-idcrawl-"


@dataclass(frozen=True)
class Regle:
    categorie: FindingCategory
    rubrique: str
    code: str


ClasseurParRegles = Callable[[CaptureAmont], Regle | None]

# Sections IDCrawl, telles que l'adaptateur les tronque (12 caractères).
_SECTIONS: dict[str, Regle] = {
    "Public Recor": Regle(FindingCategory.contact, "coordonnees", "annuaire"),
    "Background C": Regle(FindingCategory.contact, "coordonnees", "annuaire"),
    "Email Addres": Regle(FindingCategory.contact, "coordonnees", "annuaire"),
    "City & State": Regle(FindingCategory.contact, "lieux", "lieux"),
    "Relatives": Regle(FindingCategory.identity, "proches", "proches"),
    "Alumni": Regle(FindingCategory.identity, "etudes_travail", "anciens_eleves"),
    "Images": Regle(FindingCategory.photo, "photos", "images"),
    "Usernames": Regle(FindingCategory.identity, "comptes", "pseudos"),
}
_NOMS_SECTIONS = {"Public Recor": "Public Records", "Background C": "Background Check",
                  "Email Addres": "Email Addresses", "City & State": "City & State History"}
_SECTIONS_SOCIALES = frozenset({
    "Instagram", "Twitter", "X", "YouTube", "ResearchGate", "Facebook", "TikTok",
    "LinkedIn", "Pinterest", "Poshmark",
})

_COMPTE = Regle(FindingCategory.identity, "comptes", "reseau_social")
_COURTIER_REGLE = Regle(FindingCategory.contact, "coordonnees", "courtier")
_CERTIFICAT = Regle(FindingCategory.identity, "etudes_travail", "certificat")
_EVENEMENT = Regle(FindingCategory.other, "agenda", "evenement")
_FICHE_LINKEDIN = Regle(FindingCategory.identity, "etudes_travail", "fiche_linkedin")

_DOMAINES_CERTIFICAT = ("credly.com", "accredible.com", "coursera.org", "udemy.com",
                        "edx.org", "openclassrooms.com", "datacamp.com", "credential.net")
_CHEMINS_CERTIFICAT = ("/certificat", "/certificate", "/badges/", "/accomplishments/")
_DOMAINES_EVENEMENT = ("meetup.com", "eventbrite.", "lu.ma", "allevents.")
_CHEMINS_EVENEMENT = ("/events/", "/event/", "/evenement", "/événement")


def _corps_id(capture_id: str) -> str:
    """Identifiant sans préfixe ni numéro final : `Facebook-post`, `dork`, …"""
    if not capture_id.startswith(_PREFIXE):
        return ""
    reste = capture_id[len(_PREFIXE):]
    tete, _, numero = reste.rpartition("-")
    return tete if numero.isdigit() else reste


def section_idcrawl(capture_id: str) -> str | None:
    """`profil`, `lien` ou le nom de section tronqué ; None hors IDCrawl."""
    corps = _corps_id(capture_id)
    if not corps.startswith("idcrawl-"):
        return None
    return corps[len("idcrawl-"):]


def nature_de_capture(capture_id: str) -> str:
    """`dork`, `candidat`, `idcrawl`, ou la nature d'agent (`post`, `profil`, …)."""
    corps = _corps_id(capture_id)
    if corps in {"dork", "candidat"}:
        return corps
    if corps.startswith("idcrawl-"):
        return "idcrawl"
    return corps.partition("-")[2]


def agent_de_capture(capture_id: str) -> str:
    """Libellé lisible de l'agent qui a trouvé la capture."""
    corps = _corps_id(capture_id)
    if corps == "dork":
        return "Recherche web"
    if corps == "candidat":
        return "Profil sélectionné"
    section = section_idcrawl(capture_id)
    if section is not None:
        if section in {"profil", "lien"}:
            return "IDCrawl"
        return f"IDCrawl · {_NOMS_SECTIONS.get(section, section)}"
    plateforme = corps.partition("-")[0]
    if not corps or not plateforme or plateforme == "None" or "-" not in corps:
        return "Agent de collecte"
    return plateforme


def _contient(valeur: str, marques: Iterable[str]) -> bool:
    return any(m in valeur for m in marques)


def classer_par_regles(amont: CaptureAmont) -> Regle | None:
    """La règle qui s'applique à la capture, ou None (le modèle décidera)."""
    capture = amont.capture
    cid = capture.id
    section = section_idcrawl(cid)
    if section in _SECTIONS:
        return _SECTIONS[section]
    if section in _SECTIONS_SOCIALES:
        return _COMPTE
    url = urlparse(capture.source.url)
    domaine = capture.source.domain.lower()
    chemin = (url.path or "").lower()
    if _contient(domaine, _DOMAINES_CERTIFICAT) or _contient(chemin, _CHEMINS_CERTIFICAT):
        return _CERTIFICAT
    if _contient(domaine, _DOMAINES_EVENEMENT) or _contient(chemin, _CHEMINS_EVENEMENT):
        return _EVENEMENT
    if amont.domain_category == _COURTIER and section is None:
        return _COURTIER_REGLE
    nature = nature_de_capture(cid)
    if nature == "profil" and _corps_id(cid).startswith("LinkedIn-"):
        return _FICHE_LINKEDIN
    profil = nature in {"candidat", "profil"} or section in {"profil", "lien"}
    if profil and amont.domain_category in _RESEAUX:
        return _COMPTE
    return None


_MOTS_ETUDES = re.compile(
    r"certifica|dipl[oô]m|\bmaster|\blicence|\bstage|stagiaire|ing[ée]nieur|universit"
    r"|[ée]cole|[ée]tudiant|\bbac\b|alumni|degree|internship|employ|\bposte\b",
    re.IGNORECASE)
_MOTS_AGENDA = re.compile(
    r"[ée]v[ée]nement|\bevents?\b|conf[ée]rence|meetup|hackathon|webinai?re?|atelier"
    r"|salon\b|rendez-vous",
    re.IGNORECASE)
_MOTS_LIEUX = re.compile(r"\bhabite|\bville\b|domicile|\badresse|r[ée]side|lives in",
                         re.IGNORECASE)

_RUBRIQUE_CATEGORIE = {
    FindingCategory.contact: "coordonnees",
    FindingCategory.photo: "photos",
    FindingCategory.old_account: "ancien_compte",
    FindingCategory.leaked_password: "fuites",
}


def rubrique_par_defaut(categorie: FindingCategory, texte_masque: str) -> str:
    """Rubrique d'une trouvaille classée par le modèle (ou par repli)."""
    if categorie in _RUBRIQUE_CATEGORIE:
        return _RUBRIQUE_CATEGORIE[categorie]
    if _MOTS_ETUDES.search(texte_masque):
        return "etudes_travail"
    if _MOTS_AGENDA.search(texte_masque):
        return "agenda"
    if _MOTS_LIEUX.search(texte_masque):
        return "lieux"
    return "identite" if categorie is FindingCategory.identity else "autre"


def homonyme_probable(amont: CaptureAmont, *, nom_seul: bool,
                      types_retrouves: Iterable[IdentifierKind]) -> bool:
    """Vrai pour un nom seul venu d'un agrégateur, sans autre identifiant vérifié."""
    if not nom_seul or set(types_retrouves) - {IdentifierKind.name}:
        return False
    cid = amont.capture.id
    if nature_de_capture(cid) == "candidat" or amont.provenance_statut == "confirmed":
        return False
    return amont.domain_category == _COURTIER or cid.startswith(_PREFIXE_IDCRAWL)
