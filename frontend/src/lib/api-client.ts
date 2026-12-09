import { apiBaseForPage } from "./api-base";

const API_BASE = apiBaseForPage(process.env.NEXT_PUBLIC_API_URL || "", "");
const TOKEN_KEY = "pg_access_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

export async function apiFetch<T = unknown>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    credentials: "include",
    headers,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err?.error?.message || err?.detail || `HTTP ${res.status}`);
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("text/csv")) return (await res.text()) as unknown as T;
  return (await res.json()) as T;
}

export interface UserProfile {
  id: string;
  email: string;
  display_name: string;
  role: string;
  locale: string;
  birth_year?: number | null;
  age_verified: boolean;
  aliases?: string[];
  phone?: string;
  city?: string;
  employer?: string;
  school?: string;
  secondary_emails?: string[];
  social_handles?: string[];
}

export interface FixtureFinding {
  id: string;
  domain: string;
  source_url: string;
  capture_hash: string;
  captured_at: string;
  category: string;
  severity: string;
  masked_excerpt: string;
  controller_hint: string;
  controller_email: string;
  exposed_attributes: string[];
}

export interface LegalLetter {
  id: string;
  finding_id: string;
  request_type: string;
  language: string;
  controller_name: string;
  controller_email: string;
  controller_validated: boolean;
  whitelisted_recipient: boolean;
  send_channel: string;
  status: string;
  subject: string;
  body_text: string;
  source_url?: string;
  bounded_reason?: string;
  finding_excerpt?: string;
  evidence_hash: string;
  recheck_status: string;
  last_rechecked_at?: string | null;
  deadline_at: string | null;
  days_remaining: number | null;
  overdue: boolean;
  sent_at: string | null;
}

export interface VerifiedRecipient {
  id: string;
  name: string;
  kind: string;
  email: string;
  portal_url: string;
  verified_on: string;
  supported_categories: string[];
}

export interface IncidentReport {
  id: string;
  category: string;
  recipient_name: string;
  recipient_email: string;
  recipient_verified_on: string;
  human_validated: boolean;
  status: string;
  title: string;
  draft_text: string;
  evidence_dossier: {
    capture_reference?: string;
    source_url?: string;
    capture_sha256?: string;
    captured_at?: string;
    consultation_history?: Array<{ timestamp: string; event: string }>;
  };
  escalation_chronology: Array<{ date: string; actor: string; event: string }>;
}

export interface FormAnalysisResult {
  target_url: string;
  domain: string;
  purpose: string;
  input_mode: string;
  risk_score: number;
  verdict?: { level: "high" | "moderate" | "low"; title: string; summary: string };
  score_breakdown?: Array<{ label: string; points: number }>;
  field_count: number;
  essential_count?: number;
  unnecessary_count: number;
  fields: Array<{
    name: string;
    label: string;
    type: string;
    required: boolean;
    sensitivity: string;
    necessary: boolean;
    justification: string;
  }>;
  technical_checks: {
    https: boolean;
    typosquat_risk: boolean;
    third_party_scripts: string[];
    redirects_count: number;
  };
  policy_summary: { found: boolean; links: string[]; summary: string };
  dark_patterns: Array<{ pattern: string; severity?: string; detail: string }>;
  red_flags?: Array<{ category: string; label: string; severity: string; points: number; excerpt: string; detail: string }>;
  suspicion_status?: "not_suspicious" | "suspicious" | "highly_suspicious";
  exposure_correlation: Array<{ attribute: string; exposed_on: string; note: string }>;
  recommendations: string[];
  analysis_duration_ms: number;
  typed_values_stored: boolean;
  analysis_engine?: string;
}

export interface TutorCatalogue {
  themes: Array<{ id: string; label: string }>;
  modules?: Array<{ key: string; label: string; href: string; description: string }>;
  lessons: Array<{
    id: string;
    theme: string;
    module_key?: string;
    module_label?: string;
    module_href?: string;
    level: string;
    duration_minutes: number;
    title: string;
    summary: string;
    content_md: string;
    key_points?: string[];
    source_name: string;
    source_url: string;
    validated_at: string;
    quiz: Array<{ question: string; options: string[]; correct_index: number; explanation?: string }>;
  }>;
  total_lessons: number;
  completed_count: number;
  badges: string[];
  certificate_eligible: boolean;
  progress: Record<string, { skill_score: number; streak_days: number; completed_lessons: string[]; badges: string[]; interval_days: number }>;
  charter: { commitments?: string[]; signed?: boolean; signed_at?: string };
}

export const apiClient = {
  login: (email: string, password: string) =>
    apiFetch<{ access_token: string; user: UserProfile }>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  signup: (email: string, password: string, display_name = "", birth_year = 2000) =>
    apiFetch<{ access_token: string; user: UserProfile }>("/api/v1/auth/signup", {
      method: "POST",
      body: JSON.stringify({ email, password, display_name, birth_year }),
    }),
  logout: () => apiFetch<{ signed_in: boolean }>("/api/v1/auth/logout", { method: "POST" }),
  me: () => apiFetch<UserProfile>("/api/v1/auth/me"),
  updateMe: (payload: Partial<UserProfile>) =>
    apiFetch<UserProfile>("/api/v1/auth/me", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteAccount: () => apiFetch<{ deleted: boolean }>("/api/v1/auth/me", { method: "DELETE" }),
  health: () => apiFetch<{ status: string; database_backend: string; supabase_configured: boolean }>("/api/v1/health"),
};
