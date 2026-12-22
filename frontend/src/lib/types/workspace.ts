export interface DemoUser {
  id: string;
  email: string;
  full_name: string;
  firm_id: string;
  firm_name: string;
  firm_role: string;
  demo_password_label: string;
}

export interface CaseSummary {
  id: string;
  firm_id: string;
  firm_name: string;
  client_id: string;
  client_name: string;
  title: string;
  status: string;
  is_restricted: boolean;
  user_role: string;
  context_instruction?: string | null;
}

export interface CurrentIdentity {
  user: DemoUser;
  accessible_cases: CaseSummary[];
  auth_mode_notice: string;
}

export interface FirmMembership {
  user_id: string;
  full_name: string;
  email: string;
  role: string;
}

export interface ClientItem {
  id: string;
  firm_id: string;
  name: string;
}

export interface InvitationItem {
  id: string;
  firm_id: string;
  case_id: string | null;
  email: string;
  full_name: string;
  role: string;
  token: string;
  expires_at: string;
  accepted_at: string | null;
  status: string;
}

export interface Firm {
  id: string;
  name: string;
  city: string | null;
  members: FirmMembership[];
  cases: CaseSummary[];
  clients: ClientItem[];
  invitations: InvitationItem[];
}

export interface Folder {
  id: string;
  case_id: string;
  parent_folder_id: string | null;
  name: string;
}

export interface AuthSession {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: DemoUser;
  accessible_cases: CaseSummary[];
}

export interface SearchResultItem {
  result_type: "case" | "document" | "clause";
  case_id: string;
  case_title: string;
  document_id?: string | null;
  title: string;
  snippet: string;
  link: string;
}

export interface SearchResults {
  query: string;
  case_id?: string | null;
  results: SearchResultItem[];
}

export interface DocumentVersion {
  id: string;
  version_number: number;
  source_path: string;
  sha256: string;
  status: string;
  is_encrypted?: boolean;
  is_archived?: boolean;
  created_at: string;
}

export interface DocumentItem {
  id: string;
  case_id: string;
  folder_id: string | null;
  source_id: string;
  title: string;
  file_name: string;
  mime_type: string;
  current_version_number: number;
  versions: DocumentVersion[];
}

export interface DocumentPreview {
  document_id: string;
  title: string;
  file_name: string;
  mime_type: string;
  version_number: number;
  paragraphs: string[];
}

export interface BranchItem {
  id: string;
  case_id: string;
  document_id?: string | null;
  name: string;
  is_default: boolean;
  head_revision_id: string | null;
}

export interface ReviewRequestItem {
  id: string;
  case_id: string;
  title: string;
  status: string;
  source_branch_id: string;
  target_branch_id: string;
}

export interface ActivityEventItem {
  id: number;
  case_id: string | null;
  actor_user_id: string | null;
  event_type: string;
  summary: string;
  created_at: string;
}

export interface CaseMember {
  user_id: string;
  full_name: string;
  email: string;
  role: string;
  invitation_status: string;
}

export interface CaseDetail {
  case: CaseSummary;
  members: CaseMember[];
  folders: Folder[];
  documents: DocumentItem[];
  branches: BranchItem[];
  review_requests: ReviewRequestItem[];
  recent_activity: ActivityEventItem[];
}

export interface ClauseBlock {
  style: string;
  text: string;
  runs?: Array<{ text: string; bold?: boolean; italic?: boolean }>;
}

export interface ClauseItem {
  id: string;
  heading: string;
  text: string;
  source_ref?: string | null;
  style?: string | null;
  runs?: Array<{ text: string; bold?: boolean; italic?: boolean }>;
  blocks?: ClauseBlock[];
}

export interface FactSourceLink {
  document_id: string;
  version_number: number;
  label: string;
  sentence: string;
  is_older_version: boolean;
  source_unavailable: boolean;
}

export interface FactReviewItem {
  detail_key: string;
  detail: string;
  value_found: string;
  source: string;
  status: string;
  correction_value?: string | null;
  correction_note?: string | null;
  corrected_by_name?: string | null;
  is_partner_approved: boolean;
  source_links: FactSourceLink[];
}

export interface CommentItem {
  id: string;
  case_id: string;
  document_id: string;
  branch_id?: string | null;
  revision_id: string | null;
  author_user_id: string | null;
  author_name: string;
  paragraph_id?: string | null;
  anchor_location: string;
  quoted_text?: string | null;
  anchor_status: string;
  body: string;
  status: string;
  created_at: string;
}

export interface EditorState {
  case_id: string;
  document_id: string;
  document_title: string;
  branch_id: string;
  branch_name: string;
  head_revision_id: string | null;
  clauses: ClauseItem[];
  facts: FactReviewItem[];
  comments: CommentItem[];
  branches: BranchItem[];
  can_edit: boolean;
  can_comment: boolean;
}

export interface RevisionItem {
  id: string;
  revision_uid: string;
  branch_id: string;
  parent_revision_id: string | null;
  base_revision_id: string | null;
  author_user_id: string | null;
  author_name: string;
  summary: string;
  request_id: string | null;
  clauses: ClauseItem[];
  created_at: string;
}

export interface ReviewApprovalItem {
  id: number;
  approver_user_id: string;
  approver_name: string;
  approved_revision_id: string | null;
  target_revision_id?: string | null;
  merged_content_hash?: string | null;
  decision: string;
  note: string | null;
  is_stale: boolean;
  created_at: string;
}

export interface ReviewRequestDetail {
  id: string;
  case_id: string;
  title: string;
  status: string;
  source_branch_id: string;
  source_branch_name: string;
  target_branch_id: string;
  target_branch_name: string;
  base_revision_id: string | null;
  head_revision_id: string | null;
  requested_by_user_id: string | null;
  requested_by_name: string;
  is_head_approved: boolean;
  approvals: ReviewApprovalItem[];
  created_at: string;
}

export interface ClauseDiffItem {
  clause_id: string;
  heading: string;
  change_type: "unchanged" | "added" | "modified" | "deleted" | "moved" | "conflict";
  base_text: string | null;
  source_text: string | null;
  target_text: string | null;
  has_conflict: boolean;
  merged_text: string | null;
  open_comments?: Array<{ id: string; body: string; anchor_location: string }>;
}

export interface BranchDiff {
  source_branch_id: string;
  source_branch_name: string;
  target_branch_id: string;
  target_branch_name: string;
  base_revision_id: string | null;
  source_head_revision_id: string | null;
  target_head_revision_id: string | null;
  merged_content_hash?: string;
  has_conflicts: boolean;
  is_approved_for_head: boolean;
  error_reason?: string | null;
  diffs: ClauseDiffItem[];
}

export interface MergeResult {
  merged: boolean;
  merge_revision_id: string | null;
  conflicts: ClauseDiffItem[];
  message: string;
}

export interface CaseRevisionsState {
  case_id: string;
  branches: BranchItem[];
  revisions: RevisionItem[];
  review_requests: ReviewRequestDetail[];
  user_role: string;
}

export interface AISuggestionItem {
  id: string;
  ai_request_id: string;
  proposed_text: string;
  resolution_status: string;
  applied_revision_id: string | null;
}

export interface CaseContextItem {
  id: string;
  case_id: string;
  title: string;
  instruction_text: string;
  source_document_id?: string | null;
  source_ref?: string | null;
  is_active: boolean;
  created_by_user_id?: string | null;
  created_at: string;
}

export interface AIRequestItem {
  id: string;
  request_id: string;
  attempt_number: number;
  case_id: string;
  document_id: string | null;
  branch_id: string | null;
  base_revision_id: string | null;
  requested_by_user_id: string | null;
  instruction: string;
  selection_text: string;
  status: string;
  progress: number;
  target_service: string;
  clause_id?: string | null;
  error_message?: string | null;
  feedback?: string | null;
  is_stale: boolean;
  context_changed: boolean;
  suggestions: AISuggestionItem[];
  created_at: string;
}

export interface AIState {
  case_id: string;
  context_instruction: string | null;
  contexts: CaseContextItem[];
  allowed_services: string[];
  current_branch_id: string | null;
  current_head_revision_id: string | null;
  requests: AIRequestItem[];
}

export interface PresenceMember {
  user_id: string;
  full_name: string;
  role: string;
  status: string;
  last_seen: string;
  active_document_id: string | null;
}
