-- ============================================================================
-- PrivacyGuard AI (Member C Scope: C0-C8) - Migration 0001
-- Core Profile, Audit Trail (A3 contract), Letters (C1), Reports & Dossier (C2)
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector";

CREATE TABLE IF NOT EXISTS public.pg_profiles (
    id UUID PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL DEFAULT '',
    display_name TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin', 'supervisor')),
    locale TEXT NOT NULL DEFAULT 'fr' CHECK (locale IN ('fr', 'en', 'ar')),
    age_verified BOOLEAN NOT NULL DEFAULT TRUE,
    charter_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    aliases_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Audit log for confirmation events (FR-S84, FR-S103, FR-P15)
CREATE TABLE IF NOT EXISTS public.pg_audit_logs (
    id BIGSERIAL PRIMARY KEY,
    event_id UUID NOT NULL DEFAULT gen_random_uuid(),
    actor_id UUID NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL DEFAULT '',
    decision TEXT NOT NULL DEFAULT 'allow',
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- C1: RGPD / Tunisian Law 2004-63 / INPDP Request Letters & Tracking
CREATE TABLE IF NOT EXISTS public.pg_legal_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.pg_profiles(id) ON DELETE CASCADE,
    finding_id TEXT NOT NULL DEFAULT '',
    request_type TEXT NOT NULL CHECK (request_type IN (
        'erasure_art17', 'access_art15', 'rectification_art16',
        'objection_art21', 'delisting', 'inpdp_2004_63'
    )),
    language TEXT NOT NULL DEFAULT 'fr' CHECK (language IN ('fr', 'en', 'ar')),
    controller_name TEXT NOT NULL,
    controller_email TEXT NOT NULL DEFAULT '',
    controller_validated BOOLEAN NOT NULL DEFAULT FALSE,
    whitelisted_recipient BOOLEAN NOT NULL DEFAULT FALSE,
    send_channel TEXT NOT NULL DEFAULT 'copy' CHECK (send_channel IN ('copy', 'download', 'smtp')),
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'ready', 'sent', 'replied', 'resolved', 'escalated')),
    subject TEXT NOT NULL,
    body_text TEXT NOT NULL,
    bounded_fields_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    evidence_hash TEXT NOT NULL DEFAULT '',
    recheck_status TEXT NOT NULL DEFAULT 'pending',
    last_rechecked_at TIMESTAMPTZ,
    deadline_at TIMESTAMPTZ,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- C2: Incident Reports, Verified Recipients & Evidence Dossiers
CREATE TABLE IF NOT EXISTS public.pg_incident_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.pg_profiles(id) ON DELETE CASCADE,
    category TEXT NOT NULL CHECK (category IN ('impersonation', 'intimate_content', 'harassment', 'breach', 'fraud')),
    language TEXT NOT NULL DEFAULT 'fr' CHECK (language IN ('fr', 'en', 'ar')),
    recipient_id TEXT NOT NULL,
    recipient_name TEXT NOT NULL,
    recipient_email TEXT NOT NULL,
    recipient_verified_on DATE NOT NULL,
    human_validated BOOLEAN NOT NULL DEFAULT FALSE,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'validated', 'submitted', 'acknowledged', 'resolved', 'escalated')),
    title TEXT NOT NULL,
    draft_text TEXT NOT NULL,
    evidence_dossier_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    escalation_chronology_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
