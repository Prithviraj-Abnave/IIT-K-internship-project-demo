"use client";

import React, { useCallback, useEffect, useState } from "react";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/StateBlocks";
import { useWorkspace } from "@/components/workspace/WorkspaceProvider";
import { workspaceApi } from "@/lib/api/client";
import type { AIState, CaseContextItem } from "@/lib/types/workspace";

function getStatusBadgeClass(status: string, contextChanged: boolean): string {
  if (contextChanged) return "danger";
  if (status === "accepted" || status === "completed") return "success";
  if (status === "failed" || status === "cancelled" || status === "rejected") return "danger";
  if (status === "queued" || status === "running") return "scaffold";
  return "warn";
}

export default function AISuggestionsPage() {
  const { selectedUserId, selectedCaseId, selectedCase } = useWorkspace();
  const [aiState, setAiState] = useState<AIState | null>(null);
  const [contextInput, setContextInput] = useState("");
  const [newCtxTitle, setNewCtxTitle] = useState("");
  const [newCtxInstruction, setNewCtxInstruction] = useState("");
  const [newCtxSourceRef, setNewCtxSourceRef] = useState("");
  const [editingCtxId, setEditingCtxId] = useState<string | null>(null);
  const [editCtxTitle, setEditCtxTitle] = useState("");
  const [editCtxInstruction, setEditCtxInstruction] = useState("");
  const [editCtxSourceRef, setEditCtxSourceRef] = useState("");
  const [instruction, setInstruction] = useState(
    "Make this clause clearer without changing the liability amount."
  );
  const [selectionText, setSelectionText] = useState(
    "The Seller's aggregate liability under this agreement shall not exceed INR 3,000,000."
  );
  const [targetService, setTargetService] = useState("local-demo");
  const [simulateMode, setSimulateMode] = useState<"normal" | "delay" | "fail">("normal");
  const [feedbackInputs, setFeedbackInputs] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAI = useCallback(async () => {
    if (!selectedCaseId) {
      setAiState(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await workspaceApi.getAIState(selectedUserId, selectedCaseId);
      setAiState(data);
      setContextInput(data.context_instruction ?? "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load AI state.");
    } finally {
      setLoading(false);
    }
  }, [selectedUserId, selectedCaseId]);

  useEffect(() => {
    void loadAI();
  }, [loadAI]);

  const handleSaveContext = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCaseId) return;
    setError(null);
    setNotice(null);
    try {
      await workspaceApi.updateCaseContext(selectedUserId, selectedCaseId, contextInput || null);
      setNotice("Updated case private context instruction. Pending proposals marked for context re-check.");
      await loadAI();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update context.");
    }
  };

  const handleCreateSourcedContext = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCaseId || !newCtxTitle.trim() || !newCtxInstruction.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const created = await workspaceApi.createCaseContext(selectedUserId, selectedCaseId, {
        title: newCtxTitle.trim(),
        instruction_text: newCtxInstruction.trim(),
        source_ref: newCtxSourceRef.trim() || null,
      });
      setNewCtxTitle("");
      setNewCtxInstruction("");
      setNewCtxSourceRef("");
      setNotice(`Added sourced case context '${created.title}'.`);
      await loadAI();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add sourced context.");
    }
  };

  const startEditContext = (ctx: CaseContextItem) => {
    setEditingCtxId(ctx.id);
    setEditCtxTitle(ctx.title);
    setEditCtxInstruction(ctx.instruction_text);
    setEditCtxSourceRef(ctx.source_ref ?? "");
  };

  const handleSaveEditContext = async (e: React.FormEvent, contextId: string) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const updated = await workspaceApi.updateCaseContextItem(selectedUserId, contextId, {
        title: editCtxTitle.trim(),
        instruction_text: editCtxInstruction.trim(),
        source_ref: editCtxSourceRef.trim() || undefined,
      });
      setEditingCtxId(null);
      setNotice(`Updated sourced context '${updated.title}'.`);
      await loadAI();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update sourced context.");
    }
  };

  const handleToggleContextActive = async (ctx: CaseContextItem) => {
    setError(null);
    setNotice(null);
    try {
      const updated = await workspaceApi.updateCaseContextItem(selectedUserId, ctx.id, {
        is_active: !ctx.is_active,
      });
      setNotice(
        `Context '${updated.title}' is now ${updated.is_active ? "active" : "deactivated"}.`
      );
      await loadAI();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to toggle context status.");
    }
  };

  const handleCreateRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCaseId || !aiState) return;
    setError(null);
    setNotice(null);
    try {
      const created = await workspaceApi.createAIRequest(selectedUserId, {
        case_id: selectedCaseId,
        branch_id: aiState.current_branch_id,
        base_revision_id: aiState.current_head_revision_id,
        instruction,
        selection_text: selectionText,
        target_service: targetService,
        simulate_mode: simulateMode,
      });
      setNotice(
        `Created AI request ${created.request_id} (attempt ${created.attempt_number}) — status: ${created.status}.`
      );
      await loadAI();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit AI request.");
    }
  };

  const handleAction = async (
    aiRequestId: string,
    action: "accept" | "reject" | "cancel" | "retry" | "undo" | "deliver" | "feedback",
    clauseId?: string,
    extra?: { proposed_text?: string; feedback?: string; attempt_number?: number }
  ) => {
    setError(null);
    setNotice(null);
    try {
      const res = await workspaceApi.handleAIAction(
        selectedUserId,
        aiRequestId,
        action,
        clauseId,
        extra
      );
      setNotice(`Request ${res.request_id} (attempt ${res.attempt_number}): ${res.status}.`);
      if (action === "feedback") {
        setFeedbackInputs((prev) => ({ ...prev, [aiRequestId]: "" }));
      }
      await loadAI();
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI action failed.");
    }
  };

  const canMutate =
    selectedCase?.user_role === "partner" || selectedCase?.user_role === "editor";

  const serviceOptions = Array.from(
    new Set(["local-demo", ...(aiState?.allowed_services ?? [])])
  );

  return (
    <div>
      <div className="page-header">
        <h1>AI Suggestions with Context</h1>
        <p>
          Case-scoped rewrite workflow for{" "}
          <strong>{selectedCase ? `${selectedCase.id} — ${selectedCase.title}` : "selected case"}</strong>.
        </p>
      </div>

      {notice ? <div className="notice-banner">{notice}</div> : null}
      {loading ? <LoadingBlock label="Loading case AI requests..." /> : null}
      {error ? <ErrorBlock message={error} /> : null}
      {!loading && !aiState ? (
        <EmptyBlock title="No case selected" description="Select an accessible case from the topbar." />
      ) : null}

      {aiState ? (
        <>
          <div className="grid-2">
            <section className="card">
              <h2>New Rewrite Request</h2>
              <p className="muted">
                Target Branch: <span className="mono">{aiState.current_branch_id ?? "none"}</span> ·
                Base Revision: <span className="mono">{aiState.current_head_revision_id ?? "none"}</span>
              </p>
              <form onSubmit={handleCreateRequest}>
                <label htmlFor="ai-instruction" className="muted" style={{ display: "block", marginBottom: 4 }}>
                  Instruction:
                </label>
                <input
                  id="ai-instruction"
                  type="text"
                  className="input-control"
                  style={{ width: "100%", marginBottom: 10 }}
                  value={instruction}
                  onChange={(e) => setInstruction(e.target.value)}
                  required
                />

                <label htmlFor="ai-selection" className="muted" style={{ display: "block", marginBottom: 4 }}>
                  Selected Clause Text:
                </label>
                <textarea
                  id="ai-selection"
                  className="input-control"
                  rows={3}
                  style={{ width: "100%", marginBottom: 10 }}
                  value={selectionText}
                  onChange={(e) => setSelectionText(e.target.value)}
                  required
                />

                <div className="grid-2" style={{ gap: 10, marginBottom: 12 }}>
                  <div>
                    <label htmlFor="ai-service" className="muted" style={{ display: "block", marginBottom: 4 }}>
                      AI Service:
                    </label>
                    <select
                      id="ai-service"
                      className="input-control"
                      style={{ width: "100%" }}
                      value={targetService}
                      onChange={(e) => setTargetService(e.target.value)}
                    >
                      {serviceOptions.map((svc) => (
                        <option key={svc} value={svc}>
                          {svc}
                        </option>
                      ))}
                      <option value="external-untrusted">external-untrusted (Test 403 Block)</option>
                    </select>
                  </div>
                  <div>
                    <label htmlFor="ai-sim-mode" className="muted" style={{ display: "block", marginBottom: 4 }}>
                      Simulation Mode:
                    </label>
                    <select
                      id="ai-sim-mode"
                      className="input-control"
                      style={{ width: "100%" }}
                      value={simulateMode}
                      onChange={(e) => setSimulateMode(e.target.value as "normal" | "delay" | "fail")}
                    >
                      <option value="normal">normal</option>
                      <option value="delay">delay</option>
                      <option value="fail">fail</option>
                    </select>
                  </div>
                </div>

                <div className="btn-row" style={{ justifyContent: "flex-end" }}>
                  <button type="submit" className="btn primary" disabled={!canMutate}>
                    Generate Rewrite Proposal
                  </button>
                </div>
              </form>
            </section>

            <section className="card">
              <h2>Private Case Context Instruction</h2>
              <p className="muted">
                Scoped privately to this case. Updating context flags pending proposals so outdated drafts are not applied silently.
              </p>
              <form onSubmit={handleSaveContext}>
                <textarea
                  className="input-control"
                  rows={4}
                  style={{ width: "100%", marginBottom: 10 }}
                  value={contextInput}
                  onChange={(e) => setContextInput(e.target.value)}
                  placeholder="Enter private drafting instruction for this case..."
                />
                <button type="submit" className="btn" disabled={!canMutate}>
                  Save Case Context
                </button>
              </form>
            </section>
          </div>

          <section className="card">
            <h2>Sourced Case Contexts ({aiState.contexts.length})</h2>
            <p className="muted">
              Case-specific context rules linked to source document references. Active rules guide AI proposals for this case.
            </p>

            {aiState.contexts.length === 0 ? (
              <p className="muted">No sourced case contexts configured yet.</p>
            ) : (
              <div style={{ marginBottom: 14 }}>
                {aiState.contexts.map((ctx) => (
                  <div
                    key={ctx.id}
                    style={{
                      padding: 12,
                      borderRadius: 8,
                      border: "1px solid var(--border-light)",
                      background: "var(--bg)",
                      marginBottom: 8,
                    }}
                  >
                    {editingCtxId === ctx.id ? (
                      <form onSubmit={(e) => handleSaveEditContext(e, ctx.id)}>
                        <div className="grid-2" style={{ gap: 8, marginBottom: 8 }}>
                          <input
                            type="text"
                            className="input-control"
                            value={editCtxTitle}
                            onChange={(e) => setEditCtxTitle(e.target.value)}
                            placeholder="Rule title"
                            required
                          />
                          <input
                            type="text"
                            className="input-control"
                            value={editCtxSourceRef}
                            onChange={(e) => setEditCtxSourceRef(e.target.value)}
                            placeholder="Source ref (e.g. Exhibit A, Sec 4.2)"
                          />
                        </div>
                        <textarea
                          className="input-control"
                          rows={2}
                          style={{ width: "100%", marginBottom: 8 }}
                          value={editCtxInstruction}
                          onChange={(e) => setEditCtxInstruction(e.target.value)}
                          required
                        />
                        <div className="btn-row">
                          <button type="submit" className="btn primary" disabled={!canMutate}>
                            Save Rule
                          </button>
                          <button
                            type="button"
                            className="btn"
                            onClick={() => setEditingCtxId(null)}
                          >
                            Cancel
                          </button>
                        </div>
                      </form>
                    ) : (
                      <>
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            flexWrap: "wrap",
                            gap: 8,
                          }}
                        >
                          <div>
                            <strong>{ctx.title}</strong>{" "}
                            {ctx.source_ref ? (
                              <span className="badge scaffold">source_ref: {ctx.source_ref}</span>
                            ) : null}
                          </div>
                          <div className="btn-row">
                            <span className={`badge ${ctx.is_active ? "success" : ""}`}>
                              {ctx.is_active ? "Active" : "Inactive"}
                            </span>
                            <button
                              type="button"
                              className="btn"
                              disabled={!canMutate}
                              onClick={() => startEditContext(ctx)}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              className="btn"
                              disabled={!canMutate}
                              onClick={() => handleToggleContextActive(ctx)}
                            >
                              {ctx.is_active ? "Deactivate" : "Activate"}
                            </button>
                          </div>
                        </div>
                        <p className="muted" style={{ margin: "6px 0 0" }}>
                          {ctx.instruction_text}
                        </p>
                      </>
                    )}
                  </div>
                ))}
              </div>
            )}

            {canMutate ? (
              <form
                onSubmit={handleCreateSourcedContext}
                style={{
                  paddingTop: 12,
                  borderTop: "1px solid var(--border-light)",
                }}
              >
                <h3 style={{ marginBottom: 8 }}>Add Sourced Case Context Rule</h3>
                <div className="grid-2" style={{ gap: 8, marginBottom: 8 }}>
                  <input
                    type="text"
                    className="input-control"
                    placeholder="Rule title (e.g. Liability Cap Floor)"
                    value={newCtxTitle}
                    onChange={(e) => setNewCtxTitle(e.target.value)}
                    required
                  />
                  <input
                    type="text"
                    className="input-control"
                    placeholder="Source ref (e.g. SPA Clause 9.1)"
                    value={newCtxSourceRef}
                    onChange={(e) => setNewCtxSourceRef(e.target.value)}
                  />
                </div>
                <textarea
                  className="input-control"
                  rows={2}
                  style={{ width: "100%", marginBottom: 8 }}
                  placeholder="Instruction rule text..."
                  value={newCtxInstruction}
                  onChange={(e) => setNewCtxInstruction(e.target.value)}
                  required
                />
                <button type="submit" className="btn">
                  Add Sourced Context
                </button>
              </form>
            ) : null}
          </section>

          <section className="card">
            <h2>Rewrite Proposals ({aiState.requests.length})</h2>
            {aiState.requests.map((req) => {
              const suggestion = req.suggestions[0];
              const isQueuedOrRunning = req.status === "queued" || req.status === "running";
              const progressPct = Math.max(0, Math.min(100, req.progress ?? 0));
              return (
                <div
                  key={req.id}
                  style={{
                    padding: 14,
                    borderRadius: 8,
                    border: "1px solid var(--border)",
                    marginBottom: 12,
                    background: "var(--bg)",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                    <div className="mono muted">
                      <strong>{req.request_id}</strong> · Attempt {req.attempt_number} · Base:{" "}
                      {req.base_revision_id ?? "none"} · Service: {req.target_service}
                    </div>
                    <div className="btn-row">
                      <span className={`badge ${getStatusBadgeClass(req.status, req.context_changed)}`}>
                        {req.status}
                      </span>
                      {req.is_stale ? <span className="badge danger">Stale Base Revision</span> : null}
                      {req.context_changed ? <span className="badge danger">Context Changed</span> : null}
                    </div>
                  </div>

                  <div style={{ margin: "8px 0" }}>
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        fontSize: "0.78rem",
                        marginBottom: 4,
                      }}
                    >
                      <span className="muted">Progress</span>
                      <span className="mono">{progressPct}%</span>
                    </div>
                    <div
                      style={{
                        height: 6,
                        borderRadius: 999,
                        background: "var(--surface-muted)",
                        overflow: "hidden",
                        border: "1px solid var(--border-light)",
                      }}
                    >
                      <div
                        style={{
                          width: `${progressPct}%`,
                          height: "100%",
                          background:
                            req.status === "failed"
                              ? "var(--danger)"
                              : req.status === "completed" || req.status === "accepted"
                              ? "var(--success)"
                              : "var(--accent)",
                          transition: "width 200ms ease",
                        }}
                      />
                    </div>
                  </div>

                  {req.error_message ? (
                    <div className="notice-banner danger" style={{ marginBottom: 8 }}>
                      {req.error_message}
                    </div>
                  ) : null}

                  <p style={{ margin: "8px 0 4px" }}>
                    <strong>Instruction:</strong> {req.instruction}
                  </p>
                  <p className="muted" style={{ margin: "0 0 8px" }}>
                    <strong>Original:</strong> {req.selection_text}
                  </p>
                  {req.feedback ? (
                    <p className="muted" style={{ margin: "0 0 8px" }}>
                      <strong>Recorded Feedback:</strong> {req.feedback}
                    </p>
                  ) : null}

                  {suggestion ? (
                    <div className="notice-banner" style={{ marginBottom: 10 }}>
                      <strong>Proposed Rewrite:</strong> {suggestion.proposed_text}
                      {suggestion.applied_revision_id ? (
                        <div className="mono muted" style={{ marginTop: 4 }}>
                          Applied in revision: {suggestion.applied_revision_id}
                        </div>
                      ) : null}
                    </div>
                  ) : null}

                  <div className="btn-row" style={{ marginBottom: 8 }}>
                    {isQueuedOrRunning ? (
                      <button
                        type="button"
                        className="btn primary"
                        disabled={!canMutate}
                        onClick={() => handleAction(req.id, "deliver")}
                      >
                        Deliver Delayed Reply
                      </button>
                    ) : null}
                    <button
                      type="button"
                      className="btn primary"
                      disabled={!canMutate || !suggestion || req.status === "cancelled" || req.status === "accepted"}
                      onClick={() => handleAction(req.id, "accept")}
                    >
                      Accept &amp; Save Revision
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={!canMutate || req.status === "rejected" || req.status === "accepted"}
                      onClick={() => handleAction(req.id, "reject")}
                    >
                      Reject
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={!canMutate || req.status === "cancelled" || req.status === "accepted"}
                      onClick={() => handleAction(req.id, "cancel")}
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={!canMutate}
                      onClick={() => handleAction(req.id, "retry")}
                    >
                      Retry (New Attempt)
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={!canMutate || req.status !== "accepted"}
                      onClick={() => handleAction(req.id, "undo")}
                    >
                      Undo
                    </button>
                  </div>

                  <div className="btn-row">
                    <input
                      type="text"
                      className="input-control"
                      style={{ flex: 1, minWidth: 200 }}
                      placeholder="Feedback on this proposal..."
                      value={feedbackInputs[req.id] ?? ""}
                      onChange={(e) =>
                        setFeedbackInputs((prev) => ({
                          ...prev,
                          [req.id]: e.target.value,
                        }))
                      }
                    />
                    <button
                      type="button"
                      className="btn"
                      disabled={!canMutate || !(feedbackInputs[req.id] ?? "").trim()}
                      onClick={() =>
                        handleAction(req.id, "feedback", undefined, {
                          feedback: (feedbackInputs[req.id] ?? "").trim(),
                        })
                      }
                    >
                      Send Feedback
                    </button>
                  </div>
                </div>
              );
            })}
          </section>
        </>
      ) : null}
    </div>
  );
}
