"""Barème `exposition-v1` du score d'exposition (B5, FR-S70 à FR-S74). CONSTANTES SEULES.

Ce fichier ne calcule rien : il fixe les valeurs que le moteur appliquera, chacune avec
sa justification (cahier des charges §4.8, décision Q1 à Q10 du membre B, ou raison
écrite). Le barème est **gelé par empreinte** (`test_bareme_exposition.py`), comme
lexique-v1 : toute modification crée `exposition-v2` (ou `v1.1`), annoncée et mesurée,
jamais une retouche silencieuse.

Formule (FR-S71), pour une trouvaille i retenue et un scénario s :

    r(i, s) = min(0,99, max_t [sensibilité(t) × exploitabilité(s, t)]
                        × visibilité(i) × fraîcheur(i) × confiance_ER(i))

où t parcourt les types de donnée de la trouvaille (celui de sa catégorie, plus ceux
que la fiche persona lui attribue). Sensibilité et exploitabilité viennent du **même**
type : un mot de passe et un e-mail dans la même trouvaille ne se cumulent pas.
Risque global de la trouvaille : r(i) = max_s r(i, s) (Q2).

Agrégation avec saturation :  S = 100 × (1 - Π_i (1 - r_i)^α).
Score entier = min(99, arrondi(S)). Parts : S × w_i / Σ w, avec w_i = -α ln(1 - r_i).

`scorer_risque` (gravité d'UNE trouvaille, `bareme.py`) n'est pas touché (Q7).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

from app.contracts_models import (
    LEVEL_THRESHOLDS,
    MAX_FINDING_RISK,
    AttackerScenarioCode,
    CaptureMode,
    FindingCategory,
    FindingStatus,
    PersonaAttributeKind,
    RiskActionCode,
    RiskDataType,
    RiskEffort,
    RiskScenario,
)

VERSION_EXPOSITION_V1 = "exposition-v1"

_T = RiskDataType
_S = RiskScenario

# --- Types de donnée ---------------------------------------------------------
# Catégorie de la trouvaille -> type. Une trouvaille a toujours exactement un type de
# catégorie ; la fiche persona peut en ajouter (Q6).
TYPE_PAR_CATEGORIE: Mapping[FindingCategory, RiskDataType] = MappingProxyType({
    FindingCategory.leaked_password: _T.mot_de_passe,
    FindingCategory.identity: _T.identite,
    FindingCategory.photo: _T.photo,
    FindingCategory.contact: _T.coordonnee,
    FindingCategory.old_account: _T.ancien_compte,
    FindingCategory.other: _T.autre,
})

# Attribut de la fiche persona -> type (même nom, liste fermée de FR-S60).
TYPE_PAR_ATTRIBUT: Mapping[PersonaAttributeKind, RiskDataType] = MappingProxyType({
    kind: RiskDataType(kind.value) for kind in PersonaAttributeKind
})

# --- Sensibilité (§4.8 : critique 1,0 ; élevée 0,7 ; moyenne 0,4 ; faible 0,2) -----
SENSIBILITE: Mapping[RiskDataType, float] = MappingProxyType({
    _T.mot_de_passe: 1.0,     # §4.8 « critique » : mot de passe
    _T.identite: 1.0,         # §4.8 « critique » : pièce d'identité ; Q6
    _T.telephone: 0.7,        # §4.8 « élevée » : téléphone personnel
    _T.photo: 0.4,            # §4.8 « moyenne » : photo
    _T.email: 0.4,            # §4.8 « moyenne » : email
    _T.employeur: 0.4,        # §4.8 « moyenne » : employeur
    _T.etablissement: 0.4,    # raison : même nature qu'employeur (lieu fréquenté, réseau)
    _T.coordonnee: 0.4,       # raison : contact de type inconnu (email, téléphone ou
                              # adresse) ; on prend la valeur moyenne, pas la pire ;
                              # la fiche persona précise le type quand elle le connaît
    _T.pseudo: 0.2,           # §4.8 « faible » : pseudo
    _T.ville: 0.2,            # §4.8 « faible » : ville
    _T.nom: 0.2,              # Q6 : le nom seul est public par nature
    _T.centre_interet: 0.2,   # Q6
    _T.service_utilise: 0.2,  # Q6
    _T.ancien_compte: 0.2,    # raison : un compte inactif expose un pseudo (faible) ;
                              # son danger propre est porté par l'exploitabilité
    _T.autre: 0.2,            # raison : valeur plancher, rien de plus n'est connu
})

# --- Visibilité (§4.8 : indexé 1,0 ; public non indexé 0,7 ; inscription 0,4 ;
# archive 0,3) -----------------------------------------------------------------
VISIBILITE_PAR_MODE: Mapping[CaptureMode, float] = MappingProxyType({
    CaptureMode.search_api: 1.0,     # §4.8 « indexé » : trouvé par un moteur de recherche
    CaptureMode.public_page: 0.7,    # §4.8 « public non indexé » (1,0 si l'appelant
                                     # sait que la page est indexée, VISIBILITE_INDEXEE)
    CaptureMode.export_import: 0.4,  # §4.8 « derrière inscription » : données de compte
    CaptureMode.oauth: 0.4,          # §4.8 « derrière inscription » : accès authentifié
    CaptureMode.breach_api: 0.7,     # Q5 : fuite consultable publiquement (base de
                                     # fuites) mais non indexée par les moteurs
})
VISIBILITE_INDEXEE = 1.0   # public_page dont l'indexation est connue (§4.8 « indexé »)
VISIBILITE_ARCHIVE = 0.3   # §4.8 « archive » : réservé, aucun mode de capture ne le
                           # produit encore (proposition à A, Q5, non bloquante)

# --- Fraîcheur (§4.8 : < 1 an 1,0 ; 1 à 3 ans 0,8 ; > 3 ans 0,6) -----------------
# Âge en jours = horloge - date de publication. Tranches : [0, 365) -> 1,0 ;
# [365, 1095) -> 0,8 ; au-delà -> 0,6. Un an = 365 jours (aucune année bissextile
# traitée à part : un jour d'écart à la frontière ne change pas la nature du risque).
TRANCHES_FRAICHEUR: tuple[tuple[int, float], ...] = (
    (365, 1.0),    # §4.8 « < 1 an »
    (1095, 0.8),   # §4.8 « 1 à 3 ans »
)
FRAICHEUR_ANCIENNE = 0.6   # §4.8 « > 3 ans »
FRAICHEUR_INCONNUE = 1.0   # Q4 : date inconnue -> pire cas, indicateur
                           # fraicheur_inconnue (ne pas sous-estimer faute de date)

# --- Exploitabilité : 5 scénarios × 15 types --------------------------------------
# Probabilité relative qu'un attaquant exploite ce type pour ce scénario. Échelle à
# 5 crans pour rester discutable : 1,0 « clé directe du scénario » ; 0,8 « levier
# majeur » ; 0,6 « aide nette » ; 0,4-0,5 « aide partielle » ; 0,2-0,3 « marginal ».
# Ordre des colonnes : usurpation, phishing_cible, harcelement, reputation,
# fraude_financiere. Raison de chaque ligne en commentaire.
_E = {
    # Mot de passe : prise de compte directe (usurpation), réutilisé pour la fraude ;
    # prouve la fuite dans un hameçonnage, donne accès aux contenus (réputation).
    _T.mot_de_passe: (1.0, 0.6, 0.4, 0.6, 0.8),
    # Pièce d'identité : clé de l'usurpation et de la fraude (ouverture de crédit) ;
    # peu utile au harcèlement et à la réputation.
    _T.identite: (1.0, 0.6, 0.4, 0.3, 1.0),
    # Photo : faux profil (usurpation), détournement (réputation), repérage
    # physique (harcèlement) ; quasi inutile au phishing et à la fraude.
    _T.photo: (0.7, 0.2, 0.6, 0.8, 0.2),
    # Coordonnée de type inconnu : canal de contact -> phishing et harcèlement.
    _T.coordonnee: (0.4, 0.8, 0.8, 0.2, 0.5),
    # Ancien compte : reprise de compte abandonné (usurpation), contenu ancien
    # gênant (réputation).
    _T.ancien_compte: (0.6, 0.4, 0.3, 0.6, 0.3),
    # Autre : rien n'est connu, plancher uniforme.
    _T.autre: (0.2, 0.2, 0.2, 0.2, 0.2),
    # Nom : base de toute usurpation et de tout message personnalisé.
    _T.nom: (0.6, 0.6, 0.4, 0.5, 0.4),
    # Email : canal même du phishing (1,0) ; identifiant de connexion.
    _T.email: (0.5, 1.0, 0.5, 0.2, 0.6),
    # Téléphone : canal direct du harcèlement (1,0), smishing, SIM swap.
    _T.telephone: (0.6, 0.8, 1.0, 0.2, 0.7),
    # Pseudo : retrouver les autres comptes (usurpation, harcèlement).
    _T.pseudo: (0.6, 0.4, 0.6, 0.5, 0.2),
    # Ville : localisation grossière, surtout utile au harcèlement.
    _T.ville: (0.3, 0.4, 0.7, 0.2, 0.2),
    # Employeur : prétexte de spear-phishing (0,9), fraude au président, pression
    # sur la réputation professionnelle.
    _T.employeur: (0.5, 0.9, 0.5, 0.7, 0.6),
    # Établissement : comme employeur, en plus faible.
    _T.etablissement: (0.4, 0.7, 0.5, 0.5, 0.3),
    # Centre d'intérêt : appât de phishing.
    _T.centre_interet: (0.2, 0.6, 0.3, 0.3, 0.3),
    # Service utilisé : faux message du service (0,9), fausse facture (0,6).
    _T.service_utilise: (0.4, 0.9, 0.2, 0.2, 0.6),
}
EXPLOITABILITE: Mapping[RiskDataType, Mapping[RiskScenario, float]] = MappingProxyType({
    type_: MappingProxyType(dict(zip(RiskScenario, valeurs, strict=True)))
    for type_, valeurs in _E.items()
})

# --- Rétention des trouvailles (Q3) -----------------------------------------------
STATUTS_RETENUS = frozenset({FindingStatus.confirmed, FindingStatus.to_review})
SEUIL_ER = 0.50   # Q3 : p_ER ≥ 0,50 ; en dessous, la trouvaille est plus
                  # probablement celle d'un homonyme que celle de l'utilisateur

# --- Agrégation ---------------------------------------------------------------------
ALPHA = 1.0       # raison : neutre (produit des « non-risques » tel quel). Ajusté plus
                  # tard sur la partie calibrage du jeu de profils -> nouvelle version
PLAFOND_RISQUE = MAX_FINDING_RISK  # 0,99 : aucune trouvaille n'est une certitude ;
                                   # garantit S < 100 (contrat)
SEUILS_NIVEAU = LEVEL_THRESHOLDS   # définis dans le contrat (25 / 50 / 75)
DECIMALES_PARTS = 2                # parts et gains arrondis au centième


# --- Actions (FR-S74) -----------------------------------------------------------------
class EffetAction(StrEnum):
    """Ce que le moteur change pour recalculer le score après l'action."""

    neutraliser_type = "neutraliser_type"   # sensibilité du type ramenée à 0
    visibilite = "visibilite"               # visibilité ramenée à une valeur fixée
    retrait = "retrait"                     # trouvaille retirée du calcul


@dataclass(frozen=True)
class RegleAction:
    """Quand une action s'applique à une trouvaille, son effet et son effort."""

    effort: RiskEffort
    effet: EffetAction
    si_types: frozenset[RiskDataType] = frozenset()
    si_modes: frozenset[CaptureMode] = frozenset()
    si_visibilite: float | None = None       # s'applique si la visibilité vaut ceci
    type_neutralise: RiskDataType | None = None
    visibilite_apres: float | None = None


ACTIONS: Mapping[RiskActionCode, RegleAction] = MappingProxyType({
    # Le mot de passe fuité devient inutile une fois changé : la trouvaille reste
    # (l'e-mail associé est toujours exposé), seul le type mot_de_passe tombe.
    # Effort faible : quelques minutes, sans tiers.
    RiskActionCode.changer_mot_de_passe: RegleAction(
        effort=RiskEffort.faible, effet=EffetAction.neutraliser_type,
        si_types=frozenset({_T.mot_de_passe}), type_neutralise=_T.mot_de_passe),
    # Déréférencement (droit à l'oubli) : la page reste en ligne mais n'est plus
    # trouvée par un moteur -> de « indexé » (1,0) à « public non indexé » (0,7).
    # Effort faible : formulaire en ligne du moteur.
    RiskActionCode.demander_dereferencement: RegleAction(
        effort=RiskEffort.faible, effet=EffetAction.visibilite,
        si_visibilite=1.0, visibilite_apres=0.7),
    # Suppression d'un compte que l'utilisateur contrôle (ancien compte, ou données
    # obtenues par export ou OAuth depuis son compte). Effort moyen : connexion,
    # parfois récupération d'accès.
    RiskActionCode.supprimer_compte: RegleAction(
        effort=RiskEffort.moyen, effet=EffetAction.retrait,
        si_types=frozenset({_T.ancien_compte}),
        si_modes=frozenset({CaptureMode.export_import, CaptureMode.oauth})),
    # Demande d'effacement au site (RGPD art. 17). Effort élevé : dépend d'un tiers,
    # délai d'un mois, relances possibles.
    RiskActionCode.demander_effacement: RegleAction(
        effort=RiskEffort.eleve, effet=EffetAction.retrait,
        si_modes=frozenset({CaptureMode.public_page, CaptureMode.search_api})),
})
# Une action par (code, trouvaille). Une fuite (breach_api) n'a pas d'effacement : la
# base de fuites ne répond pas ; seule l'action sur le mot de passe la neutralise.

# --- Correspondance avec les scénarios de la fiche persona (Q1) -------------------
SCENARIO_DEPUIS_PERSONA: Mapping[AttackerScenarioCode, RiskScenario] = MappingProxyType({
    AttackerScenarioCode.usurpation_identite: _S.usurpation,
    AttackerScenarioCode.hameconnage_cible: _S.phishing_cible,
    AttackerScenarioCode.reinitialisation_compte: _S.usurpation,  # Q1 : prise de compte
    AttackerScenarioCode.harcelement: _S.harcelement,
})


@dataclass(frozen=True)
class BaremeExposition:
    """Ensemble des constantes d'une version du barème d'exposition."""

    version: str
    sensibilite: Mapping[RiskDataType, float]
    type_par_categorie: Mapping[FindingCategory, RiskDataType]
    type_par_attribut: Mapping[PersonaAttributeKind, RiskDataType]
    visibilite_par_mode: Mapping[CaptureMode, float]
    visibilite_indexee: float
    visibilite_archive: float
    tranches_fraicheur: tuple[tuple[int, float], ...]
    fraicheur_ancienne: float
    fraicheur_inconnue: float
    exploitabilite: Mapping[RiskDataType, Mapping[RiskScenario, float]]
    statuts_retenus: frozenset[FindingStatus]
    seuil_er: float
    alpha: float
    plafond_risque: float
    seuils_niveau: tuple[tuple[int, object], ...]
    decimales_parts: int
    actions: Mapping[RiskActionCode, RegleAction] = field(default_factory=dict)
    scenario_depuis_persona: Mapping[AttackerScenarioCode, RiskScenario] = field(
        default_factory=dict)


BAREME_EXPOSITION_V1 = BaremeExposition(
    version=VERSION_EXPOSITION_V1,
    sensibilite=SENSIBILITE,
    type_par_categorie=TYPE_PAR_CATEGORIE,
    type_par_attribut=TYPE_PAR_ATTRIBUT,
    visibilite_par_mode=VISIBILITE_PAR_MODE,
    visibilite_indexee=VISIBILITE_INDEXEE,
    visibilite_archive=VISIBILITE_ARCHIVE,
    tranches_fraicheur=TRANCHES_FRAICHEUR,
    fraicheur_ancienne=FRAICHEUR_ANCIENNE,
    fraicheur_inconnue=FRAICHEUR_INCONNUE,
    exploitabilite=EXPLOITABILITE,
    statuts_retenus=STATUTS_RETENUS,
    seuil_er=SEUIL_ER,
    alpha=ALPHA,
    plafond_risque=PLAFOND_RISQUE,
    seuils_niveau=SEUILS_NIVEAU,
    decimales_parts=DECIMALES_PARTS,
    actions=ACTIONS,
    scenario_depuis_persona=SCENARIO_DEPUIS_PERSONA,
)


def _canonique(bareme: BaremeExposition) -> dict:
    """Forme JSON canonique de toutes les constantes (codes en chaînes, listes triées)."""
    def regle(r: RegleAction) -> dict:
        return {
            "effort": r.effort.value,
            "effet": r.effet.value,
            "si_types": sorted(t.value for t in r.si_types),
            "si_modes": sorted(m.value for m in r.si_modes),
            "si_visibilite": r.si_visibilite,
            "type_neutralise": r.type_neutralise.value if r.type_neutralise else None,
            "visibilite_apres": r.visibilite_apres,
        }

    return {
        "version": bareme.version,
        "sensibilite": {t.value: v for t, v in bareme.sensibilite.items()},
        "type_par_categorie": {c.value: t.value for c, t in bareme.type_par_categorie.items()},
        "type_par_attribut": {k.value: t.value for k, t in bareme.type_par_attribut.items()},
        "visibilite_par_mode": {m.value: v for m, v in bareme.visibilite_par_mode.items()},
        "visibilite_indexee": bareme.visibilite_indexee,
        "visibilite_archive": bareme.visibilite_archive,
        "tranches_fraicheur": [list(t) for t in bareme.tranches_fraicheur],
        "fraicheur_ancienne": bareme.fraicheur_ancienne,
        "fraicheur_inconnue": bareme.fraicheur_inconnue,
        "exploitabilite": {t.value: {s.value: v for s, v in ligne.items()}
                           for t, ligne in bareme.exploitabilite.items()},
        "statuts_retenus": sorted(s.value for s in bareme.statuts_retenus),
        "seuil_er": bareme.seuil_er,
        "alpha": bareme.alpha,
        "plafond_risque": bareme.plafond_risque,
        "seuils_niveau": [[seuil, str(niveau)] for seuil, niveau in bareme.seuils_niveau],
        "decimales_parts": bareme.decimales_parts,
        "actions": {code.value: regle(r) for code, r in bareme.actions.items()},
        "scenario_depuis_persona": {p.value: s.value
                                    for p, s in bareme.scenario_depuis_persona.items()},
    }


def empreinte_bareme(bareme: BaremeExposition = BAREME_EXPOSITION_V1) -> str:
    """SHA-256 de la forme JSON canonique du barème (gel, comme lexique-v1)."""
    canonique = json.dumps(_canonique(bareme), ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
    return hashlib.sha256(canonique.encode("utf-8")).hexdigest()
