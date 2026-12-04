-- ============================================================================
-- PrivacyGuard AI (Member C Scope) - Migration 0003: Supabase Row-Level Security
-- ============================================================================

ALTER TABLE public.pg_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pg_audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pg_legal_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pg_incident_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pg_form_analyses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pg_tutor_progress ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pg_simulation_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pg_simulations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pg_fraud_verdicts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pg_tutor_lessons ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pg_tutor_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pg_compliance_gates ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Profiles: owner only" ON public.pg_profiles FOR ALL USING (auth.uid() = id) WITH CHECK (auth.uid() = id);
CREATE POLICY "Audit: actor read own" ON public.pg_audit_logs FOR SELECT USING (auth.uid() = actor_id);
CREATE POLICY "Legal requests: owner only" ON public.pg_legal_requests FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Incident reports: owner only" ON public.pg_incident_reports FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Form analyses: owner only" ON public.pg_form_analyses FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Tutor progress: owner only" ON public.pg_tutor_progress FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Simulation settings: owner only" ON public.pg_simulation_settings FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Simulations: owner only" ON public.pg_simulations FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Fraud verdicts: owner only" ON public.pg_fraud_verdicts FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Tutor lessons: authenticated read" ON public.pg_tutor_lessons FOR SELECT USING (auth.role() = 'authenticated');
CREATE POLICY "Tutor chunks: authenticated read" ON public.pg_tutor_chunks FOR SELECT USING (auth.role() = 'authenticated');
CREATE POLICY "Compliance gates: authenticated read" ON public.pg_compliance_gates FOR SELECT USING (auth.role() = 'authenticated');
