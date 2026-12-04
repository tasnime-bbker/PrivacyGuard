-- ============================================================================
-- PrivacyGuard AI (Member C Scope: C3-C8) - Migration 0002
-- Form Analyzer (C3), Tutor & pgvector RAG (C5), Simulation UX (C6),
-- Fraud UX (C7), Ethics & Compliance Gates (C8)
-- ============================================================================

-- C3: Form Analyzer History (NEVER stores typed input values - FR-F10)
CREATE TABLE IF NOT EXISTS public.pg_form_analyses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES public.pg_profiles(id) ON DELETE CASCADE,
    target_url TEXT NOT NULL DEFAULT '',
    domain TEXT NOT NULL DEFAULT '',
    purpose TEXT NOT NULL DEFAULT 'account_signup',
    input_mode TEXT NOT NULL DEFAULT 'pasted_html' CHECK (input_mode IN ('url', 'live_dom', 'pasted_html')),
    risk_score NUMERIC NOT NULL,
    field_count INTEGER NOT NULL DEFAULT 0,
    unnecessary_count INTEGER NOT NULL DEFAULT 0,
    fields_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    technical_checks_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    policy_summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    dark_patterns_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    recommendations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    exposure_correlation_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    analysis_duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- C5: Tutor Lessons, RAG Chunks (pgvector), Progress & Spaced Repetition
CREATE TABLE IF NOT EXISTS public.pg_tutor_lessons (
    id TEXT PRIMARY KEY,
    theme TEXT NOT NULL,
    level TEXT NOT NULL CHECK (level IN ('beginner', 'intermediate', 'advanced')),
    language TEXT NOT NULL DEFAULT 'fr',
    duration_minutes INTEGER NOT NULL DEFAULT 5,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    content_md TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    validated_at DATE NOT NULL DEFAULT CURRENT_DATE,
    quiz_json JSONB NOT NULL DEFAULT '[]'::jsonb
);

CREATE TABLE IF NOT EXISTS public.pg_tutor_chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lesson_id TEXT NOT NULL REFERENCES public.pg_tutor_lessons(id) ON DELETE CASCADE,
    chunk_text TEXT NOT NULL,
    embedding vector(384),
    source_title TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS public.pg_tutor_progress (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.pg_profiles(id) ON DELETE CASCADE,
    theme TEXT NOT NULL,
    skill_score INTEGER NOT NULL DEFAULT 0,
    streak_days INTEGER NOT NULL DEFAULT 0,
    completed_lessons_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    badges_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    next_review_at TIMESTAMPTZ,
    interval_days INTEGER NOT NULL DEFAULT 1,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, theme)
);

-- C6: Phishing Simulation Delivery, Consent, Caps & Zero-Collection Landing
CREATE TABLE IF NOT EXISTS public.pg_simulation_settings (
    user_id UUID PRIMARY KEY REFERENCES public.pg_profiles(id) ON DELETE CASCADE,
    consent_granted BOOLEAN NOT NULL DEFAULT FALSE,
    paused BOOLEAN NOT NULL DEFAULT FALSE,
    allowed_attributes_json JSONB NOT NULL DEFAULT '["full_name", "city"]'::jsonb,
    preferred_channel TEXT NOT NULL DEFAULT 'in_app' CHECK (preferred_channel IN ('in_app', 'smtp', 'sms_sandbox')),
    window_start_hour INTEGER NOT NULL DEFAULT 9,
    window_end_hour INTEGER NOT NULL DEFAULT 19,
    weekly_cap INTEGER NOT NULL DEFAULT 1,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.pg_simulations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.pg_profiles(id) ON DELETE CASCADE,
    scenario_type TEXT NOT NULL,
    difficulty INTEGER NOT NULL CHECK (difficulty BETWEEN 1 AND 5),
    channel TEXT NOT NULL CHECK (channel IN ('in_app', 'smtp', 'sms_sandbox')),
    allowed_attributes_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    subject TEXT NOT NULL,
    body_text TEXT NOT NULL,
    fictional_brand TEXT NOT NULL,
    clues_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL DEFAULT 'delivered' CHECK (status IN ('delivered', 'opened', 'clicked', 'reported', 'debriefed')),
    reaction_delay_seconds INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- C7: Fraud Analysis History (respecting "do not keep" flag)
CREATE TABLE IF NOT EXISTS public.pg_fraud_verdicts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.pg_profiles(id) ON DELETE CASCADE,
    input_kind TEXT NOT NULL CHECK (input_kind IN ('text', 'eml', 'msg', 'screenshot')),
    risk_score NUMERIC NOT NULL,
    risk_level TEXT NOT NULL CHECK (risk_level IN ('low', 'moderate', 'high', 'critical')),
    signals_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    explanation_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    recommendations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    reported_to_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- C8: Ethics Protocol, DPIA, Processing Register & Compliance Gates
CREATE TABLE IF NOT EXISTS public.pg_compliance_gates (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    owner TEXT NOT NULL DEFAULT 'C',
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'draft', 'signed', 'verified')),
    signed_by TEXT NOT NULL DEFAULT '',
    signed_at TIMESTAMPTZ,
    artifact_path TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT ''
);
