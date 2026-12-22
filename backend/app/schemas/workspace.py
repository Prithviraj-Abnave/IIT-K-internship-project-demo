from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    database: str
    environment: str
    demo_auth_enabled: bool


class DemoUserOut(BaseModel):
    id: str
    email: str
    full_name: str
    firm_id: str
    firm_name: str
    firm_role: str
    demo_password_label: str


class FirmMembershipOut(BaseModel):
    user_id: str
    full_name: str
    email: str
    role: str


class ClientOut(BaseModel):
    id: str
    firm_id: str
    name: str


class InvitationOut(BaseModel):
    id: str
    firm_id: str
    case_id: Optional[str]
    email: str
    full_name: str
    role: str
    token: str
    expires_at: datetime
    accepted_at: Optional[datetime]
    status: str


class CaseSummaryOut(BaseModel):
    id: str
    firm_id: str
    firm_name: str
    client_id: str
    client_name: str
    title: str
    status: str
    is_restricted: bool
    user_role: str
    context_instruction: Optional[str] = None


class FirmOut(BaseModel):
    id: str
    name: str
    city: Optional[str]
    members: list[FirmMembershipOut]
    cases: list[CaseSummaryOut]
    clients: list[ClientOut] = Field(default_factory=list)
    invitations: list[InvitationOut] = Field(default_factory=list)


class CurrentIdentityOut(BaseModel):
    user: DemoUserOut
    accessible_cases: list[CaseSummaryOut]
    auth_mode_notice: str


class FolderOut(BaseModel):
    id: str
    case_id: str
    parent_folder_id: Optional[str]
    name: str


class DocumentVersionOut(BaseModel):
    id: str
    version_number: int
    source_path: str
    sha256: str
    status: str
    is_encrypted: bool = False
    is_archived: bool = False
    created_at: datetime


class DocumentOut(BaseModel):
    id: str
    case_id: str
    folder_id: Optional[str]
    source_id: str
    title: str
    file_name: str
    mime_type: str
    current_version_number: int
    versions: list[DocumentVersionOut]


class BranchOut(BaseModel):
    id: str
    case_id: str
    document_id: Optional[str] = None
    name: str
    is_default: bool
    head_revision_id: Optional[str]


class ReviewRequestOut(BaseModel):
    id: str
    case_id: str
    title: str
    status: str
    source_branch_id: str
    target_branch_id: str


class ActivityEventOut(BaseModel):
    id: int
    case_id: Optional[str]
    actor_user_id: Optional[str]
    event_type: str
    summary: str
    created_at: datetime


class CaseMemberOut(BaseModel):
    user_id: str
    full_name: str
    email: str
    role: str
    invitation_status: str


class CaseDetailOut(BaseModel):
    case: CaseSummaryOut
    members: list[CaseMemberOut]
    folders: list[FolderOut]
    documents: list[DocumentOut]
    branches: list[BranchOut]
    review_requests: list[ReviewRequestOut]
    recent_activity: list[ActivityEventOut]


# --- Firm & Case Mutation Schemas ---


class InvitationCreateIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    full_name: str = Field(min_length=1, max_length=255)
    role: Literal["partner", "editor", "invited_reviewer"] = "invited_reviewer"
    case_id: Optional[str] = None
    expires_in_hours: int = Field(default=48, ge=-24, le=720)


class CaseCreateIn(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    client_name: Optional[str] = None
    client_id: Optional[str] = None
    is_restricted: bool = False


class RoleUpdateIn(BaseModel):
    role: Literal["partner", "editor", "invited_reviewer"]


class CaseMemberUpsertIn(BaseModel):
    user_id: str
    role: Literal["partner", "editor", "invited_reviewer"] = "editor"
    invitation_status: Literal["accepted", "revoked"] = "accepted"


# --- Document & Folder Mutation Schemas ---


class AuthLoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=255)


class AuthSessionOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: DemoUserOut
    accessible_cases: list[CaseSummaryOut]


class SearchResultItemOut(BaseModel):
    result_type: Literal["case", "document", "clause"]
    case_id: str
    case_title: str
    document_id: Optional[str] = None
    title: str
    snippet: str
    link: str


class SearchResultsOut(BaseModel):
    query: str
    case_id: Optional[str] = None
    results: list[SearchResultItemOut]


class FolderCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    parent_folder_id: Optional[str] = None


class FolderUpdateIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    parent_folder_id: Optional[str] = None


class DocumentUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    file_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    folder_id: Optional[str] = None


class DocumentPreviewOut(BaseModel):
    document_id: str
    title: str
    file_name: str
    mime_type: str
    version_number: int
    paragraphs: list[str]


# --- Editor, Clauses, Comments & Revisions ---


class ClauseBlock(BaseModel):
    style: str = "paragraph"
    text: str
    runs: list[dict] = Field(default_factory=list)


class ClauseItem(BaseModel):
    id: str
    heading: str
    text: str
    source_ref: Optional[str] = None
    style: Optional[str] = None
    runs: list[dict] = Field(default_factory=list)
    blocks: list[ClauseBlock] = Field(default_factory=list)


class FactSourceLink(BaseModel):
    document_id: str
    version_number: int
    label: str
    sentence: str
    is_older_version: bool = False
    source_unavailable: bool = False


class FactReviewItem(BaseModel):
    detail_key: str = ""
    detail: str
    value_found: str
    source: str
    status: str
    correction_value: Optional[str] = None
    correction_note: Optional[str] = None
    corrected_by_name: Optional[str] = None
    is_partner_approved: bool = False
    source_links: list[FactSourceLink] = Field(default_factory=list)


class FactCorrectionIn(BaseModel):
    document_id: str
    detail_key: Literal["effective_date", "liability_cap", "notice_period"]
    correction_value: Optional[str] = None
    correction_note: Optional[str] = None


class CommentOut(BaseModel):
    id: str
    case_id: str
    document_id: str
    branch_id: Optional[str] = None
    revision_id: Optional[str]
    author_user_id: Optional[str]
    author_name: str
    paragraph_id: Optional[str] = None
    anchor_location: str
    quoted_text: Optional[str] = None
    anchor_status: str = "resolved"
    body: str
    status: str
    created_at: datetime


class CommentCreateIn(BaseModel):
    anchor_location: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1, max_length=4000)
    branch_id: Optional[str] = None
    revision_id: Optional[str] = None
    paragraph_id: Optional[str] = None
    quoted_text: Optional[str] = None


class CommentUpdateIn(BaseModel):
    status: Literal["open", "resolved"]


class EditorStateOut(BaseModel):
    case_id: str
    document_id: str
    document_title: str
    branch_id: str
    branch_name: str
    head_revision_id: Optional[str]
    clauses: list[ClauseItem]
    facts: list[FactReviewItem]
    comments: list[CommentOut]
    branches: list[BranchOut]
    can_edit: bool
    can_comment: bool


class RevisionCreateIn(BaseModel):
    branch_id: str
    base_revision_id: Optional[str] = None
    summary: str = Field(min_length=1, max_length=512)
    clauses: list[ClauseItem]
    request_id: Optional[str] = None


class RevisionOut(BaseModel):
    id: str
    revision_uid: str
    branch_id: str
    parent_revision_id: Optional[str]
    base_revision_id: Optional[str]
    author_user_id: Optional[str]
    author_name: str
    summary: str
    request_id: Optional[str]
    clauses: list[ClauseItem]
    created_at: datetime


class BranchCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    base_revision_id: Optional[str] = None
    document_id: Optional[str] = None


class ReviewApprovalOut(BaseModel):
    id: int
    approver_user_id: str
    approver_name: str
    approved_revision_id: Optional[str]
    target_revision_id: Optional[str] = None
    merged_content_hash: Optional[str] = None
    decision: str
    note: Optional[str]
    is_stale: bool
    created_at: datetime


class ReviewRequestDetailOut(BaseModel):
    id: str
    case_id: str
    title: str
    status: str
    source_branch_id: str
    source_branch_name: str
    target_branch_id: str
    target_branch_name: str
    base_revision_id: Optional[str]
    head_revision_id: Optional[str]
    requested_by_user_id: Optional[str]
    requested_by_name: str
    is_head_approved: bool
    approvals: list[ReviewApprovalOut]
    created_at: datetime


class ReviewRequestCreateIn(BaseModel):
    source_branch_id: str
    target_branch_id: Optional[str] = None
    title: str = Field(min_length=2, max_length=255)


class ReviewDecisionIn(BaseModel):
    decision: Literal["Approved", "Changes Requested"]
    note: Optional[str] = None
    approved_revision_id: Optional[str] = None
    target_revision_id: Optional[str] = None
    merged_content_hash: Optional[str] = None
    resolutions: Optional[dict[str, str]] = None
    request_id: Optional[str] = None


class ClauseDiffItem(BaseModel):
    clause_id: str
    heading: str
    change_type: Literal["unchanged", "added", "modified", "deleted", "moved", "conflict"]
    base_text: Optional[str]
    source_text: Optional[str]
    target_text: Optional[str]
    has_conflict: bool
    merged_text: Optional[str]
    open_comments: list[dict] = Field(default_factory=list)


class BranchDiffOut(BaseModel):
    source_branch_id: str
    source_branch_name: str
    target_branch_id: str
    target_branch_name: str
    base_revision_id: Optional[str]
    source_head_revision_id: Optional[str]
    target_head_revision_id: Optional[str]
    merged_content_hash: str = ""
    has_conflicts: bool
    is_approved_for_head: bool
    error_reason: Optional[str] = None
    diffs: list[ClauseDiffItem]


class MergeBranchIn(BaseModel):
    resolutions: Optional[dict[str, str]] = None
    reasons: Optional[dict[str, str]] = None
    target_branch_id: Optional[str] = None
    request_id: Optional[str] = None
    simulate_crash_before_commit: bool = False


class MergeResultOut(BaseModel):
    merged: bool
    merge_revision_id: Optional[str] = None
    conflicts: list[ClauseDiffItem] = Field(default_factory=list)
    message: str


class CaseRevisionsStateOut(BaseModel):
    case_id: str
    branches: list[BranchOut]
    revisions: list[RevisionOut]
    review_requests: list[ReviewRequestDetailOut]
    user_role: str


# --- AI Rewrite Schemas ---


class AISuggestionOut(BaseModel):
    id: str
    ai_request_id: str
    proposed_text: str
    resolution_status: str
    applied_revision_id: Optional[str]


class CaseContextOut(BaseModel):
    id: str
    case_id: str
    title: str
    instruction_text: str
    source_document_id: Optional[str] = None
    source_ref: Optional[str] = None
    is_active: bool
    created_by_user_id: Optional[str] = None
    created_at: datetime


class CaseContextCreateIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    instruction_text: str = Field(min_length=1, max_length=4000)
    source_document_id: Optional[str] = None
    source_ref: Optional[str] = None


class CaseContextUpdateItemIn(BaseModel):
    title: Optional[str] = None
    instruction_text: Optional[str] = None
    source_ref: Optional[str] = None
    is_active: Optional[bool] = None


class AIRequestOut(BaseModel):
    id: str
    request_id: str
    attempt_number: int
    case_id: str
    document_id: Optional[str]
    branch_id: Optional[str]
    base_revision_id: Optional[str]
    requested_by_user_id: Optional[str]
    instruction: str
    selection_text: str
    status: str
    progress: int = 100
    target_service: str = "local-demo"
    clause_id: Optional[str] = None
    error_message: Optional[str] = None
    feedback: Optional[str] = None
    is_stale: bool
    context_changed: bool
    suggestions: list[AISuggestionOut]
    created_at: datetime


class AIStateOut(BaseModel):
    case_id: str
    context_instruction: Optional[str]
    contexts: list[CaseContextOut] = Field(default_factory=list)
    allowed_services: list[str] = Field(default_factory=lambda: ["local-demo"])
    current_branch_id: Optional[str]
    current_head_revision_id: Optional[str]
    requests: list[AIRequestOut]


class AIRequestCreateIn(BaseModel):
    case_id: str
    document_id: Optional[str] = None
    branch_id: Optional[str] = None
    base_revision_id: Optional[str] = None
    instruction: str = Field(min_length=2, max_length=2000)
    selection_text: str = Field(min_length=2, max_length=4000)
    clause_id: Optional[str] = None
    target_service: str = "local-demo"
    simulate_mode: Literal["normal", "delay", "fail"] = "normal"


class AIActionIn(BaseModel):
    action: Literal["accept", "reject", "cancel", "retry", "undo", "deliver", "feedback"]
    clause_id: Optional[str] = None
    proposed_text: Optional[str] = None
    feedback: Optional[str] = None
    attempt_number: Optional[int] = None


class CaseContextUpdateIn(BaseModel):
    context_instruction: Optional[str] = None


# --- Collaboration & Offline Recovery ---


class PresenceMemberOut(BaseModel):
    user_id: str
    full_name: str
    role: str
    status: str
    last_seen: datetime
    active_document_id: Optional[str] = None


class RecoveryResolveIn(BaseModel):
    branch_id: str
    base_revision_id: Optional[str] = None
    resolution: Literal["keep_local", "accept_server", "create_recovery_branch", "smart_merge"]
    local_clauses: list[ClauseItem] = Field(default_factory=list)
    resolutions: Optional[dict[str, str]] = None
    summary: Optional[str] = None
    recovery_branch_name: Optional[str] = None


class RestoreRevisionIn(BaseModel):
    branch_id: str
    summary: Optional[str] = None
