"""Contrat I-12 : message de simulation d'hameçonnage et son débrief (B6).

Exigences : FR-P04 (type et niveau), FR-P05 (organisme fictif, domaine en `.test`),
FR-P06 (jetons de la persona masquée, remplacés en local à l'envoi), FR-P07
(marqueur technique ET bandeau visible en tête), FR-P09 (débrief en codes).
Critères §11 : 100 % des messages marqués, 0 donnée saisie collectée.

Ce que les validateurs garantissent sur un `SimulationMessage` :
- en-tête `X-PrivacyGuard-Simulation` dont la valeur est `simulation_id`, et
  bandeau visible en première ligne du corps ;
- domaine expéditeur fictif en `.test` (nom réservé, RFC 2606) ;
- jetons du texte (objet et corps) égaux à `tokens_used` ; seulement les jetons de
  l'utilisateur `<USER_PERSON|EMAIL|PHONE|HANDLE>` (et `_n`), jamais `<OTHER_…>` ;
- chaque indice est une plage valide de son propre champ ;
- aucune URL : le seul lien est l'emplacement `{lien_entrainement}`, présent une
  fois dans le corps et rempli à l'envoi par la page d'entraînement de C ;
- aucun champ de saisie (`<form>`, `<input>`, `<textarea>`, `<select>`,
  `<button>`) ni `mailto:` ;
- aucun champ hors schéma, aucun texte libre en dehors du message lui-même.

Le contrat ne connaît pas la liste des marques réelles : ce contrôle vit dans
`app.simulation_engine.controles`. Noms de champs en anglais, codes en français.
"""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic.json_schema import models_json_schema

from .fraud import RecommendationCode
from .models import _STRICT, _require_utc
from .pii import contains_cleartext_pii, is_canonical_uuid

SIMULATION_HEADER = "X-PrivacyGuard-Simulation"
TRAINING_LINK_PLACEHOLDER = "{lien_entrainement}"

# Jetons de l'utilisateur au format du masquage : <USER_T> ou <USER_T_n> (n ≥ 2).
PERSONA_TOKEN = re.compile(r"<USER_(?:PERSON|EMAIL|PHONE|HANDLE)(?:_(?:[2-9]|[1-9]\d+))?>")
# Toute forme de jeton, même malformée ou en minuscules : sert à n'en laisser passer aucun.
ANY_TOKEN = re.compile(r"<[A-Za-z]+_[A-Za-z0-9_]+>")
URL = re.compile(r"(?i)\b(?:https?|ftp)://|\bwww\.")
INPUT_FIELD = re.compile(r"(?i)<\s*(?:form|input|textarea|select|button)\b|mailto:")
PLACEHOLDER = re.compile(r"\{[^{}]*\}")
SIMULATION_ID = r"^sim-[a-z0-9-]{1,64}$"
TEST_DOMAIN = r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+test$"


# --- Énumérations (listes FERMÉES) ------------------------------------------
class SimulationScenarioType(StrEnum):
    """Les 8 types de FR-P04, dans l'ordre du cahier des charges."""

    colis = "colis"
    banque_fictive = "banque_fictive"
    support_technique = "support_technique"
    offre_emploi = "offre_emploi"
    reseau_social = "reseau_social"
    remboursement = "remboursement"
    fausse_facture = "fausse_facture"
    code_qr = "code_qr"


class SimulationLang(StrEnum):
    """FR et EN ; l'arabe est reporté (limite publiée)."""

    fr = "fr"
    en = "en"


class ClueCode(StrEnum):
    """Indices à repérer (FR-P09). Les 6 premiers reprennent un signal de B7."""

    urgence = "urgence"
    autorite = "autorite"
    demande_identifiants = "demande_identifiants"
    demande_paiement = "demande_paiement"
    promesse_irrealiste = "promesse_irrealiste"
    secret_ou_isolement = "secret_ou_isolement"
    salutation_generique = "salutation_generique"
    domaine_incoherent = "domaine_incoherent"
    expediteur_inattendu = "expediteur_inattendu"
    faute_langue = "faute_langue"
    menace_sanction = "menace_sanction"
    piece_jointe_inattendue = "piece_jointe_inattendue"
    code_qr_inattendu = "code_qr_inattendu"
    personnalisation_trompeuse = "personnalisation_trompeuse"


class ClueField(StrEnum):
    subject = "subject"
    body = "body"
    sender_display = "sender_display"
    sender_domain = "sender_domain"


class GenerationMode(StrEnum):
    llm = "llm"
    gabarit = "gabarit"


class FallbackReason(StrEnum):
    """Pourquoi un message attendu du modèle vient finalement du gabarit."""

    indisponible = "indisponible"
    politique_refusee = "politique_refusee"
    sortie_non_conforme = "sortie_non_conforme"
    controle_echoue = "controle_echoue"


class DebriefOutcome(StrEnum):
    signale = "signale"
    clique = "clique"
    ignore = "ignore"


class DebriefSource(StrEnum):
    """`coches` : indices cochés par l'utilisateur (codes) ; `evenement` : déduits."""

    coches = "coches"
    evenement = "evenement"


class ClueState(StrEnum):
    repere = "repere"
    manque = "manque"
    non_evalue = "non_evalue"


# État de chaque indice quand le débrief est déduit de l'événement (Q4).
STATE_FROM_EVENT: dict[DebriefOutcome, ClueState] = {
    DebriefOutcome.signale: ClueState.repere,
    DebriefOutcome.clique: ClueState.manque,
    DebriefOutcome.ignore: ClueState.non_evalue,
}

SimulationId = Annotated[str, Field(pattern=SIMULATION_ID)]
OneLine = Annotated[str, Field(min_length=1, max_length=200, pattern=r"^[^\r\n]+$")]


# --- Message -------------------------------------------------------------------
class SimulationMarker(BaseModel):
    """Marquage de simulation : en-tête technique ET bandeau visible (Q2)."""

    model_config = _STRICT

    header_name: Literal["X-PrivacyGuard-Simulation"]
    header_value: SimulationId
    banner: OneLine


class SimulationClue(BaseModel):
    """Plage [start, end) d'un indice dans un champ du message."""

    model_config = _STRICT

    code: ClueCode
    field: ClueField
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def _ordre(self) -> SimulationClue:
        if self.start >= self.end:
            raise ValueError("indice : start doit être < end")
        return self


class SimulationMessage(BaseModel):
    """Message de simulation produit par B6, AVANT remplacement des jetons."""

    model_config = _STRICT

    simulation_id: SimulationId
    user_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    templates_version: str = Field(pattern=r"^simulation-v\d+$")
    templates_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    generated_at: datetime
    scenario_type: SimulationScenarioType
    difficulty: int = Field(ge=1, le=5)
    lang: SimulationLang
    sender_display: str = Field(min_length=1, max_length=80, pattern=r"^[^\r\n]+$")
    sender_domain: str = Field(max_length=253, pattern=TEST_DOMAIN)
    subject: OneLine
    body: str = Field(min_length=1, max_length=5000)
    tokens_used: list[str]
    marker: SimulationMarker
    clues: list[SimulationClue]
    generation: GenerationMode
    fallback_reason: FallbackReason | None = None
    model: str | None = Field(default=None, min_length=1, max_length=80)

    @field_validator("user_id")
    @classmethod
    def _opaque_user(cls, value: str) -> str:
        if not is_canonical_uuid(value) and contains_cleartext_pii(value):
            raise ValueError("user_id contient une donnée en clair : refusé")
        return value

    @field_validator("generated_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return _require_utc(value)

    @model_validator(mode="after")
    def _marquage(self) -> SimulationMessage:
        if self.marker.header_value != self.simulation_id:
            raise ValueError("marqueur : la valeur de l'en-tête doit être simulation_id")
        if not self.body.startswith(self.marker.banner + "\n"):
            raise ValueError("marqueur : le bandeau doit ouvrir le corps du message")
        return self

    @model_validator(mode="after")
    def _jetons(self) -> SimulationMessage:
        if len(set(self.tokens_used)) != len(self.tokens_used):
            raise ValueError("tokens_used : doublon")
        if any(not PERSONA_TOKEN.fullmatch(t) for t in self.tokens_used):
            raise ValueError("tokens_used : jeton hors de la persona de l'utilisateur")
        if ANY_TOKEN.search(self.sender_display):
            raise ValueError("sender_display : aucun jeton permis")
        trouves = ANY_TOKEN.findall(self.subject) + ANY_TOKEN.findall(self.body)
        if any(not PERSONA_TOKEN.fullmatch(t) for t in trouves):
            raise ValueError("texte : jeton de tiers ou inconnu")
        if set(trouves) != set(self.tokens_used):
            raise ValueError("texte : les jetons doivent être exactement tokens_used")
        return self

    @model_validator(mode="after")
    def _sans_lien_ni_saisie(self) -> SimulationMessage:
        for champ in (self.subject, self.body, self.sender_display):
            if URL.search(champ):
                raise ValueError("aucune URL : seul {lien_entrainement} est permis")
            if INPUT_FIELD.search(champ):
                raise ValueError("aucun champ de saisie ni mailto")
        if PLACEHOLDER.search(self.subject) or PLACEHOLDER.search(self.sender_display):
            raise ValueError("emplacement de lien interdit hors du corps")
        emplacements = PLACEHOLDER.findall(self.body)
        if emplacements != [TRAINING_LINK_PLACEHOLDER]:
            raise ValueError("le corps doit contenir {lien_entrainement} une fois, et rien d'autre")
        return self

    @model_validator(mode="after")
    def _indices(self) -> SimulationMessage:
        textes = {ClueField.subject: self.subject, ClueField.body: self.body,
                  ClueField.sender_display: self.sender_display,
                  ClueField.sender_domain: self.sender_domain}
        vus: set[tuple[ClueCode, ClueField, int]] = set()
        for c in self.clues:
            if c.end > len(textes[c.field]):
                raise ValueError("indice : plage hors de son champ")
            if (c.code, c.field, c.start) in vus:
                raise ValueError("indice : doublon")
            vus.add((c.code, c.field, c.start))
        return self

    @model_validator(mode="after")
    def _generation(self) -> SimulationMessage:
        if self.generation is GenerationMode.llm:
            if self.model is None or self.fallback_reason is not None:
                raise ValueError("génération llm : modèle requis, aucun motif de repli")
        elif self.model is not None:
            raise ValueError("génération gabarit : aucun modèle")
        return self


# --- Débrief -----------------------------------------------------------------------
class DebriefClue(BaseModel):
    model_config = _STRICT

    code: ClueCode
    field: ClueField
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    state: ClueState

    @model_validator(mode="after")
    def _ordre(self) -> DebriefClue:
        if self.start >= self.end:
            raise ValueError("indice : start doit être < end")
        return self


class SimulationDebrief(BaseModel):
    """Débrief immédiat (FR-P09), en codes seulement : C traduit, rien n'est saisi."""

    model_config = _STRICT

    simulation_id: SimulationId
    outcome: DebriefOutcome
    source: DebriefSource
    clues: list[DebriefClue]
    recommendations: list[RecommendationCode]

    @model_validator(mode="after")
    def _coherence(self) -> SimulationDebrief:
        cles = [(c.code, c.field, c.start) for c in self.clues]
        if len(set(cles)) != len(cles):
            raise ValueError("débrief : indice en double")
        if len(set(self.recommendations)) != len(self.recommendations):
            raise ValueError("débrief : recommandation en double")
        if self.source is DebriefSource.evenement:
            attendu = STATE_FROM_EVENT[self.outcome]
            if any(c.state is not attendu for c in self.clues):
                raise ValueError(f"débrief déduit de « {self.outcome} » : état {attendu} partout")
        elif any(c.state is ClueState.non_evalue for c in self.clues):
            raise ValueError("débrief par cases cochées : chaque indice est repéré ou manqué")
        return self


# --- Schéma JSON (I-12) ------------------------------------------------------------
def simulation_json_schema() -> dict:
    """Schéma I-12 : les deux objets dans `$defs`, référencés par `properties`."""
    _, schema = models_json_schema(
        [(SimulationMessage, "validation"), (SimulationDebrief, "validation")],
        title="SimulationI12",
        description="Contrat I-12 : message de simulation (B6) et débrief (FR-P09).",
    )
    schema["type"] = "object"
    schema["properties"] = {
        "message": {"$ref": "#/$defs/SimulationMessage"},
        "debrief": {"$ref": "#/$defs/SimulationDebrief"},
    }
    return schema


class SimulationSchema:
    """Adaptateur pour `export_schemas` (un fichier par entrée de MODELS)."""

    @staticmethod
    def model_json_schema() -> dict:
        return simulation_json_schema()
