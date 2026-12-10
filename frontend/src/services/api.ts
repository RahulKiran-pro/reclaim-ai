import type {
  Claim,
  DashboardData,
  DemoSeedResponse,
  DetectiveChatResponse,
  EvidenceAnalysisResult,
  Investigation,
  MatchItem,
  MediaUploadResponse,
  NotificationItem,
  Paginated,
  PublicReport,
  ReportCreatePayload,
  ReportStatus,
  ReportType,
  SessionInfo,
} from "@/types/api";

export class ApiError extends Error {
  status: number;
  code: string;
  requestId?: string;

  constructor(message: string, status: number, code = "api_error", requestId?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

let inMemoryCsrfToken = "";

export function setCsrfToken(token: string): void {
  inMemoryCsrfToken = token;
}

function getCookie(name: string): string {
  if (typeof document === "undefined") return "";
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match?.[1] ? decodeURIComponent(match[1]) : "";
}

function resolveCsrfToken(): string {
  return inMemoryCsrfToken || getCookie("reclaim_csrf");
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;

  if (!isFormData && init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = resolveCsrfToken();
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const res = await fetch(path, {
    ...init,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    let code = "http_error";
    let requestId: string | undefined;
    try {
      const errBody = (await res.json()) as {
        message?: string;
        error?: string;
        request_id?: string;
      };
      if (errBody.message) message = errBody.message;
      if (errBody.error) code = errBody.error;
      if (errBody.request_id) requestId = errBody.request_id;
    } catch {
      // keep fallback HTTP error message
    }
    throw new ApiError(message, res.status, code, requestId);
  }

  return (await res.json()) as T;
}

export const api = {
  initSession: async (): Promise<SessionInfo> => {
    const data = await request<SessionInfo>("/api/v1/session", { method: "POST" });
    setCsrfToken(data.csrf_token);
    return data;
  },

  getSession: (): Promise<SessionInfo> => request<SessionInfo>("/api/v1/session"),

  deleteSessionData: (): Promise<{ deleted: boolean; counts: Record<string, number> }> =>
    request("/api/v1/session/data", { method: "DELETE" }),

  getDashboard: (): Promise<DashboardData> => request<DashboardData>("/api/v1/dashboard"),

  seedDemo: (): Promise<DemoSeedResponse> =>
    request<DemoSeedResponse>("/api/v1/demo", { method: "POST" }),

  uploadMedia: (file: File): Promise<MediaUploadResponse> => {
    const form = new FormData();
    form.append("file", file);
    return request<MediaUploadResponse>("/api/v1/media", { method: "POST", body: form });
  },

  analyzeEvidence: (params: {
    title: string;
    description: string;
    categoryHint?: string;
    mediaIds?: string[];
  }): Promise<EvidenceAnalysisResult> => {
    const form = new FormData();
    form.append("title", params.title);
    form.append("description", params.description);
    if (params.categoryHint) form.append("category_hint", params.categoryHint);
    if (params.mediaIds?.length) form.append("media_ids", params.mediaIds.join(","));
    return request<EvidenceAnalysisResult>("/api/v1/analysis", { method: "POST", body: form });
  },

  listReports: (params?: {
    report_type?: ReportType;
    category?: string;
    status?: ReportStatus;
    mine_only?: boolean;
    limit?: number;
    offset?: number;
  }): Promise<Paginated<PublicReport>> => {
    const qs = new URLSearchParams();
    if (params?.report_type) qs.set("report_type", params.report_type);
    if (params?.category) qs.set("category", params.category);
    if (params?.status) qs.set("status", params.status);
    if (params?.mine_only !== undefined) qs.set("mine_only", String(params.mine_only));
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.offset) qs.set("offset", String(params.offset));
    const q = qs.toString();
    return request<Paginated<PublicReport>>(`/api/v1/reports${q ? `?${q}` : ""}`);
  },

  createReport: (
    payload: ReportCreatePayload,
  ): Promise<{ report: PublicReport; investigation: Investigation | null }> =>
    request("/api/v1/reports", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  closeReport: (id: string): Promise<PublicReport> =>
    request(`/api/v1/reports/${id}/close`, { method: "PATCH" }),

  deleteReport: (id: string): Promise<{ deleted: boolean }> =>
    request(`/api/v1/reports/${id}`, { method: "DELETE" }),

  listInvestigations: (): Promise<Paginated<Investigation>> =>
    request<Paginated<Investigation>>("/api/v1/investigations"),

  runInvestigation: (reportId: string): Promise<Investigation> =>
    request<Investigation>("/api/v1/investigations", {
      method: "POST",
      body: JSON.stringify({ report_id: reportId }),
    }),

  getInvestigation: (id: string): Promise<Investigation> =>
    request<Investigation>(`/api/v1/investigations/${id}`),

  listMatches: (params?: { report_id?: string; min_score?: number }): Promise<Paginated<MatchItem>> => {
    const qs = new URLSearchParams();
    if (params?.report_id) qs.set("report_id", params.report_id);
    if (params?.min_score !== undefined) qs.set("min_score", String(params.min_score));
    const q = qs.toString();
    return request<Paginated<MatchItem>>(`/api/v1/matches${q ? `?${q}` : ""}`);
  },

  getMatch: (id: string): Promise<MatchItem> => request<MatchItem>(`/api/v1/matches/${id}`),

  listClaims: (): Promise<Paginated<Claim>> => request<Paginated<Claim>>("/api/v1/claims"),

  submitClaim: (payload: {
    match_id: string;
    claimant_note: string;
    answers: Array<{ question_id: string; answer: string }>;
  }): Promise<Claim> =>
    request<Claim>("/api/v1/claims", { method: "POST", body: JSON.stringify(payload) }),

  retryClaimVerification: (
    claimId: string,
    answers: Array<{ question_id: string; answer: string }>,
  ): Promise<Claim> =>
    request<Claim>(`/api/v1/claims/${claimId}/verify`, {
      method: "POST",
      body: JSON.stringify({ answers }),
    }),

  reviewClaim: (
    claimId: string,
    decision: "approve" | "reject",
    review_note: string,
  ): Promise<Claim> =>
    request<Claim>(`/api/v1/claims/${claimId}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, review_note }),
    }),

  confirmRecovery: (claimId: string, handoff_note: string): Promise<Claim> =>
    request<Claim>(`/api/v1/claims/${claimId}/recover`, {
      method: "POST",
      body: JSON.stringify({ handoff_note }),
    }),

  listNotifications: (): Promise<Paginated<NotificationItem> & { unread_count: number }> =>
    request("/api/v1/notifications"),

  markNotificationRead: (id: string): Promise<NotificationItem> =>
    request(`/api/v1/notifications/${id}/read`, { method: "POST" }),

  chatDetective: (payload: {
    message: string;
    report_id?: string;
    match_id?: string;
  }): Promise<DetectiveChatResponse> =>
    request<DetectiveChatResponse>("/api/v1/detective/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
