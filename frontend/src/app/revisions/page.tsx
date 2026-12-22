"use client";

import React, { useCallback, useEffect, useState } from "react";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/StateBlocks";
import { useWorkspace } from "@/components/workspace/WorkspaceProvider";
import { workspaceApi } from "@/lib/api/client";
import type { BranchDiff, CaseRevisionsState } from "@/lib/types/workspace";

const REVIEW_STATES = ["Draft", "In Review", "Changes Requested", "Approved", "Merged"];

function getDiffBadgeClass(changeType: string): string {
  if (changeType === "conflict" || changeType === "deleted") return "danger";
  if (changeType === "moved") return "scaffold";
  if (changeType === "unchanged") return "";
  return "warn";
}

export default function RevisionsAndMergePage() {
  const { selectedUserId, selectedCaseId, selectedCase } = useWorkspace();
  const [state, setState] = useState<CaseRevisionsState | null>(null);
  const [selectedBranchId, setSelectedBranchId] = useState<string>("");
  const [targetBranchId, setTargetBranchId] = useState<string>("");
  const [diff, setDiff] = useState<BranchDiff | null>(null);
  const [newBranchName, setNewBranchName] = useState("");
  const [newBranchBaseRevId, setNewBranchBaseRevId] = useState("");
  const [reviewTitle, setReviewTitle] = useState("");
  const [resolutions, setResolutions] = useState<Record<string, string>>({});
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadState = useCallback(async () => {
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
      const nonDefault = data.branches.find((b) => !b.is_default);
      const initialBranch = nonDefault?.id ?? data.branches[0]?.id ?? "";
      setSelectedBranchId((prev) =>
        data.branches.some((b) => b.id === prev) ? prev : initialBranch
      );
      setTargetBranchId((prev) =>
        prev && data.branches.some((b) => b.id === prev) ? prev : ""
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load revisions.");
    } finally {
      setLoading(false);
    }
  }, [selectedUserId, selectedCaseId]);

  const loadDiff = useCallback(
    async (branchId: string, targetId?: string) => {
      if (!branchId) {
        setDiff(null);
        return;
      }
      try {
        const d = await workspaceApi.getBranchDiff(
          selectedUserId,
          branchId,
          targetId || undefined
        );
        setDiff(d);
      } catch (err) {
        setDiff(null);
        setError(err instanceof Error ? err.message : "Failed to load branch diff.");
      }
    },
    [selectedUserId]
  );

  useEffect(() => {
    void loadState();
  }, [loadState]);

  useEffect(() => {
    if (selectedBranchId) {
      void loadDiff(selectedBranchId, targetBranchId);
    } else {
      setDiff(null);
    }
  }, [selectedBranchId, targetBranchId, loadDiff]);

  const canEdit = state?.user_role === "partner" || state?.user_role === "editor";
  const isPartner = state?.user_role === "partner";
  const selectedBranch = state?.branches.find((b) => b.id === selectedBranchId) ?? null;
  const branchNames = new Map(state?.branches.map((b) => [b.id, b.name]) ?? []);

  const handleCreateBranch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCaseId || !newBranchName.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const br = await workspaceApi.createBranch(selectedUserId, selectedCaseId, {
        name: newBranchName.trim(),
        base_revision_id: newBranchBaseRevId || undefined,
      });
      setNewBranchName("");
      setNewBranchBaseRevId("");
      setSelectedBranchId(br.id);
      setNotice(`Created branch '${br.name}'.`);
      await loadState();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create branch.");
    }
  };

  const handleRequestReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCaseId || !selectedBranch || selectedBranch.is_default) return;
    setError(null);
    setNotice(null);
    try {
      const rr = await workspaceApi.createReviewRequest(selectedUserId, selectedCaseId, {
        source_branch_id: selectedBranch.id,
        target_branch_id: targetBranchId || undefined,
        title: reviewTitle.trim() || `Review ${selectedBranch.name}`,
      });
      setReviewTitle("");
      setNotice(`Submitted review request ${rr.id} (${rr.status}).`);
      await loadState();
      await loadDiff(selectedBranch.id, targetBranchId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to request review.");
    }
  };

  const handleApproveHead = async () => {
    if (!state || !selectedBranch) return;
    setError(null);
    setNotice(null);
    try {
      let rr = state.review_requests.find(
        (r) =>
          r.source_branch_id === selectedBranch.id &&
          r.status !== "Merged" &&
          (!targetBranchId || r.target_branch_id === targetBranchId)
      );
      if (!rr) {
        rr = await workspaceApi.createReviewRequest(selectedUserId, state.case_id, {
          source_branch_id: selectedBranch.id,
          target_branch_id: targetBranchId || undefined,
          title: `Partner review for ${selectedBranch.name}`,
        });
      }
      const approvedRevisionId = diff?.source_head_revision_id ?? selectedBranch.head_revision_id;
      await workspaceApi.submitReviewDecision(selectedUserId, rr.id, {
        decision: "Approved",
        note: "Approved exact combined snapshot for merge",
        approved_revision_id: approvedRevisionId,
        target_revision_id: diff?.target_head_revision_id ?? null,
        merged_content_hash: diff?.merged_content_hash ?? null,
        resolutions,
      });
      setNotice(`Partner approved exact revision ${approvedRevisionId}.`);
      await loadState();
      await loadDiff(selectedBranch.id, targetBranchId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to approve revision.");
    }
  };

  const handleMerge = async () => {
    if (!selectedBranch) return;
    setError(null);
    setNotice(null);
    try {
      const res = await workspaceApi.mergeBranch(
        selectedUserId,
        selectedBranch.id,
        resolutions,
        reasons,
        targetBranchId || undefined
      );
      setNotice(res.message);
      setResolutions({});
      setReasons({});
      await loadState();
      await loadDiff(selectedBranch.id, targetBranchId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Merge failed.");
    }
  };

  const handleRestoreRevision = async (revId: string, revBranchId: string) => {
    setError(null);
    setNotice(null);
    try {
      const restored = await workspaceApi.restoreRevision(selectedUserId, revId, {
        branch_id: selectedBranchId || revBranchId,
      });
      setNotice(`Restored revision ${revId} as new version ${restored.id}.`);
      await loadState();
      if (selectedBranchId) {
        await loadDiff(selectedBranchId, targetBranchId);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to restore revision.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <h1>Revisions, Branches &amp; Merge</h1>
        <p>
          Git-style branching, immutable revision history, partner approval checks, and three-way merge for{" "}
          <strong>{selectedCase ? `${selectedCase.id} — ${selectedCase.title}` : "case"}</strong>.
        </p>
      </div>

      {notice ? <div className="notice-banner">{notice}</div> : null}
      {loading ? <LoadingBlock label="Loading branches and revisions..." /> : null}
      {error ? <ErrorBlock message={error} /> : null}
      {!loading && !state ? (
        <EmptyBlock title="No case selected" description="Select an accessible case from the topbar." />
      ) : null}

      {state ? (
        <>
          <div className="card">
            <h2>Review Lifecycle States</h2>
            <div className="btn-row">
              {REVIEW_STATES.map((st) => (
                <span
                  key={st}
                  className={`badge ${st === "In Review" ? "warn" : st === "Approved" || st === "Merged" ? "success" : ""}`}
                >
                  {st}
                </span>
              ))}
            </div>
          </div>

          <div className="grid-2">
            <section className="card">
              <h2>Branches ({state.branches.length})</h2>
              <table className="table">
                <thead>
                  <tr>
                    <th>Branch</th>
                    <th>Head Revision</th>
                    <th>Select</th>
                  </tr>
                </thead>
                <tbody>
                  {state.branches.map((b) => (
                    <tr key={b.id}>
                      <td className="mono">
                        {b.name}{" "}
                        {b.is_default ? <span className="badge success">Protected Default</span> : null}
                      </td>
                      <td className="mono muted">{b.head_revision_id ?? "none"}</td>
                      <td>
                        <button
                          type="button"
                          className={`btn${selectedBranchId === b.id ? " primary" : ""}`}
                          onClick={() => setSelectedBranchId(b.id)}
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              {canEdit ? (
                <div style={{ marginTop: 14 }}>
                  <form onSubmit={handleCreateBranch} style={{ marginBottom: 12 }}>
                    <div className="btn-row" style={{ marginBottom: 8 }}>
                      <input
                        type="text"
                        className="input-control"
                        placeholder="New branch (e.g. draft/indemnity)"
                        value={newBranchName}
                        onChange={(e) => setNewBranchName(e.target.value)}
                        required
                      />
                      <select
                        aria-label="Base historical revision"
                        className="input-control"
                        value={newBranchBaseRevId}
                        onChange={(e) => setNewBranchBaseRevId(e.target.value)}
                      >
                        <option value="">Base: Default Head (auto)</option>
                        {state.revisions.map((rev) => (
                          <option key={rev.id} value={rev.id}>
                            {rev.id} ({branchNames.get(rev.branch_id) ?? rev.branch_id}) — {rev.summary}
                          </option>
                        ))}
                      </select>
                      <button type="submit" className="btn">
                        Create Branch
                      </button>
                    </div>
                  </form>

                  {selectedBranch && !selectedBranch.is_default ? (
                    <form onSubmit={handleRequestReview} className="btn-row">
                      <input
                        type="text"
                        className="input-control"
                        placeholder="Review title..."
                        value={reviewTitle}
                        onChange={(e) => setReviewTitle(e.target.value)}
                      />
                      <button type="submit" className="btn">
                        Request Partner Review
                      </button>
                    </form>
                  ) : null}
                </div>
              ) : null}
            </section>

            <section className="card">
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: 8,
                  marginBottom: 12,
                }}
              >
                <h2 style={{ marginBottom: 0 }}>Comparison &amp; Three-Way Merge Preview</h2>
                <div className="btn-row">
                  <label htmlFor="target-branch-select" className="muted" style={{ fontSize: "0.82rem" }}>
                    Target Branch:
                  </label>
                  <select
                    id="target-branch-select"
                    className="input-control"
                    value={targetBranchId}
                    onChange={(e) => setTargetBranchId(e.target.value)}
                  >
                    <option value="">Default Target (Main)</option>
                    {state.branches
                      .filter((b) => b.id !== selectedBranchId)
                      .map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.name} {b.is_default ? "(default)" : ""}
                        </option>
                      ))}
                  </select>
                </div>
              </div>

              {diff ? (
                <>
                  {diff.error_reason ? (
                    <div className="notice-banner danger" style={{ marginBottom: 12 }}>
                      <strong>Comparison Error:</strong> {diff.error_reason}
                    </div>
                  ) : null}

                  <div className="notice-banner">
                    <strong>{diff.source_branch_name}</strong> (
                    <span className="mono">{diff.source_head_revision_id ?? "none"}</span>) →{" "}
                    <strong>{diff.target_branch_name}</strong> (
                    <span className="mono">{diff.target_head_revision_id ?? "none"}</span>)
                    {diff.merged_content_hash ? (
                      <div className="mono muted" style={{ fontSize: "0.75rem", marginTop: 4 }}>
                        Snapshot Hash: {diff.merged_content_hash}
                      </div>
                    ) : null}
                    <div style={{ marginTop: 6 }}>
                      Partner Head Approval:{" "}
                      <span className={`badge ${diff.is_approved_for_head ? "success" : "warn"}`}>
                        {diff.is_approved_for_head ? "Approved for Exact Head" : "Pending Partner Approval"}
                      </span>
                    </div>
                  </div>

                  {diff.diffs.map((d) => {
                    const openCommentCount = d.open_comments?.length ?? 0;
                    return (
                      <div
                        key={d.clause_id}
                        style={{
                          padding: 10,
                          borderRadius: 6,
                          marginBottom: 8,
                          border: d.has_conflict
                            ? "1px solid var(--danger)"
                            : "1px solid var(--border-light)",
                          background: "var(--bg)",
                        }}
                      >
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            flexWrap: "wrap",
                            gap: 6,
                          }}
                        >
                          <strong>{d.heading}</strong>
                          <div className="btn-row">
                            <span className={`badge ${getDiffBadgeClass(d.change_type)}`}>
                              {d.change_type}
                            </span>
                            {openCommentCount > 0 ? (
                              <span className="badge warn">
                                {openCommentCount} open_comments
                              </span>
                            ) : null}
                          </div>
                        </div>

                        {openCommentCount > 0 ? (
                          <div className="muted" style={{ marginTop: 6, fontSize: "0.78rem" }}>
                            {d.open_comments?.map((c) => (
                              <div key={c.id}>
                                Comment ({c.anchor_location}): {c.body}
                              </div>
                            ))}
                          </div>
                        ) : null}

                        {d.change_type !== "unchanged" ? (
                          <div className="muted" style={{ marginTop: 6, fontSize: "0.82rem" }}>
                            {d.base_text !== null ? (
                              <div>
                                <strong>Base:</strong> {d.base_text}
                              </div>
                            ) : null}
                            <div>
                              <strong>{diff.source_branch_name}:</strong> {d.source_text ?? "(removed)"}
                            </div>
                            <div>
                              <strong>{diff.target_branch_name}:</strong> {d.target_text ?? "(none)"}
                            </div>
                          </div>
                        ) : null}

                        {d.has_conflict ? (
                          <div style={{ marginTop: 8 }}>
                            <div className="btn-row">
                              <button
                                type="button"
                                className={`btn${resolutions[d.clause_id] === d.source_text ? " primary" : ""}`}
                                onClick={() =>
                                  setResolutions((prev) => ({
                                    ...prev,
                                    [d.clause_id]: d.source_text ?? "",
                                  }))
                                }
                              >
                                Use Branch Text
                              </button>
                              <button
                                type="button"
                                className={`btn${resolutions[d.clause_id] === d.target_text ? " primary" : ""}`}
                                onClick={() =>
                                  setResolutions((prev) => ({
                                    ...prev,
                                    [d.clause_id]: d.target_text ?? "",
                                  }))
                                }
                              >
                                Use Target Text
                              </button>
                            </div>
                            <input
                              type="text"
                              className="input-control"
                              style={{ width: "100%", marginTop: 8 }}
                              placeholder="Resolution reason (optional audit note)..."
                              value={reasons[d.clause_id] ?? ""}
                              onChange={(e) =>
                                setReasons((prev) => ({
                                  ...prev,
                                  [d.clause_id]: e.target.value,
                                }))
                              }
                            />
                          </div>
                        ) : null}
                      </div>
                    );
                  })}

                  {selectedBranch && !selectedBranch.is_default ? (
                    <div className="btn-row" style={{ marginTop: 12 }}>
                      <button
                        type="button"
                        className="btn"
                        disabled={!isPartner || Boolean(diff.error_reason)}
                        title={isPartner ? "Approve exact combined snapshot" : "Partner role required"}
                        onClick={handleApproveHead}
                      >
                        Approve Exact Revision (Partner)
                      </button>
                      <button
                        type="button"
                        className="btn primary"
                        disabled={!isPartner || !diff.is_approved_for_head || Boolean(diff.error_reason)}
                        onClick={handleMerge}
                      >
                        Merge into {diff.target_branch_name}
                      </button>
                    </div>
                  ) : null}
                </>
              ) : (
                <p className="muted">Select a branch to compare against target.</p>
              )}
            </section>
          </div>

          <section className="card">
            <h2>Immutable Revision History ({state.revisions.length})</h2>
            <table className="table">
              <thead>
                <tr>
                  <th>Revision</th>
                  <th>Branch</th>
                  <th>Summary</th>
                  <th>Author</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {state.revisions.map((rev) => (
                  <tr key={rev.id}>
                    <td>
                      <div className="mono">{rev.id}</div>
                      {rev.base_revision_id ? (
                        <div className="mono muted" style={{ fontSize: "0.75rem" }}>
                          base: {rev.base_revision_id}
                        </div>
                      ) : null}
                    </td>
                    <td className="mono">{branchNames.get(rev.branch_id) ?? rev.branch_id}</td>
                    <td>{rev.summary}</td>
                    <td>{rev.author_name}</td>
                    <td>
                      <button
                        type="button"
                        className="btn"
                        disabled={!canEdit}
                        onClick={() => handleRestoreRevision(rev.id, rev.branch_id)}
                      >
                        Restore as New Version
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      ) : null}
    </div>
  );
}
