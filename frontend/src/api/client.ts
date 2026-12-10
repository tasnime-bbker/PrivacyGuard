import type { ApiClient, Candidate, ExposureFinding, PlatformAgentRun, ScanPageState, SearchDiagnostics, SearchSource, WorkflowProgress } from "./types";
import { apiBaseForPage } from "../lib/api-base";

const apiBase = apiBaseForPage(process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api", "/api");
const sessionKey = "privacyGuardSession";
const identityKey = "privacyGuardIdentity";
const confirmationKey = "privacyGuardConfirmation";

export function clearStoredScan() {
  for (const key of [sessionKey, identityKey, confirmationKey]) window.sessionStorage.removeItem(key);
}

export class CheckStoppedError extends Error {}

class RequestError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
  }
}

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
    const error = body && typeof body === "object" ? (body as { error?: { code?: unknown; message?: unknown } }).error : undefined;
    if (error?.code === "CHECK_STOPPED") throw new CheckStoppedError("This self-check was stopped.");
    throw new RequestError(response.status, typeof error?.message === "string" ? error.message : `Request failed (${response.status}).`);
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
    avatarDataUrl: typeof item.avatar_data_url === "string" ? item.avatar_data_url : undefined,
    facebookVerified: item.facebook_verified === true,
    displayName: typeof item.display_name === "string" ? item.display_name : undefined,
    headline: typeof item.headline === "string" ? item.headline : undefined,
    confidence,
    status: item.status === "confirmed" ? "confirmed" : "needs_confirmation",
  };
}

function linkedinLink(value: unknown, prefixes: string[]): string | undefined {
  if (typeof value !== "string") return undefined;
  try {
    const url = new URL(value);
    const matches = prefixes.some((prefix) => url.pathname.startsWith(prefix) && url.pathname.length > prefix.length);
    if (url.protocol === "https:" && !url.username && !url.password && /(^|\.)linkedin\.com$/.test(url.hostname) && matches) return url.href;
  } catch {}
  return undefined;
}

function mapLinkedInInteractions(actors: unknown): PlatformAgentRun["linkedinInteractions"] {
  const asRecord = (value: unknown) =>
    value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : undefined;
  const interactions = Array.isArray(actors) ? actors.map(asRecord).find(
    (item) => item?.key === "interactions" || item?.label === "LinkedIn Interactions",
  ) : undefined;
  if (!Array.isArray(interactions?.records)) return undefined;

  return interactions.records.map(asRecord).filter((item) => item !== undefined).map((item) => {
    const post = asRecord(item.post);
    const author = asRecord(post?.author);
    const name = item.post_owner_name ?? author?.name;
    const postCaption = item.post_caption ?? post?.content;
    const postPaths = ["/posts/", "/feed/update/"];
    return {
      ownerName: typeof name === "string" ? name : undefined,
      ownerUrl: linkedinLink(item.post_owner_linkedin_url ?? author?.linkedinUrl, ["/in/", "/company/", "/school/", "/showcase/"]),
      postUrl: linkedinLink(item.post_linkedin_url ?? post?.linkedinUrl, postPaths) ?? linkedinLink(post?.shareLinkedinUrl, postPaths),
      postCaption: typeof postCaption === "string" ? postCaption : undefined,
      commentary: typeof item.commentary === "string" ? item.commentary : undefined,
    };
  });
}

function mapAgentRun(value: unknown): PlatformAgentRun {
  const item = record(value);
  const state = item.state;
  if (state !== "complete" && state !== "partial" && state !== "missing_config" && state !== "failed" && state !== "rejected" && state !== "unsupported") {
    throw new Error("The API returned an invalid platform-agent status.");
  }
  const facebookSearch = item.dork && typeof item.dork === "object" ? record(item.dork) : undefined;
  const previews = facebookSearch?.previews;
  const access = item.facebook_profile_access;
  return {
    source: string(item.source, "agent source"),
    platform: string(item.platform, "platform"),
    state,
    message: typeof item.message === "string" ? item.message : undefined,
    profile: typeof item.profile === "string" ? item.profile : undefined,
    recordCount: typeof item.record_count === "number" ? item.record_count : undefined,
    imageCount: typeof item.image_count === "number" ? item.image_count : undefined,
    records: Array.isArray(item.records) ? item.records : undefined,
    instagramPosts: item.source === "instagram" && Array.isArray(item.records) ? item.records.map((value) => {
      const post = record(value);
      return {
        url: string(post.url, "Instagram post URL"),
        caption: typeof post.caption === "string" ? post.caption : undefined,
        date: typeof post.date === "string" ? post.date : undefined,
        kind: typeof post.kind === "string" ? post.kind : undefined,
      };
    }) : undefined,
    profileData: item.profile_data && typeof item.profile_data === "object" && !Array.isArray(item.profile_data)
      ? item.profile_data as Record<string, unknown>
      : undefined,
    outputFile: typeof item.output_file === "string" ? item.output_file : undefined,
    facebookProfileAccess: access === "locked" || access === "private" || access === "unavailable" || access === "blocked" ? access : undefined,
    linkedinInteractions: mapLinkedInInteractions(item.actors),
    linkedinPostComments: Array.isArray(item.linkedin_post_comments) ? item.linkedin_post_comments.map((value) => {
      const comment = record(value);
      const postPaths = ["/posts/", "/feed/update/"];
      return {
        commenterName: typeof comment.commenter_name === "string" ? comment.commenter_name : undefined,
        text: typeof comment.comment_text === "string" ? comment.comment_text : undefined,
        date: typeof comment.comment_date === "string" ? comment.comment_date : undefined,
        postUrl: linkedinLink(comment.post_url, postPaths),
        commentUrl: linkedinLink(comment.comment_url, postPaths),
      };
    }) : undefined,
    facebookSearch: facebookSearch ? {
      pagesSearched: typeof facebookSearch.pages_searched === "number" ? facebookSearch.pages_searched : undefined,
      resultsSeen: typeof facebookSearch.results_seen === "number" ? facebookSearch.results_seen : undefined,
      state: typeof facebookSearch.state === "string" ? facebookSearch.state : undefined,
      message: typeof facebookSearch.message === "string" ? facebookSearch.message : undefined,
    } : undefined,
    facebookPreviews: Array.isArray(previews) ? previews.map((value) => {
      const preview = record(value);
      return {
        url: string(preview.url, "Facebook result URL"),
        kind: string(preview.kind, "Facebook result type"),
        title: string(preview.title, "Facebook result title"),
        snippet: string(preview.snippet, "Facebook result preview"),
        nameInPreview: preview.name_in_preview === true,
        tagged: preview.tag_in_preview === true,
        groupOrPageName: typeof preview.group_or_page_name === "string" ? preview.group_or_page_name : undefined,
      };
    }) : undefined,
  };
}

function mapWorkflowProgress(value: unknown): WorkflowProgress {
  const item = record(value);
  const agents = Array.isArray(item.agents) ? item.agents : [];
  return {
    phase: typeof item.phase === "string" ? item.phase : "starting",
    active: item.active === true,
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

function mapSearchDiagnostics(body: Record<string, unknown>): SearchDiagnostics {
  const status = body.search_status;
  return {
    status: status === "complete" || status === "failed" || status === "running" || status === "stopped" ? status : "not_started",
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
}

function mapScanState(value: unknown): ScanPageState {
  return value === "ready" || value === "profiles" || value === "collecting" ? value : "start";
}

async function readScanView(view: "page" | "state"): Promise<Record<string, unknown>> {
  const session = window.sessionStorage.getItem(sessionKey);
  if (!session) return { state: "start" };
  try {
    return record(await request(`/results/${encodeURIComponent(session)}?view=${view}`, { cache: "no-store" }));
  } catch (error) {
    if (error instanceof RequestError && error.status === 404) return { state: "start" };
    throw error;
  }
}

export async function getScanState(): Promise<ScanPageState> {
  return mapScanState((await readScanView("state")).state);
}

export const liveClient: ApiClient = {
  async verifyIdentity(input) {
    const { useTestEmail, ...identity } = input;
    const body = record(await request("/identity/verify", {
      method: "POST", body: JSON.stringify({ ...identity, use_test_email: useTestEmail }),
    }));
    const sessionId = string(body.session_id, "session id");
    window.sessionStorage.setItem(sessionKey, sessionId);
    window.sessionStorage.setItem(identityKey, JSON.stringify(identity));
    window.sessionStorage.removeItem(confirmationKey);
    return { verificationStatus: string(body.verification_status, "verification status"), sessionId };
  },

  async getWorkflowProgress() {
    const sessionId = readSession();
    return mapWorkflowProgress(await request(`/progress/${encodeURIComponent(sessionId)}`));
  },

  async stopSelfCheck() {
    const sessionId = readSession();
    const body = record(await request(`/session/${encodeURIComponent(sessionId)}/stop`, { method: "POST" }));
    return body.status === "stopped";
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

  async getResultsPage() {
    const body = await readScanView("page");
    const state = mapScanState(body.state);
    return {
      state,
      findings: state === "ready" && Array.isArray(body.results) ? body.results.map(mapExposureFinding) : [],
      agentRuns: state === "ready" && Array.isArray(body.agent_runs) ? body.agent_runs.map(mapAgentRun) : [],
      diagnostics: mapSearchDiagnostics(body),
    };
  },

  async downloadWorkbook() {
    const sessionId = readSession();
    const response = await fetch(`${apiBase}/results/${encodeURIComponent(sessionId)}/workbook`);
    if (!response.ok) throw new Error(`Workbook download failed (${response.status}).`);
    return response.blob();
  },

  async downloadResultsJson() {
    const sessionId = readSession();
    const response = await fetch(`${apiBase}/results/${encodeURIComponent(sessionId)}/json`);
    if (!response.ok) throw new Error(`JSON download failed (${response.status}).`);
    return response.blob();
  },

  async downloadInstagramImages() {
    const response = await fetch(`${apiBase}/results/${encodeURIComponent(readSession())}/instagram-images`);
    if (!response.ok) throw new Error("Instagram images could not be downloaded.");
    return response.blob();
  },

  async discoverCandidates(authorizedScope, retry = false) {
    if (!authorizedScope) throw new Error("Confirm that you are authorized to search these accounts.");
    const sessionId = readSession();
    const body = record(await request("/discovery/idcrawl", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, authorized_scope: authorizedScope, retry }),
    }));
    const candidates = Array.isArray(body.candidates) ? body.candidates.map(mapCandidate) : [];
    return {
      candidates,
      lockedPlatformIds: stringArray(body.locked_platform_ids),
      scraperPlatformIds: stringArray(body.scraper_platform_ids),
      incomplete: body.state === "partial",
      facebookVerificationRequired: body.facebook_verification_required === true,
      localTesting: body.local_testing === true,
    };
  },

  async startFacebookVerification(candidateId) {
    const body = record(await request("/candidates/facebook/start", {
      method: "POST", body: JSON.stringify({ session_id: readSession(), candidate_id: candidateId }),
    }));
    return string(body.authorization_url, "Facebook authorization URL");
  },

  async facebookVerificationStatus(candidateId) {
    const body = record(await request(
      "/session/" + encodeURIComponent(readSession()) + "/facebook-verification/" + encodeURIComponent(candidateId),
      { cache: "no-store" },
    ));
    return {
      status: string(body.status, "Facebook verification status"),
      message: typeof body.message === "string" ? body.message : "",
    };
  },

  async confirmCandidates(candidateIds, authorizedScopeConfirmed, skipFacebookForTesting = false) {
    if (!authorizedScopeConfirmed) throw new Error("Confirm the authorized search scope before selecting accounts.");
    const body = record(await request("/candidates/confirm", {
      method: "POST",
      body: JSON.stringify({
        session_id: readSession(),
        candidate_ids: candidateIds,
        authorized_scope_confirmed: authorizedScopeConfirmed,
        skip_facebook_verification_for_testing: skipFacebookForTesting,
      }),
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
