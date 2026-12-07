"""Modèles de contrats PrivacyGuard (pydantic v2, validation stricte).

Propriétaire : Membre B. Ces modèles sont la frontière de confiance entre les
chantiers : toute donnée qui traverse un service est validée ici. Validation
stricte (aucune coercition de type) et champs inconnus interdits, pour qu'une
donnée mal formée échoue tôt plutôt que de se propager.

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .pii import contains_cleartext_pii

# Une capture peut être enregistrée dans N'IMPORTE QUELLE langue (code ISO 639-1
# à deux lettres minuscules) : une page en italien doit être stockée puis marquée
# non traitée, pas rejetée. SUPPORTED_LANGS liste celles que le pipeline traite.
SUPPORTED_LANGS = ("fr", "ar", "en")
Lang = Annotated[str, Field(pattern=r"^[a-z]{2}$")]

# Empreinte SHA-256 en hexadécimal minuscule (64 caractères).
HEX64 = r"^[0-9a-f]{64}$"


def sha256_hex(text: str) -> str:
    """Empreinte SHA-256 d'un texte, en hexadécimal minuscule."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- Énumérations ------------------------------------------------------------
class CaptureMode(str, Enum):
    """Comment la capture a été obtenue."""

    search_api = "search_api"
    public_page = "public_page"
    export_import = "export_import"
    oauth = "oauth"
    breach_api = "breach_api"


class FindingCategory(str, Enum):
    """Nature de la trouvaille."""

    contact = "contact"
    identity = "identity"
    photo = "photo"
    old_account = "old_account"
    leaked_password = "leaked_password"
    other = "other"


class Severity(str, Enum):
    """Gravité estimée d'une trouvaille."""

    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class FindingStatus(str, Enum):
    """Cycle de vie d'une trouvaille, de la détection au retrait."""

    new = "new"
    to_review = "to_review"
    confirmed = "confirmed"
    rejected = "rejected"
    archived = "archived"
    removed = "removed"


class IdentifierKind(str, Enum):
    """Type d'identifiant vérifié appartenant à l'utilisateur."""

    name = "name"
    email = "email"
    phone = "phone"
    handle = "handle"
    city = "city"
    employer = "employer"
    school = "school"


# Configuration commune : stricte + aucun champ surnuméraire accepté.
_STRICT = ConfigDict(strict=True, extra="forbid")


def _require_utc(value: datetime) -> datetime:
    """Exige un instant conscient du fuseau et le normalise en UTC."""
    if value.tzinfo is None:
        raise ValueError("datetime naïf refusé : fournir un instant conscient du fuseau (UTC)")
    return value.astimezone(UTC)


# --- Objets imbriqués --------------------------------------------------------
class CaptureSource(BaseModel):
    """Origine d'une capture : URL, domaine et mode d'obtention."""

    model_config = _STRICT

    url: str = Field(min_length=1)
    domain: str = Field(min_length=1)
    mode: CaptureMode


class ErScore(BaseModel):
    """Score de résolution d'entité : probabilité et signaux ayant contribué."""

    model_config = _STRICT

    probability: float = Field(ge=0.0, le=1.0)
    signals: dict[str, float] = Field(default_factory=dict)


# --- Modèles principaux ------------------------------------------------------
class RawCapture(BaseModel):
    """Capture brute d'une page ou d'un enregistrement, avant toute analyse."""

    model_config = _STRICT

    id: str = Field(min_length=1)
    user_id: str = Field(min_length=1)
    source: CaptureSource
    fetched_at: datetime
    # http_status n'est renseigné que lorsqu'une page a réellement été récupérée,
    # c.-à-d. en mode public_page (voir ADR-0006). search_api, oauth,
    # export_import et breach_api n'effectuent aucune requête de page : pour eux
    # http_status est absent (None), et cette absence est une information, non un
    # trou. Les bornes 100-599 restent appliquées quand le champ est présent.
    http_status: int | None = Field(default=None, ge=100, le=599)
    title: str
    lang: Lang
    raw_text: str
    content_hash: str = Field(pattern=HEX64)
    retention_until: datetime

    @field_validator("fetched_at", "retention_until")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return _require_utc(value)

    @model_validator(mode="after")
    def _retention_after_fetch(self) -> RawCapture:
        if self.retention_until < self.fetched_at:
            raise ValueError("retention_until doit être postérieur ou égal à fetched_at")
        return self

    @model_validator(mode="after")
    def _http_status_required_for_fetched_page(self) -> RawCapture:
        # public_page est le seul mode qui correspond à la récupération effective
        # d'une page : lui seul exige un http_status.
        if self.source.mode is CaptureMode.public_page and self.http_status is None:
            raise ValueError("http_status est obligatoire pour une capture en mode public_page")
        return self

    @property
    def is_supported(self) -> bool:
        """Vrai si la langue de la capture fait partie des langues traitées."""
        return self.lang in SUPPORTED_LANGS


class Finding(BaseModel):
    """Trouvaille dérivée d'une capture ; l'extrait montré est toujours masqué."""

    model_config = _STRICT

    id: str = Field(min_length=1)
    user_id: str = Field(min_length=1)
    capture_id: str = Field(min_length=1)
    source: CaptureSource
    capture_hash: str = Field(pattern=HEX64)
    masked_excerpt: str
    category: FindingCategory
    severity: Severity
    er: ErScore
    status: FindingStatus

    @field_validator("masked_excerpt")
    @classmethod
    def _must_be_masked(cls, value: str) -> str:
        leak = contains_cleartext_pii(value)
        if leak is not None:
            raise ValueError(
                f"masked_excerpt contient une donnée en clair ({leak!r}) : il doit être masqué"
            )
        return value


# FORMAT RÉEL DES JETONS — fixé par `app.masking.masking._token_for` :
#   <USER_{TYPE}>      premier identifiant de l'utilisateur   (ex. <USER_EMAIL>)
#   <USER_{TYPE}_{n}>  identifiants suivants, n ≥ 2           (ex. <USER_EMAIL_2>)
#   <OTHER_{TYPE}_{n}> tiers, n ≥ 1                           (ex. <OTHER_PERSON_1>)
# avec TYPE ∈ PERSON, EMAIL, PHONE, HANDLE, IBAN, ADDRESS. La politique de la
# passerelle LLM (ADR-0009) refuse tout jeton hors de ce format.
# L'exemple « [EMAIL_1] » de la docstring ci-dessous est PÉRIMÉ. La docstring est
# exportée dans contracts/jsonschema/masked_document.v1.json (champ description) :
# la corriger modifie un contrat à trois propriétaires — changement proposé à A et
# C, non appliqué ici.
class MaskedDocument(BaseModel):
    """Document masqué prêt à être envoyé au modèle.

    IMPORTANT : la table de correspondance jeton -> valeur réelle n'est PAS un
    champ de ce modèle. Elle vit uniquement en mémoire dans le service de
    masquage et ne doit jamais être sérialisée avec le document. `tokens` ne
    contient que les jetons substituts présents dans le texte (ex. "[EMAIL_1]"),
    jamais les valeurs d'origine.
    """

    model_config = _STRICT

    text: str
    tokens: list[str] = Field(default_factory=list)
    source_capture_id: str = Field(min_length=1)
    lang: Lang

    @field_validator("text")
    @classmethod
    def _must_be_masked(cls, value: str) -> str:
        leak = contains_cleartext_pii(value)
        if leak is not None:
            raise ValueError(
                f"text contient une donnée en clair ({leak!r}) : le document doit être masqué"
            )
        return value


class VerifiedIdentifier(BaseModel):
    """Identifiant vérifié de l'utilisateur, servant notamment au masquage."""

    model_config = _STRICT

    user_id: str = Field(min_length=1)
    kind: IdentifierKind
    value: str = Field(min_length=1)
    verified_at: datetime
    method: str = Field(min_length=1)

    @field_validator("verified_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return _require_utc(value)
