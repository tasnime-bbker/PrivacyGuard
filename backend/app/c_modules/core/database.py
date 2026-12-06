"""Async SQLAlchemy ORM models aligned with Supabase Member C schema (C0-C8)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.c_modules.core.config import settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Profile(Base):
    __tablename__ = "pg_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, default="")
    display_name: Mapped[str] = mapped_column(String(120), default="")
    role: Mapped[str] = mapped_column(String(20), default="user")
    locale: Mapped[str] = mapped_column(String(5), default="fr")
    age_verified: Mapped[bool] = mapped_column(Boolean, default=True)
    birth_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    totp_secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    encrypted_dek: Mapped[str] = mapped_column(Text, default="")
    charter_json: Mapped[str] = mapped_column(Text, default="{}")
    aliases_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AuditLog(Base):
    __tablename__ = "pg_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(36), default=lambda: str(uuid.uuid4()))
    actor_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(60), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(120), default="")
    decision: Mapped[str] = mapped_column(String(20), default="allow")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LegalRequest(Base):
    """C1: RGPD / INPDP request letters & tracking."""
    __tablename__ = "pg_legal_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    finding_id: Mapped[str] = mapped_column(String(80), default="")
    request_type: Mapped[str] = mapped_column(String(40), nullable=False)
    language: Mapped[str] = mapped_column(String(5), default="fr")
    controller_name: Mapped[str] = mapped_column(String(160), nullable=False)
    controller_email: Mapped[str] = mapped_column(String(255), default="")
    controller_validated: Mapped[bool] = mapped_column(Boolean, default=False)
    whitelisted_recipient: Mapped[bool] = mapped_column(Boolean, default=False)
    send_channel: Mapped[str] = mapped_column(String(20), default="copy")
    status: Mapped[str] = mapped_column(String(20), default="draft")
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    bounded_fields_json: Mapped[str] = mapped_column(Text, default="{}")
    evidence_hash: Mapped[str] = mapped_column(String(64), default="")
    recheck_status: Mapped[str] = mapped_column(String(30), default="pending")
    last_rechecked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IncidentReport(Base):
    """C2: Reports, escalation & evidence dossier."""
    __tablename__ = "pg_incident_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    language: Mapped[str] = mapped_column(String(5), default="fr")
    recipient_id: Mapped[str] = mapped_column(String(60), nullable=False)
    recipient_name: Mapped[str] = mapped_column(String(160), nullable=False)
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False)
    recipient_verified_on: Mapped[str] = mapped_column(String(20), nullable=False)
    human_validated: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    draft_text: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_dossier_json: Mapped[str] = mapped_column(Text, default="{}")
    escalation_chronology_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class FormAnalysisRecord(Base):
    """C3: Form Analyzer history (metadata only, NEVER typed values - FR-F10)."""
    __tablename__ = "pg_form_analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    target_url: Mapped[str] = mapped_column(Text, default="")
    domain: Mapped[str] = mapped_column(String(255), default="")
    purpose: Mapped[str] = mapped_column(String(60), default="account_signup")
    input_mode: Mapped[str] = mapped_column(String(20), default="pasted_html")
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    field_count: Mapped[int] = mapped_column(Integer, default=0)
    unnecessary_count: Mapped[int] = mapped_column(Integer, default=0)
    fields_json: Mapped[str] = mapped_column(Text, default="[]")
    technical_checks_json: Mapped[str] = mapped_column(Text, default="{}")
    policy_summary_json: Mapped[str] = mapped_column(Text, default="{}")
    dark_patterns_json: Mapped[str] = mapped_column(Text, default="[]")
    recommendations_json: Mapped[str] = mapped_column(Text, default="[]")
    exposure_correlation_json: Mapped[str] = mapped_column(Text, default="[]")
    analysis_duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TutorProgress(Base):
    """C5: Tutor skill profile, spaced repetition & badges."""
    __tablename__ = "pg_tutor_progress"
    __table_args__ = (UniqueConstraint("user_id", "theme", name="uq_tutor_user_theme"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    theme: Mapped[str] = mapped_column(String(60), nullable=False)
    skill_score: Mapped[int] = mapped_column(Integer, default=0)
    streak_days: Mapped[int] = mapped_column(Integer, default=1)
    completed_lessons_json: Mapped[str] = mapped_column(Text, default="[]")
    badges_json: Mapped[str] = mapped_column(Text, default="[]")
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    interval_days: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SimulationSettings(Base):
    """C6: Phishing simulation dedicated consent, frequency cap & time windows."""
    __tablename__ = "pg_simulation_settings"

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    consent_granted: Mapped[bool] = mapped_column(Boolean, default=False)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    allowed_attributes_json: Mapped[str] = mapped_column(Text, default='["full_name", "city"]')
    preferred_channel: Mapped[str] = mapped_column(String(20), default="in_app")
    window_start_hour: Mapped[int] = mapped_column(Integer, default=8)
    window_end_hour: Mapped[int] = mapped_column(Integer, default=20)
    weekly_cap: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SimulationRecord(Base):
    """C6: Phishing simulation inbox & event telemetry."""
    __tablename__ = "pg_simulations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    scenario_type: Mapped[str] = mapped_column(String(60), nullable=False)
    difficulty: Mapped[int] = mapped_column(Integer, default=1)
    channel: Mapped[str] = mapped_column(String(20), default="in_app")
    allowed_attributes_json: Mapped[str] = mapped_column(Text, default="[]")
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    fictional_brand: Mapped[str] = mapped_column(String(120), nullable=False)
    clues_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(20), default="delivered")
    reaction_delay_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FraudVerdictRecord(Base):
    """C7: Fraud analysis verdicts (respecting do_not_keep)."""
    __tablename__ = "pg_fraud_verdicts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    input_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), nullable=False)
    signals_json: Mapped[str] = mapped_column(Text, default="[]")
    explanation_json: Mapped[str] = mapped_column(Text, default="[]")
    recommendations_json: Mapped[str] = mapped_column(Text, default="[]")
    reported_to_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ComplianceGate(Base):
    """C8: Ethics protocol, DPIA, processing register & compliance gates."""
    __tablename__ = "pg_compliance_gates"

    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    owner: Mapped[str] = mapped_column(String(20), default="C")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    signed_by: Mapped[str] = mapped_column(String(120), default="")
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    artifact_path: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="")


engine = create_async_engine(settings.resolved_database_url, echo=False, future=True)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
