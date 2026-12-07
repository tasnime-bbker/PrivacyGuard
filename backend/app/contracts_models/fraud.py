"""Contrat I-14 FraudVerdict : verdict de l'analyse de fraude d'un message (B7).

Producteur : B (`app.fraud`). Consommateur : C (interface C7). Exporté dans
`contracts/jsonschema/fraud_verdict.v1.json` par `export_schemas.py`.

Le verdict ne porte AUCUN contenu du message : ni texte, ni URL, ni domaine, ni
sortie libre du modèle. Seulement un score, des signaux nommés avec leurs points,
des phrases d'explication figées et des codes de recommandation. C affiche les
phrases à partir des codes (FR, AR, EN).

Noms de champs en anglais (comme les autres contrats), valeurs d'énumération en
français (noms du barème, ADR-0010) ; commentaires en français.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .models import _STRICT, FindingCategory, Severity, _require_utc
from .pii import contains_cleartext_pii


class FraudSignalName(str, Enum):
    """Signaux nommés du barème. Chaque point du score vient d'un de ces signaux."""

    # Linguistiques (FR-D05), produits par l'unique appel au modèle.
    urgence = "urgence"
    autorite = "autorite"
    demande_identifiants = "demande_identifiants"
    demande_paiement = "demande_paiement"
    usurpation = "usurpation"
    # Linguistiques ajoutés avec le gabarit v2 (barème v2, ADR-0010).
    promesse_irrealiste = "promesse_irrealiste"
    secret_ou_isolement = "secret_ou_isolement"
    # Techniques, issus de safe_inspect (I-13).
    identifiants_dans_url = "identifiants_dans_url"
    ressemble_marque_connue = "ressemble_marque_connue"
    hote_mixte_ou_idn = "hote_mixte_ou_idn"
    hote_invalide = "hote_invalide"
    reply_to_different = "reply_to_different"
    authentification_declaree_en_echec = "authentification_declaree_en_echec"
    url_non_chiffree = "url_non_chiffree"


class RecommendationCode(str, Enum):
    """Recommandations (FR-D09). Les phrases sont rendues par le consommateur."""

    # Immédiates.
    ne_pas_cliquer = "ne_pas_cliquer"
    ne_pas_repondre = "ne_pas_repondre"
    verifier_par_canal_officiel = "verifier_par_canal_officiel"
    signaler_message = "signaler_message"
    supprimer_message = "supprimer_message"
    # Parcours « j'ai déjà cliqué / répondu ».
    changer_mot_de_passe = "changer_mot_de_passe"
    activer_double_authentification = "activer_double_authentification"
    deconnecter_sessions = "deconnecter_sessions"
    contacter_banque = "contacter_banque"
    analyser_appareil = "analyser_appareil"
    surveiller_comptes = "surveiller_comptes"


IdentifierType = Literal["PERSON", "EMAIL", "PHONE", "HANDLE", "IBAN", "ADDRESS"]


class FraudSignal(BaseModel):
    """Un signal relevé et les points qu'il apporte au score."""

    model_config = _STRICT

    name: FraudSignalName
    family: Literal["linguistic", "technical"]
    points: int = Field(ge=0, le=100)
    explanation: str = Field(min_length=1)

    @field_validator("explanation")
    @classmethod
    def _no_pii(cls, value: str) -> str:
        if contains_cleartext_pii(value) is not None:
            raise ValueError("explanation contient une donnée en clair")
        return value


class ExposureMatch(BaseModel):
    """Donnée de l'utilisateur citée par le message ET déjà exposée (FR-D07).

    `finding_id` désigne la trouvaille confirmée, source probable de la donnée.
    Information seulement : aucune contribution au score (barème v1).
    """

    model_config = _STRICT

    finding_id: str = Field(min_length=1)
    category: FindingCategory
    identifier_type: IdentifierType


class FraudVerdict(BaseModel):
    """Verdict d'analyse de fraude d'un message suspect (contrat I-14)."""

    model_config = _STRICT

    analysis_id: str = Field(min_length=1)
    analysed_at: datetime
    bareme_version: str = Field(min_length=1)
    score: int = Field(ge=0, le=100)
    level: Severity
    signals: list[FraudSignal] = Field(default_factory=list)
    linguistic_status: Literal["ok", "unavailable", "refused"]
    technical_status: Literal["ok", "partial", "unavailable"]
    exposure: list[ExposureMatch] = Field(default_factory=list)
    recommendations: list[RecommendationCode] = Field(default_factory=list)
    already_clicked: list[RecommendationCode] = Field(default_factory=list)
    model: str | None = None
    duration_ms: int = Field(ge=0)

    @field_validator("analysed_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return _require_utc(value)

    @model_validator(mode="after")
    def _score_traceable(self) -> FraudVerdict:
        # FR-D08 : chaque point du score est attribué à un signal nommé.
        names = [signal.name for signal in self.signals]
        if len(names) != len(set(names)):
            raise ValueError("un signal ne peut apparaître qu'une fois")
        expected = min(100, sum(signal.points for signal in self.signals))
        if self.score != expected:
            raise ValueError("score différent de la somme plafonnée des points des signaux")
        return self
