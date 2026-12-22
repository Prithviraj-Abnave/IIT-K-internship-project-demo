"""Full workspace features schema migration

Revision ID: 0003_full_workspace
Revises: 0002_content_and_invites
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_full_workspace"
down_revision: Union[str, Sequence[str], None] = "0002_content_and_invites"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Users: real password hash & session version
    op.add_column("users", sa.Column("password_hash", sa.String(256), nullable=True))
    op.add_column("users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="1"))

    # Document versions: encryption & archival flags
    op.add_column("document_versions", sa.Column("is_encrypted", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("document_versions", sa.Column("encryption_key_id", sa.String(64), nullable=True))
    op.add_column("document_versions", sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.text("false")))

    # Revisions: second parent for merge DAG, content hash, idempotent (branch_id, request_id)
    op.add_column(
        "revisions",
        sa.Column("second_parent_revision_id", sa.String(64), sa.ForeignKey("revisions.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("revisions", sa.Column("content_hash", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_branch_request_id", "revisions", ["branch_id", "request_id"])

    # Comments: branch scoping, stable paragraph_id, quoted_text, anchor_status
    op.add_column(
        "comments",
        sa.Column("branch_id", sa.String(64), sa.ForeignKey("branches.id", ondelete="CASCADE"), nullable=True),
    )
    op.add_column("comments", sa.Column("paragraph_id", sa.String(128), nullable=True))
    op.add_column("comments", sa.Column("quoted_text", sa.Text(), nullable=True))
    op.add_column("comments", sa.Column("anchor_status", sa.String(32), nullable=False, server_default="resolved"))

    # Review approvals: keep history (drop unique constraint), add target_revision_id, merged_content_hash, resolutions_json, request_id
    op.drop_constraint("uq_review_approver", "review_approvals", type_="unique")
    op.add_column(
        "review_approvals",
        sa.Column("target_revision_id", sa.String(64), sa.ForeignKey("revisions.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("review_approvals", sa.Column("merged_content_hash", sa.String(64), nullable=True))
    op.add_column("review_approvals", sa.Column("resolutions_json", sa.Text(), nullable=True))
    op.add_column("review_approvals", sa.Column("request_id", sa.String(64), nullable=True))

    # AI requests: async progress, service allowlist, context snapshot, clause_id, error/feedback
    op.add_column("ai_requests", sa.Column("progress", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("ai_requests", sa.Column("target_service", sa.String(64), nullable=False, server_default="local-demo"))
    op.add_column("ai_requests", sa.Column("context_snapshot_hash", sa.String(64), nullable=True))
    op.add_column("ai_requests", sa.Column("clause_id", sa.String(128), nullable=True))
    op.add_column("ai_requests", sa.Column("error_message", sa.Text(), nullable=True))
    op.add_column("ai_requests", sa.Column("feedback", sa.Text(), nullable=True))

    # New tables
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "fact_reviews",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("case_id", sa.String(64), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.String(64), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("detail_key", sa.String(64), nullable=False),
        sa.Column("correction_value", sa.Text(), nullable=True),
        sa.Column("correction_note", sa.Text(), nullable=True),
        sa.Column("corrected_by_user_id", sa.String(64), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_partner_approved", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("case_id", "document_id", "detail_key", name="uq_case_doc_fact"),
    )

    op.create_table(
        "merge_conflict_logs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("case_id", sa.String(64), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("review_request_id", sa.String(64), sa.ForeignKey("review_requests.id", ondelete="SET NULL"), nullable=True),
        sa.Column("merge_revision_id", sa.String(64), sa.ForeignKey("revisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("clause_id", sa.String(128), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=True),
        sa.Column("target_text", sa.Text(), nullable=True),
        sa.Column("chosen_text", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("open_comments_json", sa.Text(), nullable=True),
        sa.Column("resolved_by_user_id", sa.String(64), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "case_contexts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("case_id", sa.String(64), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("instruction_text", sa.Text(), nullable=False),
        sa.Column("source_document_id", sa.String(64), sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_ref", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by_user_id", sa.String(64), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("case_contexts")
    op.drop_table("merge_conflict_logs")
    op.drop_table("fact_reviews")
    op.drop_table("user_sessions")

    op.drop_column("ai_requests", "feedback")
    op.drop_column("ai_requests", "error_message")
    op.drop_column("ai_requests", "clause_id")
    op.drop_column("ai_requests", "context_snapshot_hash")
    op.drop_column("ai_requests", "target_service")
    op.drop_column("ai_requests", "progress")

    op.drop_column("review_approvals", "request_id")
    op.drop_column("review_approvals", "resolutions_json")
    op.drop_column("review_approvals", "merged_content_hash")
    op.drop_column("review_approvals", "target_revision_id")
    op.create_unique_constraint("uq_review_approver", "review_approvals", ["review_request_id", "approver_user_id"])

    op.drop_column("comments", "anchor_status")
    op.drop_column("comments", "quoted_text")
    op.drop_column("comments", "paragraph_id")
    op.drop_column("comments", "branch_id")

    op.drop_constraint("uq_branch_request_id", "revisions", type_="unique")
    op.drop_column("revisions", "content_hash")
    op.drop_column("revisions", "second_parent_revision_id")

    op.drop_column("document_versions", "is_archived")
    op.drop_column("document_versions", "encryption_key_id")
    op.drop_column("document_versions", "is_encrypted")

    op.drop_column("users", "session_version")
    op.drop_column("users", "password_hash")
