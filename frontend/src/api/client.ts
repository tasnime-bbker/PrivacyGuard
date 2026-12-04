import type { ApiClient, Candidate, ExposureFinding, PlatformAgentRun, SearchDiagnostics, SearchSource, WorkflowProgress } from "./types";

const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api";
const sessionKey = "privacyGuardSession";
const identityKey = "privacyGuardIdentity";
const confirmationKey = "privacyGuardConfirmation";

type StoredIdentity = { name: string; email: string; phone?: string };
type StoredConfirmation = { urls: string[]; handles: string[]; allowedPlatformIds: string[] };

function record(value: unknown): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("The API returned an invalid response.");
  }
  return value as Record<string, unknown>;
}

function string(value: unknown, field: string): string {
  if (typeof value !== "string") throw new Error(`The API response is missing ${field}.`);
  return value;
}

function stringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

function readSession(): string {
  const sessionId = window.sessionStorage.getItem(sessionKey);
  if (!sessionId) throw new Error("Verify your identity before continuing.");
  return sessionId;
}

function readStored<T>(key: string): T | null {
  const value = window.sessionStorage.getItem(key);
  if (!value) return null;
  try {
    return JSON.parse(value) as T;
  } catch {
    window.sessionStorage.removeItem(key);
    return null;
  }
}

async function request(path: string, init?: RequestInit): Promise<unknown> {
  const response = await fetch(`${apiBase}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const error = body && typeof body === "object" ? (body as { error?: { message?: unknown } }).error : undefined;
    throw new Error(typeof error?.message === "string" ? error.message : `Request failed (${response.status}).`);
  }
  return body;
}

function mapCandidate(value: unknown): Candidate {
  const item = record(value);
  const confidence = typeof item.confidence === "number" ? item.confidence : 0;
  return {
    id: string(item.id, "candidate id"),
    platform: string(item.platform, "candidate platform"),
    profile: string(item.profile, "candidate profile"),
    imageUrl: typeof item.image_url === "string" ? item.image_url : undefined,
    displayName: typeof item.display_name === "string" ? item.display_name : undefined,
    headline: typeof item.headline === "string" ? item.headline : undefined,
    confidence,
    status: item.status === "confirmed" ? "confirmed" : "needs_confirmation",
  };
}

function mapAgentRun(value: unknown): PlatformAgentRun {
  const item = record(value);
  const state = item.state;
  if (state !== "complete" && state !== "missing_config" && state !== "failed" && state !== "rejected" && state !== "unsupported") {
    throw new Error("The API returned an invalid platform-agent status.");
  }
  return {
    source: string(item.source, "agent source"),
    platform: string(item.platform, "platform"),
    state,
    message: typeof item.message === "string" ? item.message : undefined,
    profile: typeof item.profile === "string" ? item.profile : undefined,
    recordCount: typeof item.record_count === "number" ? item.record_count : undefined,
    records: Array.isArray(item.records) ? item.records : undefined,
    profileData: item.profile_data && typeof item.profile_data === "object" && !Array.isArray(item.profile_data)
      ? item.profile_data as Record<string, unknown>
      : undefined,
    outputFile: typeof item.output_file === "string" ? item.output_file : undefined,
  };
}

function mapWorkflowProgress(value: unknown): WorkflowProgress {
  const item = record(value);
  const agents = Array.isArray(item.agents) ? item.agents : [];
  return {
    phase: typeof item.phase === "string" ? item.phase : "starting",
    message: typeof item.message === "string" ? item.message : "Preparing workflow",
    percentage: typeof item.percentage === "number" ? Math.max(0, Math.min(100, item.percentage)) : 0,
    agents: agents.map((value) => {
      const agent = record(value);
      return {
        name: typeof agent.name === "string" ? agent.name : "Agent",
        state: typeof agent.state === "string" ? agent.state : "waiting",
        message: typeof agent.message === "string" ? agent.message : "Waiting to start",
        percentage: typeof agent.percentage === "number" ? Math.max(0, Math.min(100, agent.percentage)) : 0,
      };
    }),
  };
}

function mapSource(value: unknown, query: string): SearchSource {
  const item = record(value);
  const rawOutput = item.raw_output && typeof item.raw_output === "object" ? item.raw_output as Record<string, unknown> : {};
  const records = Array.isArray(rawOutput.records) ? rawOutput.records.length : 0;
  return {
    source: typeof item.source === "string" ? item.source : "Platform search",
    query,
    state: "complete",
    rawRecords: records,
  };
}

function mapExposureFinding(value: unknown): ExposureFinding {
  const item = record(value);
  const searchedType = item.searched_type;
  if (searchedType !== "name" && searchedType !== "email" && searchedType !== "phone") {
    throw new Error("The API returned an invalid exposure result.");
  }
  return {
    searched: string(item.searched, "searched value"),
    searchedType,
    category: string(item.category, "category"),
    domain: string(item.domain, "domain"),
    exactMatch: item.exact_match === true,
    title: string(item.title, "title"),
    url: string(item.url, "url"),
    snippet: string(item.snippet, "snippet"),
  };
}

export const liveClient: ApiClient = {
  async verifyIdentity(input) {
    const body = record(await request("/identity/verify", { method: "POST", body: JSON.stringify(input) }));
    const sessionId = string(body.session_id, "session id");
    window.sessionStorage.setItem(sessionKey, sessionId);
    window.sessionStorage.setItem(identityKey, JSON.stringify(input));
    window.sessionStorage.removeItem(confirmationKey);
    return { verificationStatus: string(body.verification_status, "verification status"), sessionId };
  },

  async getWorkflowProgress() {
    const sessionId = readSession();
    return mapWorkflowProgress(await request(`/progress/${encodeURIComponent(sessionId)}`));
  },

  async searchExposure(consent) {
    const body = record(await request("/search/exposure", {
      method: "POST",
      body: JSON.stringify({ session_id: readSession(), consent }),
    }));
    return Array.isArray(body.findings) ? body.findings.map(mapExposureFinding) : [];
  },

  async startExposureSearch(consent) {
    const body = record(await request("/search/exposure/start", {
      method: "POST",
      body: JSON.stringify({ session_id: readSession(), consent }),
    }));
    return { status: string(body.status, "search status") };
  },

  async getExposureResults() {
    const sessionId = readSession();
    const body = record(await request(`/results/${encodeURIComponent(sessionId)}`));
    return Array.isArray(body.results) ? body.results.map(mapExposureFinding) : [];
  },

  async downloadWorkbook() {
    const sessionId = readSession();
    const response = await fetch(`${apiBase}/results/${encodeURIComponent(sessionId)}/workbook`);
    if (!response.ok) throw new Error(`Workbook download failed (${response.status}).`);
    return response.blob();
  },

  async discoverCandidates(authorizedScope) {
    if (!authorizedScope) throw new Error("Confirm that you are authorized to search these accounts.");
    const sessionId = readSession();
    const body = record(await request("/discovery/idcrawl", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, authorized_scope: authorizedScope }),
    }));
    const candidates = Array.isArray(body.candidates) ? body.candidates.map(mapCandidate) : [];
    return { candidates, lockedPlatformIds: stringArray(body.locked_platform_ids) };
  },

  async confirmCandidates(candidateIds, authorizedScopeConfirmed) {
    if (!authorizedScopeConfirmed) throw new Error("Confirm the authorized search scope before selecting accounts.");
    const body = record(await request("/candidates/confirm", {
      method: "POST",
      body: JSON.stringify({ session_id: readSession(), candidate_ids: candidateIds, authorized_scope_confirmed: authorizedScopeConfirmed }),
    }));
    const confirmation: StoredConfirmation = {
      urls: stringArray(body.confirmed_urls),
      handles: stringArray(body.confirmed_handles),
      allowedPlatformIds: stringArray(body.allowed_platform_ids),
    };
    window.sessionStorage.setItem(confirmationKey, JSON.stringify(confirmation));
    return {
      confirmedUrls: confirmation.urls,
      allowedPlatformIds: confirmation.allowedPlatformIds,
      ownershipStatus: string(body.ownership_status, "ownership status"),
    };
  },

  async searchPlatforms(allowedPlatformIds) {
    const confirmation = readStored<StoredConfirmation>(confirmationKey);
    if (!confirmation) throw new Error("Confirm a candidate account before running agents.");
    const body = record(await request("/search/platforms", {
      method: "POST",
      body: JSON.stringify({
        session_id: readSession(),
        allowed_platform_ids: allowedPlatformIds,
      }),
    }));
    return Array.isArray(body.runs) ? body.runs.map(mapAgentRun) : [];
  },

  async getPlatformRuns() {
    const sessionId = readSession();
    const body = record(await request(`/results/${encodeURIComponent(sessionId)}`));
    return Array.isArray(body.agent_runs) ? body.agent_runs.map(mapAgentRun) : [];
  },

  async getSearchDiagnostics(): Promise<SearchDiagnostics> {
    const body = record(await request(`/results/${encodeURIComponent(readSession())}`));
    const status = body.search_status;
    return {
      status: status === "complete" || status === "failed" || status === "running" ? status : "not_started",
      error: typeof body.search_error === "string" ? body.search_error : undefined,
      queries: Array.isArray(body.search_queries) ? body.search_queries.map((value) => {
        const query = record(value);
        return {
          type: typeof query.type === "string" ? query.type : "unknown",
          state: typeof query.state === "string" ? query.state : "unknown",
          resultCount: typeof query.result_count === "number" ? query.result_count : undefined,
          message: typeof query.message === "string" ? query.message : "",
        };
      }) : [],
    };
  },

  async searchDorks() {
    const identity = readStored<StoredIdentity>(identityKey);
    if (!identity) throw new Error("Verify your identity before running searches.");
    const identifiers = [identity.name, identity.email].filter(Boolean);
    const querySet = identifiers.map((value) => `"${value}"`);
    const body = record(await request("/search/dorks", {
      method: "POST",
      body: JSON.stringify({ identifiers, query_set: querySet }),
    }));
    const results = Array.isArray(body.results) ? body.results : [];
    return results.map((value): SearchSource => {
      const item = record(value);
      return {
        source: "Google Dork",
        query: typeof item.query === "string" ? item.query : "",
        state: "complete",
        rawRecords: Array.isArray(item.matches) ? item.matches.length : 0,
      };
    });
  },

  async getResults(sessionId) {
    const body = record(await request(`/results/${encodeURIComponent(sessionId)}`));
    return {
      results: Array.isArray(body.results) ? body.results : [],
      sources: stringArray(body.sources),
    };
  },

  async deleteSession(sessionId) {
    const body = record(await request(`/session/${encodeURIComponent(sessionId)}`, { method: "DELETE" }));
    window.sessionStorage.removeItem(sessionKey);
    window.sessionStorage.removeItem(identityKey);
    window.sessionStorage.removeItem(confirmationKey);
    return { cleared: body.cleared === true };
  },
};