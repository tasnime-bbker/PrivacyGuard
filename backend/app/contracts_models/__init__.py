"""Contrats de données PrivacyGuard (pydantic v2). Propriétaire : Membre B."""

from .fraud import (
    ExposureMatch,
    FraudSignal,
    FraudSignalName,
    FraudVerdict,
    RecommendationCode,
)
from .models import (
    SUPPORTED_LANGS,
    CaptureMode,
    CaptureSource,
    ErScore,
    Finding,
    FindingCategory,
    FindingStatus,
    IdentifierKind,
    Lang,
    MaskedDocument,
    RawCapture,
    Severity,
    VerifiedIdentifier,
    sha256_hex,
)
from .pii import contains_cleartext_pii, find_cleartext_email, find_cleartext_phone

__all__ = [
    "CaptureMode",
    "CaptureSource",
    "ErScore",
    "ExposureMatch",
    "Finding",
    "FindingCategory",
    "FindingStatus",
    "FraudSignal",
    "FraudSignalName",
    "FraudVerdict",
    "IdentifierKind",
    "Lang",
    "MaskedDocument",
    "RawCapture",
    "RecommendationCode",
    "Severity",
    "SUPPORTED_LANGS",
    "VerifiedIdentifier",
    "sha256_hex",
    "contains_cleartext_pii",
    "find_cleartext_email",
    "find_cleartext_phone",
]
