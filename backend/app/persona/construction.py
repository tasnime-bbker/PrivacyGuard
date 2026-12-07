"""FR-S60, FR-S61, FR-S64 — construction DÉTERMINISTE de la fiche persona (sans modèle).

Entrées : les trouvailles CONFIRMÉES de l'utilisateur, chacune avec sa date de
capture (structure interne `TrouvailleDatee` : le contrat `Finding` n'a pas de date
et n'est pas modifié), et ses identifiants VÉRIFIÉS.

Sorties : une `PersonaSheet` (I-11) sans aucune valeur en clair.

- Identifiants : un attribut vient d'un identifiant vérifié retrouvé dans la capture
  (`TrouvailleDatee.identifiants`, porte d'occurrence) ou d'un jeton `<USER_T>` de
  l'extrait masqué quand un seul identifiant vérifié de ce type existe. Sa valeur ne
  sert qu'à calculer la référence HMAC, puis elle est oubliée.
- Centres d'intérêt et services : uniquement par le classement du domaine.
- Relations : comptes de jetons `<OTHER_T_n>` par type.
- Toute trouvaille qui relève d'une catégorie particulière est écartée en entier.

Règles versionnées (`regles=`) :
- `persona-v1` : la source d'un attribut est le domaine de la trouvaille ;
- `persona-v2` (défaut) : MINIMISATION (RGPD art. 5). Un domaine n'apparaît que s'il
  est dans la liste d'autorisation (classement, catégorie non bloquée), sous la forme
  de son entrée ; sinon il devient `site_non_classe`. Un site sensible absent de la
  table ne se lit donc plus dans la fiche, même si le lexique ne l'a pas arrêté.
Dans les deux cas : jamais de chemin d'URL ; centres d'intérêt et services seulement
par le classement d'une trouvaille non écartée.

Refus (`PersonaRefusee`, motif codé) : aucun identifiant vérifié, identifiant ou
trouvaille d'un autre utilisateur, trouvaille non confirmée, identifiant retrouvé non
vérifié. Le journal ne contient que des motifs codés et des comptes.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from app.contracts_models import (
    UNCLASSIFIED_SOURCE,
    CaptureMode,
    Finding,
    FindingStatus,
    IdentifierKind,
    InterestCategory,
    PersonaAttribute,
    PersonaAttributeKind,
    PersonaSheet,
    RelationCount,
    RelationType,
    ServiceCategory,
    VerifiedIdentifier,
    contains_cleartext_pii,
)

from .categories_particulieres import detecter_trouvaille
from .domaines import CLASSEMENT_DEFAUT, ClassementDomaines
from .graphe import construire_graphe
from .references import reference_identifiant, verifier_cle
from .vue_attaquant import scenarios_attaquant

REGLES_V1 = "persona-v1"
REGLES_V2 = "persona-v2"
REGLES = (REGLES_V1, REGLES_V2)
# Règles du produit : persona-v2. v1 reste disponible et testée (mesure v1).
REGLES_VERSION = REGLES_V2
_journal = logging.getLogger("app.persona")

K = PersonaAttributeKind
TYPE_ATTRIBUT: dict[IdentifierKind, PersonaAttributeKind] = {
    IdentifierKind.name: K.nom,
    IdentifierKind.email: K.email,
    IdentifierKind.phone: K.telephone,
    IdentifierKind.handle: K.pseudo,
    IdentifierKind.city: K.ville,
    IdentifierKind.employer: K.employeur,
    IdentifierKind.school: K.etablissement,
}
# Jetons du masquage qui désignent un identifiant vérifié (IBAN et adresse : hors fiche).
TYPE_JETON: dict[str, IdentifierKind] = {
    "PERSON": IdentifierKind.name,
    "EMAIL": IdentifierKind.email,
    "PHONE": IdentifierKind.phone,
    "HANDLE": IdentifierKind.handle,
}
_JETON_USER = re.compile(r"<USER_([A-Z]+)(?:_\d+)?>")
_JETON_OTHER = re.compile(r"<OTHER_([A-Z]+)_(\d+)>")


class MotifRefus(StrEnum):
    aucun_identifiant_verifie = "aucun_identifiant_verifie"
    identifiant_autre_utilisateur = "identifiant_autre_utilisateur"
    trouvaille_autre_utilisateur = "trouvaille_autre_utilisateur"
    trouvaille_non_confirmee = "trouvaille_non_confirmee"
    identifiant_non_verifie = "identifiant_non_verifie"


class PersonaRefusee(Exception):
    """Construction refusée ; le message ne contient que le motif codé."""

    def __init__(self, motif: MotifRefus) -> None:
        super().__init__(motif.value)
        self.motif = motif


@dataclass(frozen=True)
class TrouvailleDatee:
    """Une trouvaille, sa date de capture et les identifiants vérifiés retrouvés."""

    finding: Finding
    fetched_at: datetime
    identifiants: tuple[VerifiedIdentifier, ...] = ()

    def __post_init__(self) -> None:
        if self.fetched_at.tzinfo is None or self.fetched_at.utcoffset() is None:
            raise ValueError("fetched_at naïf refusé : fournir un instant UTC")


@dataclass
class _Cumul:
    finding_ids: set[str] = field(default_factory=set)
    domaines: set[str] = field(default_factory=set)
    modes: set[CaptureMode] = field(default_factory=set)
    observe: datetime | None = None
    confiance: float = 0.0

    def ajouter(self, trouvaille: TrouvailleDatee, domaine_affiche: str) -> None:
        finding = trouvaille.finding
        self.finding_ids.add(finding.id)
        self.domaines.add(domaine_affiche)
        self.modes.add(finding.source.mode)
        date = trouvaille.fetched_at.astimezone(UTC)
        self.observe = date if self.observe is None else max(self.observe, date)
        self.confiance = max(self.confiance, finding.er.probability)


def domaine_affiche(domaine: str, classement: ClassementDomaines, regles: str) -> str:
    """Ce que la fiche montre de la source : domaine (v1), entrée autorisée ou générique (v2)."""
    if regles == REGLES_V1:
        return domaine.strip().casefold()
    entree = classement.entree(domaine)
    if entree is None or entree[1].categorie is not None:
        return UNCLASSIFIED_SOURCE
    return entree[0]


def _refuser(motif: MotifRefus) -> PersonaRefusee:
    _journal.warning("persona: construction refusée (%s)", motif.value)
    return PersonaRefusee(motif)


def _maintenant() -> datetime:
    return datetime.now(UTC)


def _controler(user_id: str, trouvailles: Sequence[TrouvailleDatee],
               identifiants: Sequence[VerifiedIdentifier]) -> None:
    if not identifiants:
        raise _refuser(MotifRefus.aucun_identifiant_verifie)
    if any(i.user_id != user_id for i in identifiants):
        raise _refuser(MotifRefus.identifiant_autre_utilisateur)
    for trouvaille in trouvailles:
        if trouvaille.finding.user_id != user_id:
            raise _refuser(MotifRefus.trouvaille_autre_utilisateur)
        if trouvaille.finding.status is not FindingStatus.confirmed:
            raise _refuser(MotifRefus.trouvaille_non_confirmee)


def _references_par_type(trouvaille: TrouvailleDatee, verifies: set[tuple[IdentifierKind, str]],
                         uniques: dict[IdentifierKind, str], cle: bytes, user_id: str,
                         ) -> set[tuple[IdentifierKind, str]]:
    """(type, référence) des identifiants exposés par une trouvaille."""
    trouves: set[tuple[IdentifierKind, str]] = set()
    for identifiant in trouvaille.identifiants:
        paire = (identifiant.kind, reference_identifiant(cle, identifiant.kind, identifiant.value))
        if identifiant.user_id != user_id or paire not in verifies:
            raise _refuser(MotifRefus.identifiant_non_verifie)
        trouves.add(paire)
    explicites = {kind for kind, _ in trouves}
    for type_jeton in sorted({m.group(1) for m in
                              _JETON_USER.finditer(trouvaille.finding.masked_excerpt)}):
        kind = TYPE_JETON.get(type_jeton)
        if kind is None or kind in explicites:
            continue
        if kind in uniques:
            trouves.add((kind, uniques[kind]))
        else:
            _journal.info("persona: jeton ignoré (identifiant_ambigu_ou_absent)")
    return trouves


def construire_persona(
    user_id: str,
    trouvailles: Sequence[TrouvailleDatee],
    identifiants: Sequence[VerifiedIdentifier],
    *,
    cle: bytes,
    horloge: Callable[[], datetime] = _maintenant,
    classement: ClassementDomaines = CLASSEMENT_DEFAUT,
    regles: str = REGLES_VERSION,
) -> PersonaSheet:
    """Construit la fiche d'un utilisateur vérifié à partir de ses trouvailles confirmées."""
    if regles not in REGLES:
        raise ValueError(f"règles inconnues ; attendues : {', '.join(REGLES)}")
    verifier_cle(cle)
    _controler(user_id, trouvailles, identifiants)
    construit_le = horloge()
    if construit_le.tzinfo is None or construit_le.utcoffset() is None:
        raise ValueError("horloge : instant UTC attendu")

    verifies = {(i.kind, reference_identifiant(cle, i.kind, i.value)) for i in identifiants}
    par_type: dict[IdentifierKind, set[str]] = {}
    for kind, ref in verifies:
        par_type.setdefault(kind, set()).add(ref)
    uniques = {kind: next(iter(refs)) for kind, refs in par_type.items() if len(refs) == 1}

    cumuls: dict[tuple[PersonaAttributeKind, str], _Cumul] = {}
    mentions: dict[RelationType, list[int]] = {}
    ecartees = 0

    for trouvaille in sorted(trouvailles, key=lambda t: t.finding.id):
        finding = trouvaille.finding
        if detecter_trouvaille(finding, classement) is not None:
            ecartees += 1
            _journal.info("persona: trouvaille écartée (categorie_particuliere)")
            continue
        if contains_cleartext_pii(finding.source.domain):
            # Un domaine qui a la forme d'un e-mail ou d'un numéro ne s'affiche pas.
            ecartees += 1
            _journal.info("persona: trouvaille écartée (domaine_non_affichable)")
            continue
        affiche = domaine_affiche(finding.source.domain, classement, regles)
        for kind, ref in _references_par_type(trouvaille, verifies, uniques, cle, user_id):
            cumuls.setdefault((TYPE_ATTRIBUT[kind], ref), _Cumul()).ajouter(trouvaille, affiche)
        classe = classement.classer(finding.source.domain)
        if classe is not None and classe.service is not None:
            cumuls.setdefault((K.service_utilise, classe.service.value), _Cumul()).ajouter(
                trouvaille, affiche)
        if classe is not None and classe.interet is not None:
            cumuls.setdefault((K.centre_interet, classe.interet.value), _Cumul()).ajouter(
                trouvaille, affiche)
        tiers: dict[str, set[str]] = {}
        for match in _JETON_OTHER.finditer(finding.masked_excerpt):
            tiers.setdefault(match.group(1), set()).add(match.group(2))
        for type_jeton, numeros in tiers.items():
            if type_jeton in RelationType.__members__:
                compte = mentions.setdefault(RelationType(type_jeton), [0, 0])
                compte[0] += len(numeros)
                compte[1] += 1

    ordre = list(K)
    attributs = [_attribut(kind, code, cumul) for (kind, code), cumul in
                 sorted(cumuls.items(), key=lambda e: (ordre.index(e[0][0]), e[0][1]))]
    relations = [RelationCount(relation_type=t, mentions=mentions[t][0], findings=mentions[t][1])
                 for t in RelationType if t in mentions]
    fiche = PersonaSheet(
        user_id=user_id,
        built_at=construit_le,
        rules_version=regles,
        attributes=attributs,
        relations=relations,
        scenarios=scenarios_attaquant(a.kind for a in attributs),
        graph=construire_graphe(attributs, relations),
        excluded_findings=ecartees,
    )
    _journal.info("persona: fiche construite (%d attributs, %d trouvailles écartées, %s)",
                  len(attributs), ecartees, regles)
    return fiche


def _attribut(kind: PersonaAttributeKind, code: str, cumul: _Cumul) -> PersonaAttribute:
    if cumul.observe is None:   # impossible : un cumul naît avec une trouvaille
        raise RuntimeError("cumul vide")
    return PersonaAttribute(
        kind=kind,
        identifier_ref=code if kind not in (K.centre_interet, K.service_utilise) else None,
        interest=InterestCategory(code) if kind is K.centre_interet else None,
        service=ServiceCategory(code) if kind is K.service_utilise else None,
        finding_ids=sorted(cumul.finding_ids),
        source_domains=sorted(cumul.domaines),
        source_modes=sorted(cumul.modes, key=lambda m: m.value),
        observed_at=cumul.observe,
        confidence=cumul.confiance,
    )
