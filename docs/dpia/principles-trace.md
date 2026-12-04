# Traçabilité des Principes Éthiques & Légaux (P1–P8) — PrivacyGuard AI

| Principe | Exigences clés | Implémentation & Vérification |
|---|---|---|
| **P1 — Auto-recherche uniquement** | FR-S03, FR-S04, FR-S06 | `services/api/app/core/guardian.py` (`check_self_search`) + test `test_guardian_blocks_unverified_and_allows_verified` |
| **P2 — Consentement granulaire & révocable** | FR-S05, FR-P01 | `services/api/app/routers/trust.py` (`pg_consents`) + `supabase/migrations/202611290001_core_trust.sql` |
| **P3 — Minimisation & rétention limitée** | NFR-03, FR-D11, FR-F10 | `do_not_keep` par défaut sur `/api/v1/fraud/analyze`, zéro valeur saisie sur `/api/v1/forms/analyze`, purge `DELETE /api/v1/auth/me/purge` |
| **P4 — Confidentialité LLM** | FR-S30..FR-S36 | `packages/masking` + `packages/llm_gateway` (Ollama local par défaut, cloud bloqué sans consentement) |
| **P5 — Transparence & explicabilité** | FR-S43, FR-S72, NFR-14 | Scores bornés avec décomposition par signal, confiance et limites affichées |
| **P6 — Pas de collecte illicite / pas de reco faciale** | FR-S13, FR-S26, FR-S56 | `packages/er` (aucune reconnaissance faciale), registre de conformité `pg_compliance_registry` |
| **P7 — Simulation éthique & majorité** | FR-P04..P16 | Age gate >= 18 (`age_verified`), marques fictives uniquement, `[PRIVACYGUARD-SIMULATION]`, arrêt/purge instantané |
| **P8 — Sécurité by design & Audit infalsifiable** | NFR-01, NFR-02, NFR-05 | AES-256-GCM par DEK utilisateur, RLS Supabase, journal chaîné SHA-256 sans PII |
