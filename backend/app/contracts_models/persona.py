"""Contrat I-11 PersonaSheet : fiche d'exposition de l'utilisateur (B4).

Producteur : B (`app.persona`). Consommateur : C (fiche, vue attaquant, graphe).
Exporté dans `contracts/jsonschema/persona.v1.json` par `export_schemas.py`. La
partie « risque » d'I-11 viendra avec B5.

La fiche ne porte AUCUNE valeur en clair :
- un identifiant vérifié (nom, e-mail, téléphone, pseudo, ville, employeur,
  établissement) n'apparaît que par une référence HMAC-SHA256 calculée avec une clé
  propre à l'utilisateur, jamais stockée dans la fiche ;
- centres d'intérêt et services ne sont que des codes d'un vocabulaire FERMÉ, sans
  aucune catégorie particulière (FR-S61) ;
- les relations ne sont que des comptes par type de jeton de tiers ;
- aucune URL : la source n'est donnée que par son domaine (persona-v1), ou par son
  entrée de la liste d'autorisation, sinon le libellé `site_non_classe` (persona-v2).
Aucun champ de texte libre, à part des domaines et des libellés de graphe contrôlés
(validateur anti-PII en clair, comme `Finding`).

Noms de champs en anglais, valeurs d'énumération en français, commentaires en français.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, field_validator, model_validator

from .models import _STRICT, CaptureMode, _require_utc
from .pii import contains_cleartext_pii

HEX64 = r"^[0-9a-f]{64}$"
# Libellé générique d'une source hors liste d'autorisation (règles persona-v2) : le
# domaine réel n'apparaît pas dans la fiche (minimisation, RGPD art. 5).
UNCLASSIFIED_SOURCE = "site_non_classe"
# Une source est un domaine ou le libellé générique : jamais de chemin, ni d'espace.
SourceDomain = Annotated[str, Field(min_length=1, pattern=r"^[^/\s]+$")]


def _no_cleartext(value: str, champ: str) -> str:
    leak = contains_cleartext_pii(value)
    if leak:
        raise ValueError(f"{champ} contient une donnée en clair : refusé")
    return value


class PersonaAttributeKind(StrEnum):
    """Types d'attributs : liste FERMÉE (FR-S60). Aucun type de catégorie particulière."""

    # Identité
    nom = "nom"
    # Contacts
    email = "email"
    telephone = "telephone"
    pseudo = "pseudo"
    # Localisation (ville seulement : jamais d'adresse précise)
    ville = "ville"
    # Travail / études
    employeur = "employeur"
    etablissement = "etablissement"
    # Centres d'intérêt et services (vocabulaires fermés ci-dessous)
    centre_interet = "centre_interet"
    service_utilise = "service_utilise"


IDENTIFIER_KINDS = frozenset({
    PersonaAttributeKind.nom, PersonaAttributeKind.email, PersonaAttributeKind.telephone,
    PersonaAttributeKind.pseudo, PersonaAttributeKind.ville, PersonaAttributeKind.employeur,
    PersonaAttributeKind.etablissement,
})


class InterestCategory(StrEnum):
    """Centres d'intérêt : vocabulaire FERMÉ et non sensible (FR-S61, liste d'autorisation)."""

    sport = "sport"
    musique = "musique"
    cinema_series = "cinema_series"
    lecture = "lecture"
    jeux_video = "jeux_video"
    voyage = "voyage"
    cuisine = "cuisine"
    technologie = "technologie"
    photographie = "photographie"
    art = "art"
    mode = "mode"
    nature = "nature"
    automobile = "automobile"
    bricolage = "bricolage"
    animaux = "animaux"


class ServiceCategory(StrEnum):
    """Services utilisés : vocabulaire FERMÉ et non sensible (FR-S61, liste d'autorisation)."""

    reseau_social = "reseau_social"
    reseau_professionnel = "reseau_professionnel"
    messagerie = "messagerie"
    depot_code = "depot_code"
    forum_technique = "forum_technique"
    commerce_en_ligne = "commerce_en_ligne"
    streaming = "streaming"
    jeu_en_ligne = "jeu_en_ligne"
    annuaire = "annuaire"
    emploi = "emploi"
    blog = "blog"
    partage_photo = "partage_photo"
    formation_en_ligne = "formation_en_ligne"


class RelationType(StrEnum):
    """Type de jeton de tiers (`<OTHER_T_n>` du masquage). Aucune donnée de tiers."""

    PERSON = "PERSON"
    EMAIL = "EMAIL"
    PHONE = "PHONE"
    HANDLE = "HANDLE"
    IBAN = "IBAN"
    ADDRESS = "ADDRESS"


class AttackerScenarioCode(StrEnum):
    """Scénarios de la vue « attaquant en 5 minutes » (FR-S63), règles déterministes."""

    usurpation_identite = "usurpation_identite"
    hameconnage_cible = "hameconnage_cible"
    reinitialisation_compte = "reinitialisation_compte"
    harcelement = "harcelement"


class GraphNodeKind(StrEnum):
    utilisateur = "utilisateur"
    attribut = "attribut"
    source = "source"
    relation = "relation"


class GraphEdgeKind(StrEnum):
    expose = "expose"            # utilisateur -> attribut
    trouve_sur = "trouve_sur"    # attribut -> source (domaine)
    relation = "relation"        # utilisateur -> type de relation


class PersonaAttribute(BaseModel):
    """Un attribut de la fiche, avec sa source, sa date et sa confiance (FR-S60)."""

    model_config = _STRICT

    kind: PersonaAttributeKind
    # Référence HMAC-SHA256 (clé par utilisateur, hors fiche) : types d'identifiant seulement.
    identifier_ref: str | None = Field(default=None, pattern=HEX64)
    interest: InterestCategory | None = None
    service: ServiceCategory | None = None
    finding_ids: list[str] = Field(min_length=1)
    # persona-v1 : domaine de la trouvaille ; persona-v2 : entrée de la liste
    # d'autorisation, ou UNCLASSIFIED_SOURCE.
    source_domains: list[SourceDomain] = Field(min_length=1)
    source_modes: list[CaptureMode] = Field(min_length=1)
    observed_at: datetime   # capture la plus récente qui expose l'attribut
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("observed_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return _require_utc(value)

    @field_validator("finding_ids", "source_domains", "source_modes")
    @classmethod
    def _unique(cls, value: list) -> list:
        if len(set(value)) != len(value):
            raise ValueError("éléments en double refusés")
        return value

    @field_validator("source_domains")
    @classmethod
    def _domains_masked(cls, value: list[str]) -> list[str]:
        for domain in value:
            if not domain:
                raise ValueError("domaine vide refusé")
            _no_cleartext(domain, "source_domains")
        return value

    @model_validator(mode="after")
    def _one_value_matching_kind(self) -> PersonaAttribute:
        has_ref = self.identifier_ref is not None
        has_interest = self.interest is not None
        has_service = self.service is not None
        if self.kind in IDENTIFIER_KINDS:
            if not has_ref or has_interest or has_service:
                raise ValueError(f"{self.kind.value} : identifier_ref seul attendu")
        elif self.kind is PersonaAttributeKind.centre_interet:
            if not has_interest or has_ref or has_service:
                raise ValueError("centre_interet : interest seul attendu")
        elif not has_service or has_ref or has_interest:
            raise ValueError("service_utilise : service seul attendu")
        return self


class RelationCount(BaseModel):
    """Relations visibles : un compte par type de jeton de tiers, rien d'autre."""

    model_config = _STRICT

    relation_type: RelationType
    mentions: int = Field(ge=0)     # jetons de tiers distincts, sommés par trouvaille
    findings: int = Field(ge=0)     # trouvailles où ce type apparaît


class AttackerScenario(BaseModel):
    """Un scénario d'attaque rendu possible par les attributs exposés (FR-S63)."""

    model_config = _STRICT

    code: AttackerScenarioCode
    attribute_kinds: list[PersonaAttributeKind] = Field(min_length=1)
    explanation: str = Field(min_length=1)   # phrase figée du module, jamais composée

    @field_validator("explanation")
    @classmethod
    def _explanation_masked(cls, value: str) -> str:
        return _no_cleartext(value, "explanation")


class GraphNode(BaseModel):
    model_config = _STRICT

    id: str = Field(min_length=1)
    kind: GraphNodeKind
    label: str = Field(min_length=1)   # code de type ou domaine, jamais une valeur

    @field_validator("label")
    @classmethod
    def _label_masked(cls, value: str) -> str:
        return _no_cleartext(value, "label")


class GraphEdge(BaseModel):
    model_config = _STRICT

    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    kind: GraphEdgeKind


class PersonaGraph(BaseModel):
    """Données du graphe (FR-S65) : nœuds et arêtes. Le rendu appartient à C."""

    model_config = _STRICT

    nodes: list[GraphNode]
    edges: list[GraphEdge]

    @model_validator(mode="after")
    def _edges_reference_nodes(self) -> PersonaGraph:
        ids = [node.id for node in self.nodes]
        if len(set(ids)) != len(ids):
            raise ValueError("identifiant de nœud non unique")
        known = set(ids)
        for edge in self.edges:
            if edge.source not in known or edge.target not in known:
                raise ValueError("arête vers un nœud inconnu")
        return self


class PersonaSheet(BaseModel):
    """Fiche persona d'un utilisateur vérifié (I-11). Stockée chiffrée (FR-S62)."""

    model_config = _STRICT

    user_id: str = Field(min_length=1)
    built_at: datetime
    rules_version: str = Field(min_length=1)
    attributes: list[PersonaAttribute]
    relations: list[RelationCount]
    scenarios: list[AttackerScenario]
    graph: PersonaGraph
    # Trouvailles confirmées écartées (catégorie particulière, identifiant ambigu…) :
    # un compte seulement, sans motif ni catégorie.
    excluded_findings: int = Field(ge=0)

    @field_validator("built_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return _require_utc(value)

    @model_validator(mode="after")
    def _unique_scenarios(self) -> PersonaSheet:
        codes = [scenario.code for scenario in self.scenarios]
        if len(set(codes)) != len(codes):
            raise ValueError("scénario en double refusé")
        return self
