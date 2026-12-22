import { API_BASE_URL } from "@/lib/config/env";
import type {
  AIRequestItem,
  AIState,
  AuthSession,
  BranchDiff,
  BranchItem,
  CaseContextItem,
  CaseDetail,
  CaseMember,
  CaseRevisionsState,
  CaseSummary,
  ClauseItem,
  CommentItem,
  CurrentIdentity,
  DemoUser,
  DocumentItem,
  DocumentPreview,
  EditorState,
  FactReviewItem,
  Firm,
  FirmMembership,
  Folder,
  InvitationItem,
  MergeResult,
  PresenceMember,
  ReviewRequestDetail,
  RevisionItem,
  SearchResults,
} from "@/lib/types/workspace";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function apiFetch<T>(
  path: string,
  demoUserId?: string,
  options: RequestInit = {}
): Promise<T> {
  const headers: Record<string, string> = {};
  if (!(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  if (demoUserId) {
    headers["X-Demo-User-Id"] = demoUserId;
  }
  if (typeof window !== "undefined") {
    const token = window.localStorage.getItem("vaidh_auth_token");
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      ...headers,
      ...(options.headers as Record<string, string> | undefined),
    },
    cache: "no-store",
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.error?.message) {
        message = data.error.message;
      } else if (data?.detail) {
        message = String(data.detail);
      }
    } catch {
      // ignore non-JSON body
    }
    throw new ApiError(res.status, message);
  }

  return res.json() as Promise<T>;
}

async function apiDownload(path: string, demoUserId: string, fallbackName: string): Promise<void> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "X-Demo-User-Id": demoUserId },
    cache: "no-store",
  });
  if (!res.ok) {
    let message = `Download failed (${res.status})`;
    try {
      const data = await res.json();
      message = data?.error?.message ?? data?.detail ?? message;
    } catch {
      // ignore
    }
    throw new ApiError(res.status, message);
  }
  const blob = await res.blob();
  const disp = res.headers.get("Content-Disposition") ?? "";
  const match = /filename="([^"]+)"/.exec(disp);
  const filename = match ? match[1] : fallbackName;

  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function getCaseWebSocketUrl(
  caseId: string,
  userId: string,
  documentId?: string,
  branchId?: string
): string {
  const base = API_BASE_URL.replace(/^http/, "ws");
  const qs = new URLSearchParams({ user_id: userId });
  if (documentId) qs.set("document_id", documentId);
  if (branchId) qs.set("branch_id", branchId);
  if (typeof window !== "undefined") {
    const token = window.localStorage.getItem("vaidh_auth_token");
    if (token) qs.set("token", token);
  }
  return `${base}/api/v1/ws/cases/${encodeURIComponent(caseId)}?${qs.toString()}`;
}

export function getDocumentInlineFileUrl(
  documentId: string,
  userId: string,
  versionNumber?: number
): string {
  const qs = new URLSearchParams({ demo_user_id: userId });
  if (versionNumber !== undefined) qs.set("version_number", String(versionNumber));
  return `${API_BASE_URL}/api/v1/documents/${encodeURIComponent(documentId)}/file?${qs.toString()}`;
}

export const workspaceApi = {
  getHealth: () =>
    apiFetch<{ status: string; database: string; environment: string }>("/api/v1/health"),
  login: (email: string, password: string) =>
    apiFetch<AuthSession>("/api/v1/auth/login", undefined, {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  logout: () =>
    apiFetch<{ status: string }>("/api/v1/auth/logout", undefined, {
      method: "POST",
    }),
  listDemoUsers: () => apiFetch<DemoUser[]>("/api/v1/demo/users"),
  getMe: (userId: string) => apiFetch<CurrentIdentity>("/api/v1/me", userId),

  // Firms, Invitations & Cases
  listFirms: (userId: string) => apiFetch<Firm[]>("/api/v1/firms", userId),
  createInvitation: (
    userId: string,
    firmId: string,
    payload: {
      email: string;
      full_name: string;
      role: string;
      case_id?: string | null;
      expires_in_hours?: number;
    }
  ) =>
    apiFetch<InvitationItem>(`/api/v1/firms/${encodeURIComponent(firmId)}/invitations`, userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  acceptInvitation: (token: string) =>
    apiFetch<DemoUser>(`/api/v1/invitations/${encodeURIComponent(token)}/accept`, undefined, {
      method: "POST",
    }),
  createCase: (
    userId: string,
    firmId: string,
    payload: { title: string; client_id?: string; client_name?: string; is_restricted: boolean }
  ) =>
    apiFetch<CaseSummary>(`/api/v1/firms/${encodeURIComponent(firmId)}/cases`, userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateFirmMemberRole: (userId: string, firmId: string, targetUserId: string, role: string) =>
    apiFetch<FirmMembership>(
      `/api/v1/firms/${encodeURIComponent(firmId)}/members/${encodeURIComponent(targetUserId)}`,
      userId,
      { method: "PATCH", body: JSON.stringify({ role }) }
    ),
  upsertCaseMember: (
    userId: string,
    caseId: string,
    payload: { user_id: string; role: string; invitation_status: "accepted" | "revoked" }
  ) =>
    apiFetch<CaseMember>(`/api/v1/cases/${encodeURIComponent(caseId)}/members`, userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Cases & Documents
  listCases: (userId: string) => apiFetch<CaseSummary[]>("/api/v1/cases", userId),
  getCaseDetail: (userId: string, caseId: string) =>
    apiFetch<CaseDetail>(`/api/v1/cases/${encodeURIComponent(caseId)}`, userId),
  searchWorkspace: (userId: string, query: string, caseId?: string) => {
    const qs = new URLSearchParams({ q: query });
    if (caseId) qs.set("case_id", caseId);
    return apiFetch<SearchResults>(`/api/v1/search?${qs.toString()}`, userId);
  },
  createFolder: (userId: string, caseId: string, name: string, parentFolderId?: string | null) =>
    apiFetch<Folder>(`/api/v1/cases/${encodeURIComponent(caseId)}/folders`, userId, {
      method: "POST",
      body: JSON.stringify({ name, parent_folder_id: parentFolderId ?? null }),
    }),
  updateFolder: (
    userId: string,
    folderId: string,
    payload: { name?: string; parent_folder_id?: string | null }
  ) =>
    apiFetch<Folder>(`/api/v1/folders/${encodeURIComponent(folderId)}`, userId, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  uploadDocument: (
    userId: string,
    caseId: string,
    file: File,
    title?: string,
    folderId?: string
  ) => {
    const formData = new FormData();
    formData.append("file", file);
    if (title) formData.append("title", title);
    if (folderId) formData.append("folder_id", folderId);
    return apiFetch<DocumentItem>(`/api/v1/cases/${encodeURIComponent(caseId)}/documents`, userId, {
      method: "POST",
      body: formData,
    });
  },
  previewDocument: (userId: string, documentId: string, versionNumber?: number) => {
    const qs = versionNumber !== undefined ? `?version_number=${versionNumber}` : "";
    return apiFetch<DocumentPreview>(
      `/api/v1/documents/${encodeURIComponent(documentId)}/preview${qs}`,
      userId
    );
  },
  activateReplacementVersion: (userId: string, documentId: string, versionNumber = 2) =>
    apiFetch<DocumentItem>(
      `/api/v1/documents/${encodeURIComponent(documentId)}/activate-replacement?version_number=${versionNumber}`,
      userId,
      { method: "POST" }
    ),
  downloadDocument: (userId: string, documentId: string, fallbackName: string) =>
    apiDownload(`/api/v1/documents/${encodeURIComponent(documentId)}/download`, userId, fallbackName),
  updateDocument: (
    userId: string,
    documentId: string,
    payload: { title?: string; file_name?: string; folder_id?: string | null }
  ) =>
    apiFetch<DocumentItem>(`/api/v1/documents/${encodeURIComponent(documentId)}`, userId, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  // Editor & Comments
  getEditorState: (userId: string, caseId: string, branchId?: string, documentId?: string) => {
    const qs = new URLSearchParams();
    if (branchId) qs.set("branch_id", branchId);
    if (documentId) qs.set("document_id", documentId);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<EditorState>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/editor${suffix}`,
      userId
    );
  },
  saveRevision: (
    userId: string,
    documentId: string,
    payload: {
      branch_id: string;
      base_revision_id?: string | null;
      summary: string;
      clauses: ClauseItem[];
      request_id?: string;
    }
  ) =>
    apiFetch<RevisionItem>(`/api/v1/documents/${encodeURIComponent(documentId)}/revisions`, userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  exportDocument: (userId: string, documentId: string, branchId?: string, fallbackName = "export.docx") => {
    const qs = branchId ? `?branch_id=${encodeURIComponent(branchId)}` : "";
    return apiDownload(
      `/api/v1/documents/${encodeURIComponent(documentId)}/export${qs}`,
      userId,
      fallbackName
    );
  },
  saveFactCorrection: (
    userId: string,
    caseId: string,
    payload: {
      document_id: string;
      detail_key: "effective_date" | "liability_cap" | "notice_period";
      correction_value?: string | null;
      correction_note?: string | null;
    }
  ) =>
    apiFetch<FactReviewItem[]>(`/api/v1/cases/${encodeURIComponent(caseId)}/facts`, userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  addComment: (
    userId: string,
    documentId: string,
    payload: {
      anchor_location: string;
      body: string;
      branch_id?: string | null;
      revision_id?: string | null;
      paragraph_id?: string | null;
      quoted_text?: string | null;
    }
  ) =>
    apiFetch<CommentItem>(`/api/v1/documents/${encodeURIComponent(documentId)}/comments`, userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateCommentStatus: (userId: string, commentId: string, status: "open" | "resolved") =>
    apiFetch<CommentItem>(`/api/v1/comments/${encodeURIComponent(commentId)}`, userId, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),

  // Revisions, Branches, Reviews & Merge
  getCaseRevisions: (userId: string, caseId: string) =>
    apiFetch<CaseRevisionsState>(`/api/v1/cases/${encodeURIComponent(caseId)}/revisions`, userId),
  createBranch: (
    userId: string,
    caseId: string,
    payload: { name: string; base_revision_id?: string | null; document_id?: string | null }
  ) =>
    apiFetch<BranchItem>(`/api/v1/cases/${encodeURIComponent(caseId)}/branches`, userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  restoreRevision: (
    userId: string,
    revisionId: string,
    payload: { branch_id: string; summary?: string }
  ) =>
    apiFetch<RevisionItem>(`/api/v1/revisions/${encodeURIComponent(revisionId)}/restore`, userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  createReviewRequest: (
    userId: string,
    caseId: string,
    payload: { source_branch_id: string; target_branch_id?: string | null; title: string }
  ) =>
    apiFetch<ReviewRequestDetail>(
      `/api/v1/cases/${encodeURIComponent(caseId)}/review-requests`,
      userId,
      { method: "POST", body: JSON.stringify(payload) }
    ),
  submitReviewDecision: (
    userId: string,
    reviewId: string,
    payload: {
      decision: "Approved" | "Changes Requested";
      note?: string;
      approved_revision_id?: string | null;
      target_revision_id?: string | null;
      merged_content_hash?: string | null;
      resolutions?: Record<string, string> | null;
      request_id?: string;
    }
  ) =>
    apiFetch<ReviewRequestDetail>(`/api/v1/reviews/${encodeURIComponent(reviewId)}/decision`, userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getBranchDiff: (userId: string, branchId: string, targetBranchId?: string) => {
    const qs = targetBranchId ? `?target_branch_id=${encodeURIComponent(targetBranchId)}` : "";
    return apiFetch<BranchDiff>(
      `/api/v1/branches/${encodeURIComponent(branchId)}/diff${qs}`,
      userId
    );
  },
  mergeBranch: (
    userId: string,
    branchId: string,
    resolutions?: Record<string, string>,
    reasons?: Record<string, string>,
    targetBranchId?: string,
    requestId?: string
  ) =>
    apiFetch<MergeResult>(`/api/v1/branches/${encodeURIComponent(branchId)}/merge`, userId, {
      method: "POST",
      body: JSON.stringify({
        resolutions: resolutions ?? null,
        reasons: reasons ?? null,
        target_branch_id: targetBranchId ?? null,
        request_id: requestId ?? null,
      }),
    }),

  // AI Suggestions
  getAIState: (userId: string, caseId: string) =>
    apiFetch<AIState>(`/api/v1/cases/${encodeURIComponent(caseId)}/ai`, userId),
  updateCaseContext: (userId: string, caseId: string, contextInstruction: string | null) =>
    apiFetch<CaseSummary>(`/api/v1/cases/${encodeURIComponent(caseId)}/context`, userId, {
      method: "PATCH",
      body: JSON.stringify({ context_instruction: contextInstruction }),
    }),
  createCaseContext: (
    userId: string,
    caseId: string,
    payload: {
      title: string;
      instruction_text: string;
      source_document_id?: string | null;
      source_ref?: string | null;
    }
  ) =>
    apiFetch<CaseContextItem>(`/api/v1/cases/${encodeURIComponent(caseId)}/contexts`, userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateCaseContextItem: (
    userId: string,
    contextId: string,
    payload: { title?: string; instruction_text?: string; source_ref?: string; is_active?: boolean }
  ) =>
    apiFetch<CaseContextItem>(`/api/v1/contexts/${encodeURIComponent(contextId)}`, userId, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  createAIRequest: (
    userId: string,
    payload: {
      case_id: string;
      document_id?: string | null;
      branch_id?: string | null;
      base_revision_id?: string | null;
      instruction: string;
      selection_text: string;
      clause_id?: string | null;
      target_service?: string;
      simulate_mode?: "normal" | "delay" | "fail";
    }
  ) =>
    apiFetch<AIRequestItem>("/api/v1/ai/rewrite", userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  handleAIAction: (
    userId: string,
    aiRequestId: string,
    action: "accept" | "reject" | "cancel" | "retry" | "undo" | "deliver" | "feedback",
    clauseId?: string,
    extra?: { proposed_text?: string; feedback?: string; attempt_number?: number }
  ) =>
    apiFetch<AIRequestItem>(`/api/v1/ai/${encodeURIComponent(aiRequestId)}/action`, userId, {
      method: "POST",
      body: JSON.stringify({
        action,
        clause_id: clauseId ?? null,
        ...(extra ?? {}),
      }),
    }),

  // Collaboration & Offline Recovery
  getCasePresence: (userId: string, caseId: string) =>
    apiFetch<PresenceMember[]>(`/api/v1/cases/${encodeURIComponent(caseId)}/presence`, userId),
  resolveRecovery: (
    userId: string,
    caseId: string,
    payload: {
      branch_id: string;
      base_revision_id?: string | null;
      resolution: "keep_local" | "accept_server" | "create_recovery_branch" | "smart_merge";
      local_clauses: ClauseItem[];
      resolutions?: Record<string, string>;
      summary?: string;
      recovery_branch_name?: string;
    }
  ) =>
    apiFetch<RevisionItem>(`/api/v1/cases/${encodeURIComponent(caseId)}/recovery/resolve`, userId, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
