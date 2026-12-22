"use client";

import React, { useCallback, useEffect, useState } from "react";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/StateBlocks";
import { useWorkspace } from "@/components/workspace/WorkspaceProvider";
import { workspaceApi } from "@/lib/api/client";
import type { CaseRevisionsState } from "@/lib/types/workspace";

export default function ReviewsPage() {
  const { selectedUserId, selectedCaseId, selectedCase } = useWorkspace();
  const [state, setState] = useState<CaseRevisionsState | null>(null);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadReviews = useCallback(async () => {
    if (!selectedCaseId) {
      setState(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await workspaceApi.getCaseRevisions(selectedUserId, selectedCaseId);
      setState(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load review requests.");
    } finally {
      setLoading(false);
    }
  }, [selectedUserId, selectedCaseId]);

  useEffect(() => {
    void loadReviews();
  }, [loadReviews]);

  const isPartner = state?.user_role === "partner";
  const branchHeadMap = new Map(
    state?.branches.map((b) => [b.id, b.head_revision_id]) ?? []
  );

  const handleDecision = async (
    reviewId: string,
    headRevisionId: string | null,
    targetRevisionId: string | null,
    decision: "Approved" | "Changes Requested"
  ) => {
    setError(null);
    setNotice(null);
    try {
      const updated = await workspaceApi.submitReviewDecision(selectedUserId, reviewId, {
        decision,
        note: notes[reviewId] || undefined,
        approved_revision_id: headRevisionId,
        target_revision_id: targetRevisionId,
      });
      setNotice(`Review '${updated.title}' updated to ${updated.status}.`);
      await loadReviews();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit decision.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <h1>Review Requests</h1>
        <p>
          Partner review queue for{" "}
          <strong>{selectedCase ? `${selectedCase.id} — ${selectedCase.title}` : "selected case"}</strong>.
        </p>
      </div>

      {notice ? <div className="notice-banner">{notice}</div> : null}
      {loading ? <LoadingBlock label="Loading review queue..." /> : null}
      {error ? <ErrorBlock message={error} /> : null}

      {!loading && state && state.review_requests.length === 0 ? (
        <EmptyBlock
          title="No review requests"
          description="Create a branch and submit a partner review from Revisions & Merge."
        />
      ) : null}

      {state && state.review_requests.length > 0 ? (
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <h2 style={{ marginBottom: 0 }}>
              Case Review Requests ({state.review_requests.length})
            </h2>
            {!isPartner ? (
              <span className="badge warn">Partner role required to approve</span>
            ) : (
              <span className="badge success">Partner Review Enabled</span>
            )}
          </div>

          <table className="table">
            <thead>
              <tr>
                <th>Request &amp; Approval History</th>
                <th>Branches &amp; Revisions</th>
                <th>State</th>
                <th>Partner Decision</th>
              </tr>
            </thead>
            <tbody>
              {state.review_requests.map((rr) => {
                const targetRevisionId = branchHeadMap.get(rr.target_branch_id) ?? null;
                return (
                  <tr key={rr.id}>
                    <td>
                      <strong>{rr.title}</strong>
                      <div className="mono muted">
                        {rr.id} · Requested by {rr.requested_by_name}
                      </div>
                      <div style={{ marginTop: 8 }}>
                        <div className="muted" style={{ fontSize: "0.76rem", fontWeight: 600 }}>
                          Approval History ({rr.approvals.length})
                        </div>
                        {rr.approvals.length === 0 ? (
                          <div className="muted" style={{ fontSize: "0.76rem" }}>
                            No decisions recorded yet.
                          </div>
                        ) : (
                          rr.approvals.map((ap) => (
                            <div
                              key={ap.id}
                              style={{
                                fontSize: "0.78rem",
                                marginTop: 6,
                                padding: "6px 8px",
                                borderRadius: 6,
                                border: "1px solid var(--border-light)",
                                background: "var(--bg)",
                              }}
                            >
                              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 }}>
                                <strong>{ap.approver_name}</strong>
                                <span
                                  className={`badge ${
                                    ap.decision === "Approved"
                                      ? "success"
                                      : ap.decision === "Changes Requested"
                                      ? "danger"
                                      : "warn"
                                  }`}
                                >
                                  {ap.decision}
                                </span>
                                {ap.is_stale ? (
                                  <span className="badge danger">Stale Approval (is_stale)</span>
                                ) : null}
                                <span className="muted" style={{ fontSize: "0.72rem" }}>
                                  {new Date(ap.created_at).toLocaleString()}
                                </span>
                              </div>
                              <div className="mono muted" style={{ fontSize: "0.72rem", marginTop: 3 }}>
                                Source Rev: {ap.approved_revision_id ?? "none"} · Target Rev:{" "}
                                {ap.target_revision_id ?? "none"}
                                {ap.merged_content_hash ? ` · Hash: ${ap.merged_content_hash}` : ""}
                              </div>
                              {ap.note ? (
                                <div className="muted" style={{ marginTop: 2 }}>
                                  &ldquo;{ap.note}&rdquo;
                                </div>
                              ) : null}
                            </div>
                          ))
                        )}
                      </div>
                    </td>
                    <td>
                      <div className="mono">
                        {rr.source_branch_name} → {rr.target_branch_name}
                      </div>
                      <div className="mono muted" style={{ fontSize: "0.75rem" }}>
                        Source Head: {rr.head_revision_id ?? "none"}
                      </div>
                      <div className="mono muted" style={{ fontSize: "0.75rem" }}>
                        Target Head: {targetRevisionId ?? "none"}
                      </div>
                      <div style={{ marginTop: 6 }}>
                        <span className={`badge ${rr.is_head_approved ? "success" : "warn"}`}>
                          {rr.is_head_approved ? "Head Approved" : "Head Not Approved"}
                        </span>
                      </div>
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          rr.status === "Approved" || rr.status === "Merged"
                            ? "success"
                            : rr.status === "Changes Requested"
                            ? "danger"
                            : "warn"
                        }`}
                      >
                        {rr.status}
                      </span>
                    </td>
                    <td>
                      {rr.status === "Merged" ? (
                        <span className="muted">Already merged</span>
                      ) : (
                        <div>
                          <input
                            type="text"
                            className="input-control"
                            style={{ width: "100%", marginBottom: 6 }}
                            placeholder="Review note (optional)"
                            disabled={!isPartner}
                            value={notes[rr.id] ?? ""}
                            onChange={(e) =>
                              setNotes((prev) => ({ ...prev, [rr.id]: e.target.value }))
                            }
                          />
                          <div className="btn-row">
                            <button
                              type="button"
                              className="btn primary"
                              disabled={!isPartner}
                              onClick={() =>
                                handleDecision(rr.id, rr.head_revision_id, targetRevisionId, "Approved")
                              }
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              className="btn"
                              disabled={!isPartner}
                              onClick={() =>
                                handleDecision(
                                  rr.id,
                                  rr.head_revision_id,
                                  targetRevisionId,
                                  "Changes Requested"
                                )
                              }
                            >
                              Request Changes
                            </button>
                          </div>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
