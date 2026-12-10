export type Candidate = {
  id: string;
  platform: string;
  profile: string;
  imageUrl?: string;
  avatarDataUrl?: string;
  facebookVerified: boolean;
  displayName?: string;
  headline?: string;
  confidence: number;
  status: "needs_confirmation" | "confirmed";
};

export type SearchSource = {
  source: string;
  query: string;
  state: "running" | "complete" | "locked";
  rawRecords: number;
};

export type FacebookPreview = {
  url: string;
  kind: string;
  title: string;
  snippet: string;
  nameInPreview: boolean;
  tagged: boolean;
  groupOrPageName?: string;
};

export type LinkedInInteraction = {
  ownerName?: string;
  ownerUrl?: string;
  postUrl?: string;
  postCaption?: string;
  commentary?: string;
};

export type LinkedInPostComment = {
  commenterName?: string;
  text?: string;
  date?: string;
  postUrl?: string;
  commentUrl?: string;
};

export type PlatformAgentRun = {
  source: string;
  platform: string;
  state: "complete" | "partial" | "missing_config" | "failed" | "rejected" | "unsupported";
  message?: string;
  profile?: string;
  recordCount?: number;
  imageCount?: number;
  instagramPosts?: { url: string; caption?: string; date?: string; kind?: string }[];
  records?: unknown[];
  profileData?: Record<string, unknown>;
  outputFile?: string;
  facebookProfileAccess?: "locked" | "private" | "unavailable" | "blocked";
  facebookPreviews?: FacebookPreview[];
  facebookSearch?: { pagesSearched?: number; resultsSeen?: number; state?: string; message?: string };
  linkedinInteractions?: LinkedInInteraction[];
  linkedinPostComments?: LinkedInPostComment[];
};

export type WorkflowProgress = {
  phase: string;
  active: boolean;
  message: string;
  percentage: number;
  agents: { name: string; state: string; message: string; percentage: number }[];
};

export type SearchDiagnostics = {
  status: "complete" | "failed" | "running" | "stopped" | "not_started";
  error?: string;
  queries: { type: string; state: string; resultCount?: number; message: string }[];
};

export type ScanPageState = "start" | "profiles" | "collecting" | "ready";

export type ResultsPageData = {
  state: ScanPageState;
  findings: ExposureFinding[];
  agentRuns: PlatformAgentRun[];
  diagnostics: SearchDiagnostics;
};

export type ExposureFinding = {
  searched: string;
  searchedType: "name" | "email" | "phone";
  category: string;
  domain: string;
  exactMatch: boolean;
  title: string;
  url: string;
  snippet: string;
};

export type CurrentUser = {
  name: string;
  email: string;
  phone?: string;
};

export type IdentityInput = {
  name: string;
  email: string;
  phone?: string;
  useTestEmail?: boolean;
};

export type ApiClient = {
  verifyIdentity(input: IdentityInput): Promise<{ verificationStatus: string; sessionId: string }>;
  getWorkflowProgress(): Promise<WorkflowProgress>;
  stopSelfCheck(): Promise<boolean>;
  startExposureSearch(consent: boolean): Promise<{ status: string }>;
  searchExposure(consent: boolean): Promise<ExposureFinding[]>;
  getResultsPage(): Promise<ResultsPageData>;
  downloadWorkbook(): Promise<Blob>;
  downloadResultsJson(): Promise<Blob>;
  downloadInstagramImages(): Promise<Blob>;
  discoverCandidates(authorizedScope: boolean, retry?: boolean): Promise<{
    candidates: Candidate[];
    lockedPlatformIds: string[];
    scraperPlatformIds: string[];
    incomplete: boolean;
    facebookVerificationRequired: boolean;
    localTesting: boolean;
  }>;
  startFacebookVerification(candidateId: string): Promise<string>;
  facebookVerificationStatus(candidateId: string): Promise<{ status: string; message: string }>;
  confirmCandidates(candidateIds: string[], authorizedScopeConfirmed: boolean, skipFacebookForTesting?: boolean): Promise<{ confirmedUrls: string[]; allowedPlatformIds: string[]; ownershipStatus: string }>;
  searchPlatforms(allowedPlatformIds: string[]): Promise<PlatformAgentRun[]>;
  searchDorks(): Promise<SearchSource[]>;
  getResults(sessionId: string): Promise<{ results: unknown[]; sources: string[] }>;
  deleteSession(sessionId: string): Promise<{ cleared: boolean }>;
};
