"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/StateBlocks";
import { useWorkspace } from "@/components/workspace/WorkspaceProvider";
import {
  ApiError,
  getCaseWebSocketUrl,
  getDocumentInlineFileUrl,
  workspaceApi,
} from "@/lib/api/client";
import { buildOfflineDraftKey, saveOfflineDraft } from "@/lib/storage/offlineDrafts";
import type {
  ClauseBlock,
  ClauseItem,
  DocumentItem,
  DocumentPreview,
  EditorState,
  PresenceMember,
} from "@/lib/types/workspace";

type SyncStatus = "Saved" | "Saving..." | "Offline" | "Access Revoked" | "Unsaved";
type ClauseStyle = "paragraph" | "heading" | "bullet" | "number";

const CLAUSE_STYLES: Array<{ value: ClauseStyle; label: string }> = [
  { value: "paragraph", label: "Paragraph" },
  { value: "heading", label: "Heading" },
  { value: "bullet", label: "Bullet" },
  { value: "number", label: "Numbered" },
];

function renderRuns(clause: ClauseItem): React.ReactNode {
  if (!clause.runs || clause.runs.length === 0) {
    return clause.text;
  }
  return clause.runs.map((run, idx) => {
    let content: React.ReactNode = run.text;
    if (run.bold) content = <strong>{content}</strong>;
    if (run.italic) content = <em>{content}</em>;
    return <React.Fragment key={idx}>{content}</React.Fragment>;
  });
}

function renderFormattedClause(clause: ClauseItem, index: number): React.ReactNode {
  const style = (clause.style ?? "paragraph") as ClauseStyle;
  const body = renderRuns(clause);

  if (style === "heading") {
    return (
      <h3 style={{ margin: "6px 0 0", fontSize: "1rem", fontWeight: 700 }}>{body}</h3>
    );
  }
  if (style === "bullet") {
    return (
      <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
        <span>•</span>
        <span>{body}</span>
      </div>
    );
  }
  if (style === "number") {
    return (
      <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
        <span className="mono">{index + 1}.</span>
        <span>{body}</span>
      </div>
    );
  }
  return (
    <p className="muted" style={{ margin: "6px 0 0", whiteSpace: "pre-wrap" }}>
      {body}
    </p>
  );
}

export default function EvidenceEditorPage() {
  const { selectedUserId, selectedCaseId, selectedCase } = useWorkspace();
  const [editorState, setEditorState] = useState<EditorState | null>(null);
  const [caseDocuments, setCaseDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocumentId, setSelectedDocumentId] = useState<string>("");
  const [selectedBranchId, setSelectedBranchId] = useState<string>("");
  const [clauses, setClauses] = useState<ClauseItem[]>([]);
  const [selectedClauseId, setSelectedClauseId] = useState<string>("");
  const [revisionSummary, setRevisionSummary] = useState<string>("Updated draft clauses");
  const [commentBody, setCommentBody] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [dirty, setDirty] = useState<boolean>(false);

  // Live WebSocket collaboration & autosave state
  const wsRef = useRef<WebSocket | null>(null);
  const autosaveTimerRef = useRef<number | null>(null);
  const [wsConnected, setWsConnected] = useState<boolean>(false);
  const [presence, setPresence] = useState<PresenceMember[]>([]);
  const [syncStatus, setSyncStatus] = useState<SyncStatus>("Saved");
  const [accessRevoked, setAccessRevoked] = useState<boolean>(false);
  const [peerLatencyInfo, setPeerLatencyInfo] = useState<string | null>(null);

  // Side-by-Side Source Viewer state
  const [showSourceViewer, setShowSourceViewer] = useState<boolean>(false);
  const [sourceDocId, setSourceDocId] = useState<string>("");
  const [sourceVersion, setSourceVersion] = useState<number | undefined>(undefined);
  const [sourcePreview, setSourcePreview] = useState<DocumentPreview | null>(null);
  const [sourceLoading, setSourceLoading] = useState<boolean>(false);
  const [sourceError, setSourceError] = useState<string | null>(null);

  // Lawyer Fact Correction inline state
  const [editingFactKey, setEditingFactKey] = useState<string | null>(null);
  const [factCorrectionValue, setFactCorrectionValue] = useState<string>("");
  const [factCorrectionNote, setFactCorrectionNote] = useState<string>("");

  // AI Rewrite state
  const [aiInstruction, setAiInstruction] = useState<string>(
    "Rewrite this clause for clarity and legal precision."
  );
  const [aiNoticeLink, setAiNoticeLink] = useState<string | null>(null);
  const [aiSending, setAiSending] = useState<boolean>(false);

  const loadEditor = useCallback(
    async (branchId?: string, documentId?: string) => {
      if (!selectedCaseId) {
        setEditorState(null);
        setCaseDocuments([]);
        setLoading(false);
        return;
      }
      setLoading(true);
      setError(null);
      setAccessRevoked(false);
      try {
        const [data, detail] = await Promise.all([
          workspaceApi.getEditorState(
            selectedUserId,
            selectedCaseId,
            branchId || undefined,
            documentId || undefined
          ),
          workspaceApi.getCaseDetail(selectedUserId, selectedCaseId).catch(() => null),
        ]);
        if (detail) {
          setCaseDocuments(detail.documents);
        }
        setEditorState(data);
        setSelectedDocumentId(data.document_id);
        setSelectedBranchId(data.branch_id);
        setClauses(data.clauses);
        setSelectedClauseId((prev) =>
          data.clauses.some((c) => c.id === prev) ? prev : data.clauses[0]?.id ?? ""
        );
        setDirty(false);
        setSyncStatus("Saved");
      } catch (err) {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          setAccessRevoked(true);
          setSyncStatus("Access Revoked");
          setError("Access removed — your unsent edit was NOT saved to the server.");
        } else {
          setError(err instanceof Error ? err.message : "Failed to load editor.");
        }
      } finally {
        setLoading(false);
      }
    },
    [selectedUserId, selectedCaseId]
  );

  useEffect(() => {
    setSelectedBranchId("");
    setSelectedDocumentId("");
    setShowSourceViewer(false);
    setSourcePreview(null);
    setPeerLatencyInfo(null);
    setAiNoticeLink(null);
    void loadEditor();
  }, [loadEditor]);

  // Load initial presence for the case
  useEffect(() => {
    if (!selectedCaseId || !selectedUserId) {
      setPresence([]);
      return;
    }
    void workspaceApi
      .getCasePresence(selectedUserId, selectedCaseId)
      .then(setPresence)
      .catch(() => setPresence([]));
  }, [selectedCaseId, selectedUserId]);

  // Live WebSocket connection for active (case, document, branch)
  useEffect(() => {
    if (
      !selectedCaseId ||
      !selectedUserId ||
      !editorState?.document_id ||
      !editorState?.branch_id ||
      accessRevoked
    ) {
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
      setWsConnected(false);
      return;
    }

    const activeDocId = editorState.document_id;
    const activeBranchId = editorState.branch_id;
    const url = getCaseWebSocketUrl(
      selectedCaseId,
      selectedUserId,
      activeDocId,
      activeBranchId
    );
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      setWsConnected(true);
      setSyncStatus((prev) => (prev === "Offline" ? "Saved" : prev));
    };

    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type === "access_revoked") {
          setAccessRevoked(true);
          setSyncStatus("Access Revoked");
          setWsConnected(false);
          setError("Access removed — your unsent edit was NOT saved to the server.");
          ws.close();
          return;
        }
        if (msg.type === "presence") {
          void workspaceApi
            .getCasePresence(selectedUserId, selectedCaseId)
            .then(setPresence)
            .catch(() => {});
          return;
        }
        if (
          msg.type === "clause_edit" &&
          msg.document_id === activeDocId &&
          msg.branch_id === activeBranchId &&
          msg.user_id !== selectedUserId
        ) {
          const latencyMs =
            typeof msg.sent_at_ms === "number" ? Math.max(0, Date.now() - msg.sent_at_ms) : null;
          setClauses((prev) =>
            prev.map((c) =>
              c.id === msg.clause_id
                ? {
                    ...c,
                    heading: typeof msg.heading === "string" ? msg.heading : c.heading,
                    text: typeof msg.text === "string" ? msg.text : c.text,
                  }
                : c
            )
          );
          const actorName = typeof msg.full_name === "string" ? msg.full_name : "Collaborator";
          setPeerLatencyInfo(
            latencyMs !== null
              ? `Live edit from ${actorName} applied (${latencyMs} ms)`
              : `Live edit from ${actorName} applied`
          );
        }
      } catch {
        // ignore malformed WS frames
      }
    };

    ws.onclose = () => {
      setWsConnected(false);
    };

    const heartbeatTimer = window.setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(
          JSON.stringify({
            type: "heartbeat",
            status: "online",
            active_document_id: activeDocId,
            active_branch_id: activeBranchId,
          })
        );
      }
    }, 15000);

    return () => {
      window.clearInterval(heartbeatTimer);
      ws.close();
      wsRef.current = null;
    };
  }, [
    selectedCaseId,
    selectedUserId,
    editorState?.document_id,
    editorState?.branch_id,
    accessRevoked,
  ]);

  const performSave = useCallback(
    async (isAutosave: boolean) => {
      if (!editorState || accessRevoked) return;
      setSyncStatus("Saving...");
      if (!isAutosave) {
        setNotice(null);
        setError(null);
      }
      try {
        const saved = await workspaceApi.saveRevision(selectedUserId, editorState.document_id, {
          branch_id: editorState.branch_id,
          base_revision_id: editorState.head_revision_id,
          summary: revisionSummary || "Updated agreement clauses",
          clauses,
          request_id: `${isAutosave ? "auto" : "edit"}-${Date.now()}`,
        });
        setEditorState((prev) =>
          prev ? { ...prev, head_revision_id: saved.id } : prev
        );
        setDirty(false);
        setSyncStatus("Saved");
        if (!isAutosave) {
          setNotice(`Saved revision ${saved.id} on branch '${editorState.branch_name}'.`);
          await loadEditor(editorState.branch_id, editorState.document_id);
        }
      } catch (err) {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          setAccessRevoked(true);
          setSyncStatus("Access Revoked");
          // Do NOT queue as recoverable offline draft on 401/403
          setError("Access removed — your unsent edit was NOT saved to the server.");
          return;
        }
        // Queue into IndexedDB offline storage if conflict or network error occurs
        await saveOfflineDraft({
          key: buildOfflineDraftKey(
            selectedUserId,
            editorState.case_id,
            editorState.document_id,
            editorState.branch_id
          ),
          caseId: editorState.case_id,
          branchId: editorState.branch_id,
          branchName: editorState.branch_name,
          documentId: editorState.document_id,
          baseRevisionId: editorState.head_revision_id,
          summary: revisionSummary || "Queued offline edit",
          clauses,
          savedAt: new Date().toISOString(),
          userId: selectedUserId,
        });
        setSyncStatus("Offline");
        setError(
          `${err instanceof Error ? err.message : "Save failed."} Draft queued locally for recovery in Collaboration & Recovery.`
        );
      }
    },
    [editorState, accessRevoked, selectedUserId, revisionSummary, clauses, loadEditor]
  );

  // Debounced 2s autosave when online, editable, and dirty
  useEffect(() => {
    if (autosaveTimerRef.current) {
      window.clearTimeout(autosaveTimerRef.current);
      autosaveTimerRef.current = null;
    }
    if (!dirty || !editorState?.can_edit || accessRevoked || !wsConnected) {
      return;
    }
    autosaveTimerRef.current = window.setTimeout(() => {
      void performSave(true);
    }, 2000);

    return () => {
      if (autosaveTimerRef.current) {
        window.clearTimeout(autosaveTimerRef.current);
        autosaveTimerRef.current = null;
      }
    };
  }, [dirty, editorState?.can_edit, accessRevoked, wsConnected, performSave]);

  const activeClause = clauses.find((c) => c.id === selectedClauseId) ?? clauses[0] ?? null;

  const broadcastClauseEdit = (updated: ClauseItem) => {
    if (
      wsRef.current &&
      wsRef.current.readyState === WebSocket.OPEN &&
      editorState &&
      !accessRevoked
    ) {
      wsRef.current.send(
        JSON.stringify({
          type: "clause_edit",
          document_id: editorState.document_id,
          branch_id: editorState.branch_id,
          clause_id: updated.id,
          heading: updated.heading,
          text: updated.text,
          sent_at_ms: Date.now(),
        })
      );
    }
  };

  const updateClauseField = (id: string, field: "heading" | "text", value: string) => {
    setClauses((prev) =>
      prev.map((c) => {
        if (c.id !== id) return c;
        const next: ClauseItem = { ...c, [field]: value };
        if (field === "text" && c.runs && c.runs.length > 0) {
          next.runs = [{ ...c.runs[0], text: value }];
        }
        broadcastClauseEdit(next);
        return next;
      })
    );
    setDirty(true);
    setSyncStatus("Unsaved");
  };

  const updateClauseStyle = (id: string, style: ClauseStyle) => {
    setClauses((prev) =>
      prev.map((c) => (c.id === id ? { ...c, style } : c))
    );
    setDirty(true);
    setSyncStatus("Unsaved");
  };

  const toggleClauseRunFormat = (id: string, prop: "bold" | "italic") => {
    setClauses((prev) =>
      prev.map((c) => {
        if (c.id !== id) return c;
        const baseRuns =
          c.runs && c.runs.length > 0 ? c.runs : [{ text: c.text, bold: false, italic: false }];
        const currentVal = Boolean(baseRuns[0]?.[prop]);
        const updatedRuns = baseRuns.map((r) => ({ ...r, [prop]: !currentVal }));
        return { ...c, runs: updatedRuns };
      })
    );
    setDirty(true);
    setSyncStatus("Unsaved");
  };

  const handleAddBlock = (clauseId: string) => {
    setClauses((prev) =>
      prev.map((c) => {
        if (c.id !== clauseId) return c;
        const blocks: ClauseBlock[] = [
          ...(c.blocks ?? []),
          { style: "paragraph", text: "" },
        ];
        return { ...c, blocks };
      })
    );
    setDirty(true);
    setSyncStatus("Unsaved");
  };

  const handleUpdateBlock = (
    clauseId: string,
    blockIndex: number,
    patch: Partial<ClauseBlock>
  ) => {
    setClauses((prev) =>
      prev.map((c) => {
        if (c.id !== clauseId || !c.blocks) return c;
        const blocks = c.blocks.map((b, idx) => (idx === blockIndex ? { ...b, ...patch } : b));
        return { ...c, blocks };
      })
    );
    setDirty(true);
    setSyncStatus("Unsaved");
  };

  const handleRemoveBlock = (clauseId: string, blockIndex: number) => {
    setClauses((prev) =>
      prev.map((c) => {
        if (c.id !== clauseId || !c.blocks) return c;
        const blocks = c.blocks.filter((_, idx) => idx !== blockIndex);
        return { ...c, blocks };
      })
    );
    setDirty(true);
    setSyncStatus("Unsaved");
  };

  const handleMoveClause = (index: number, direction: -1 | 1) => {
    const targetIndex = index + direction;
    if (targetIndex < 0 || targetIndex >= clauses.length) return;
    setClauses((prev) => {
      const copy = [...prev];
      const [item] = copy.splice(index, 1);
      copy.splice(targetIndex, 0, item);
      return copy;
    });
    setDirty(true);
    setSyncStatus("Unsaved");
  };

  const handleDeleteClause = (clauseId: string) => {
    setClauses((prev) => {
      const filtered = prev.filter((c) => c.id !== clauseId);
      if (selectedClauseId === clauseId) {
        setSelectedClauseId(filtered[0]?.id ?? "");
      }
      return filtered;
    });
    setDirty(true);
    setSyncStatus("Unsaved");
  };

  const handleAddClause = () => {
    const newId = `clause-${clauses.length + 1}-${Date.now().toString().slice(-4)}`;
    setClauses((prev) => [
      ...prev,
      {
        id: newId,
        heading: `${prev.length + 1}. New Clause`,
        text: "Enter clause provisions here...",
        source_ref: "Added in Editor",
        style: "paragraph",
      },
    ]);
    setSelectedClauseId(newId);
    setDirty(true);
    setSyncStatus("Unsaved");
  };

  const handleSaveRevision = async () => {
    await performSave(false);
  };

  const handleQueueOffline = async () => {
    if (!editorState) return;
    if (accessRevoked) {
      setError("Access removed — your unsent edit was NOT saved to the server.");
      return;
    }
    await saveOfflineDraft({
      key: buildOfflineDraftKey(
        selectedUserId,
        editorState.case_id,
        editorState.document_id,
        editorState.branch_id
      ),
      caseId: editorState.case_id,
      branchId: editorState.branch_id,
      branchName: editorState.branch_name,
      documentId: editorState.document_id,
      baseRevisionId: editorState.head_revision_id,
      summary: revisionSummary || "Offline local draft",
      clauses,
      savedAt: new Date().toISOString(),
      userId: selectedUserId,
    });
    setSyncStatus("Offline");
    setNotice(
      "Saved draft locally to IndexedDB. Open Collaboration & Recovery to test Keep Local / Accept Server / Recovery Branch / Smart 3-Way Merge."
    );
  };

  const handleExport = async () => {
    if (!editorState) return;
    setError(null);
    try {
      await workspaceApi.exportDocument(
        selectedUserId,
        editorState.document_id,
        editorState.branch_id,
        `${editorState.document_title}.docx`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    }
  };

  const handleAddComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editorState || !commentBody.trim()) return;
    setError(null);
    setNotice(null);
    try {
      await workspaceApi.addComment(selectedUserId, editorState.document_id, {
        anchor_location: activeClause ? `${activeClause.id} (${activeClause.heading})` : "General",
        body: commentBody.trim(),
        branch_id: editorState.branch_id,
        revision_id: editorState.head_revision_id,
        paragraph_id: activeClause?.id ?? null,
        quoted_text: activeClause?.text ?? null,
      });
      setCommentBody("");
      setNotice("Anchored comment saved.");
      await loadEditor(editorState.branch_id, editorState.document_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add comment.");
    }
  };

  const handleToggleComment = async (commentId: string, currentStatus: string) => {
    if (!editorState) return;
    const nextStatus = currentStatus === "open" ? "resolved" : "open";
    try {
      await workspaceApi.updateCommentStatus(selectedUserId, commentId, nextStatus);
      await loadEditor(editorState.branch_id, editorState.document_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update comment.");
    }
  };

  const openSourceViewer = useCallback(
    async (docId: string, versionNumber?: number) => {
      if (!docId) return;
      setShowSourceViewer(true);
      setSourceDocId(docId);
      setSourceVersion(versionNumber);
      setSourceLoading(true);
      setSourceError(null);
      try {
        const preview = await workspaceApi.previewDocument(
          selectedUserId,
          docId,
          versionNumber
        );
        setSourcePreview(preview);
      } catch (err) {
        setSourcePreview(null);
        setSourceError(
          err instanceof Error ? err.message : "Failed to load source document."
        );
      } finally {
        setSourceLoading(false);
      }
    },
    [selectedUserId]
  );

  const handleToggleSourceViewer = () => {
    if (showSourceViewer) {
      setShowSourceViewer(false);
      return;
    }
    const targetDocId = sourceDocId || editorState?.document_id || caseDocuments[0]?.id || "";
    if (targetDocId) {
      void openSourceViewer(targetDocId, sourceVersion);
    } else {
      setShowSourceViewer(true);
    }
  };

  const handleSaveFactCorrection = async (
    detailKey: "effective_date" | "liability_cap" | "notice_period"
  ) => {
    if (!editorState || !selectedCaseId) return;
    setError(null);
    setNotice(null);
    try {
      const updatedFacts = await workspaceApi.saveFactCorrection(
        selectedUserId,
        selectedCaseId,
        {
          document_id: editorState.document_id,
          detail_key: detailKey,
          correction_value: factCorrectionValue.trim() || null,
          correction_note: factCorrectionNote.trim() || null,
        }
      );
      setEditorState((prev) => (prev ? { ...prev, facts: updatedFacts } : prev));
      setEditingFactKey(null);
      setFactCorrectionValue("");
      setFactCorrectionNote("");
      setNotice("Lawyer correction saved (Pending Partner Approval).");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save fact correction.");
    }
  };

  const handleRewriteWithAI = async () => {
    if (!editorState || !activeClause) return;
    setAiSending(true);
    setError(null);
    setAiNoticeLink(null);
    try {
      const req = await workspaceApi.createAIRequest(selectedUserId, {
        case_id: editorState.case_id,
        document_id: editorState.document_id,
        branch_id: editorState.branch_id,
        base_revision_id: editorState.head_revision_id,
        instruction: aiInstruction.trim() || "Rewrite this clause for clarity and legal precision.",
        selection_text: activeClause.text,
        clause_id: activeClause.id,
      });
      setAiNoticeLink(
        `AI rewrite request ${req.id} submitted for "${activeClause.heading}".`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit AI rewrite request.");
    } finally {
      setAiSending(false);
    }
  };

  const onlineCollaborators = presence.filter((p) => p.status === "online");
  const selectedSourceDoc = caseDocuments.find((d) => d.id === sourceDocId);
  const isSourcePdf =
    sourcePreview?.mime_type === "application/pdf" ||
    selectedSourceDoc?.mime_type === "application/pdf" ||
    selectedSourceDoc?.file_name?.toLowerCase().endsWith(".pdf");

  const syncBadgeClass =
    syncStatus === "Saved"
      ? "success"
      : syncStatus === "Access Revoked"
      ? "danger"
      : "warn";

  return (
    <div>
      <div className="page-header">
        <h1>Evidence-Linked Document Editor</h1>
        <p>
          Case context:{" "}
          <strong>
            {selectedCase ? `${selectedCase.id} — ${selectedCase.title}` : "No case"}
          </strong>
        </p>
      </div>

      {accessRevoked ? (
        <div className="notice-banner danger" role="alert">
          <strong>Access removed — your unsent edit was NOT saved to the server.</strong>
          <p style={{ margin: "4px 0 0" }}>
            Your case access was revoked. Unsent edits were not queued as recoverable offline drafts.
          </p>
        </div>
      ) : null}

      {notice ? <div className="notice-banner">{notice}</div> : null}
      {aiNoticeLink ? (
        <div className="notice-banner">
          {aiNoticeLink}{" "}
          <Link href="/ai" style={{ fontWeight: 600 }}>
            Open AI Assistance →
          </Link>
        </div>
      ) : null}
      {loading ? <LoadingBlock label="Loading document clauses & citations..." /> : null}
      {error && !accessRevoked ? <ErrorBlock message={error} /> : null}
      {!loading && !editorState ? (
        <EmptyBlock
          title="No document loaded"
          description="Select an accessible case from the topbar."
        />
      ) : null}

      {editorState ? (
        <div className="grid-2">
          <section className="card">
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "flex-start",
                gap: 8,
                flexWrap: "wrap",
              }}
            >
              <div>
                <h2 style={{ marginBottom: 4 }}>{editorState.document_title}</h2>
                <span className="mono muted">
                  Branch: {editorState.branch_name} · Head:{" "}
                  {editorState.head_revision_id ?? "none"}
                </span>
              </div>
              <div className="btn-row">
                {caseDocuments.length > 0 ? (
                  <select
                    className="select-control"
                    value={selectedDocumentId}
                    onChange={(e) => void loadEditor(undefined, e.target.value)}
                    aria-label="Select document"
                  >
                    {caseDocuments.map((doc) => (
                      <option key={doc.id} value={doc.id}>
                        {doc.file_name || doc.title}
                      </option>
                    ))}
                  </select>
                ) : null}
                <select
                  className="select-control"
                  value={selectedBranchId}
                  onChange={(e) =>
                    void loadEditor(e.target.value, selectedDocumentId || editorState.document_id)
                  }
                  aria-label="Select branch"
                >
                  {editorState.branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} {b.is_default ? "(main)" : ""}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="btn"
                  onClick={handleToggleSourceViewer}
                >
                  {showSourceViewer ? "Hide Source Viewer" : "Side-by-Side Source"}
                </button>
              </div>
            </div>

            <div
              className="btn-row"
              style={{ marginTop: 10, justifyContent: "space-between" }}
            >
              <div className="btn-row">
                <span className={`badge ${syncBadgeClass}`}>{syncStatus}</span>
                <span
                  className={`badge ${wsConnected ? "success" : "warn"}`}
                  title={onlineCollaborators.map((m) => m.full_name).join(", ")}
                >
                  {wsConnected
                    ? `Live · ${onlineCollaborators.length} online`
                    : "WS Disconnected"}
                </span>
                <span className="badge">
                  {editorState.can_edit ? "Editable" : "Read-only"}
                </span>
              </div>
              {peerLatencyInfo ? (
                <span className="mono muted" style={{ fontSize: "0.75rem" }}>
                  {peerLatencyInfo}
                </span>
              ) : null}
            </div>

            <div style={{ marginTop: 14 }}>
              {clauses.map((clause, index) => {
                const isSelected = activeClause?.id === clause.id;
                const isBold = Boolean(clause.runs?.[0]?.bold);
                const isItalic = Boolean(clause.runs?.[0]?.italic);
                return (
                  <div
                    key={clause.id}
                    onClick={() => setSelectedClauseId(clause.id)}
                    style={{
                      padding: 12,
                      borderRadius: 8,
                      marginBottom: 10,
                      cursor: "pointer",
                      border: isSelected
                        ? "1px solid var(--accent)"
                        : "1px solid var(--border)",
                      background: isSelected ? "var(--accent-soft)" : "var(--bg)",
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: 8,
                        marginBottom: 6,
                      }}
                    >
                      <span className="mono muted" style={{ fontSize: "0.72rem" }}>
                        {clause.id} · {clause.style ?? "paragraph"}
                      </span>
                      {editorState.can_edit ? (
                        <div
                          className="btn-row"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <button
                            type="button"
                            className="btn"
                            style={{ padding: "2px 8px", fontSize: "0.75rem" }}
                            disabled={index === 0}
                            onClick={() => handleMoveClause(index, -1)}
                          >
                            Move Up
                          </button>
                          <button
                            type="button"
                            className="btn"
                            style={{ padding: "2px 8px", fontSize: "0.75rem" }}
                            disabled={index === clauses.length - 1}
                            onClick={() => handleMoveClause(index, 1)}
                          >
                            Move Down
                          </button>
                          <button
                            type="button"
                            className="btn"
                            style={{
                              padding: "2px 8px",
                              fontSize: "0.75rem",
                              color: "var(--danger-text)",
                            }}
                            onClick={() => handleDeleteClause(clause.id)}
                          >
                            Delete
                          </button>
                        </div>
                      ) : null}
                    </div>

                    {isSelected && editorState.can_edit ? (
                      <>
                        <div
                          className="btn-row"
                          style={{ marginBottom: 8 }}
                          onClick={(e) => e.stopPropagation()}
                        >
                          <select
                            className="select-control"
                            value={clause.style ?? "paragraph"}
                            onChange={(e) =>
                              updateClauseStyle(clause.id, e.target.value as ClauseStyle)
                            }
                            aria-label="Clause style"
                          >
                            {CLAUSE_STYLES.map((st) => (
                              <option key={st.value} value={st.value}>
                                {st.label}
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            className={`btn ${isBold ? "primary" : ""}`}
                            style={{ padding: "4px 10px", fontWeight: 700 }}
                            onClick={() => toggleClauseRunFormat(clause.id, "bold")}
                          >
                            B
                          </button>
                          <button
                            type="button"
                            className={`btn ${isItalic ? "primary" : ""}`}
                            style={{ padding: "4px 10px", fontStyle: "italic" }}
                            onClick={() => toggleClauseRunFormat(clause.id, "italic")}
                          >
                            I
                          </button>
                          <button
                            type="button"
                            className="btn"
                            style={{ padding: "4px 10px" }}
                            onClick={() => handleAddBlock(clause.id)}
                          >
                            + Block
                          </button>
                        </div>
                        <input
                          type="text"
                          className="input-control"
                          style={{ width: "100%", fontWeight: 600, marginBottom: 8 }}
                          value={clause.heading}
                          onChange={(e) =>
                            updateClauseField(clause.id, "heading", e.target.value)
                          }
                        />
                        <textarea
                          className="input-control"
                          rows={4}
                          style={{ width: "100%", resize: "vertical" }}
                          value={clause.text}
                          onChange={(e) =>
                            updateClauseField(clause.id, "text", e.target.value)
                          }
                        />

                        {clause.blocks && clause.blocks.length > 0 ? (
                          <div style={{ marginTop: 8 }}>
                            <div className="mono muted" style={{ fontSize: "0.75rem", marginBottom: 4 }}>
                              Sub-blocks ({clause.blocks.length})
                            </div>
                            {clause.blocks.map((blk, bIdx) => (
                              <div
                                key={bIdx}
                                style={{
                                  display: "flex",
                                  gap: 6,
                                  alignItems: "center",
                                  marginBottom: 6,
                                }}
                              >
                                <select
                                  className="select-control"
                                  value={blk.style}
                                  onChange={(e) =>
                                    handleUpdateBlock(clause.id, bIdx, {
                                      style: e.target.value,
                                    })
                                  }
                                >
                                  {CLAUSE_STYLES.map((st) => (
                                    <option key={st.value} value={st.value}>
                                      {st.label}
                                    </option>
                                  ))}
                                </select>
                                <input
                                  type="text"
                                  className="input-control"
                                  style={{ flex: 1 }}
                                  value={blk.text}
                                  placeholder="Block text (UTF-8 / Devanagari supported)..."
                                  onChange={(e) =>
                                    handleUpdateBlock(clause.id, bIdx, {
                                      text: e.target.value,
                                    })
                                  }
                                />
                                <button
                                  type="button"
                                  className="btn"
                                  onClick={() => handleRemoveBlock(clause.id, bIdx)}
                                >
                                  ×
                                </button>
                              </div>
                            ))}
                          </div>
                        ) : null}

                        <div
                          style={{
                            marginTop: 8,
                            padding: 8,
                            borderRadius: 6,
                            background: "var(--surface)",
                            border: "1px dashed var(--border)",
                          }}
                        >
                          <div className="mono muted" style={{ fontSize: "0.7rem" }}>
                            Formatted Preview
                          </div>
                          {renderFormattedClause(clause, index)}
                        </div>

                        <div
                          style={{
                            marginTop: 8,
                            display: "flex",
                            gap: 6,
                            alignItems: "center",
                            flexWrap: "wrap",
                          }}
                          onClick={(e) => e.stopPropagation()}
                        >
                          <input
                            type="text"
                            className="input-control"
                            style={{ flex: 1, minWidth: 180 }}
                            placeholder="AI rewrite instruction..."
                            value={aiInstruction}
                            onChange={(e) => setAiInstruction(e.target.value)}
                          />
                          <button
                            type="button"
                            className="btn"
                            disabled={aiSending}
                            onClick={() => void handleRewriteWithAI()}
                          >
                            {aiSending ? "Sending..." : "Rewrite with AI"}
                          </button>
                        </div>
                      </>
                    ) : (
                      <>
                        <strong>{clause.heading}</strong>
                        {renderFormattedClause(clause, index)}
                        {clause.blocks && clause.blocks.length > 0 ? (
                          <div style={{ marginTop: 6, paddingLeft: 10 }}>
                            {clause.blocks.map((blk, bIdx) => (
                              <div key={bIdx} className="muted" style={{ fontSize: "0.84rem" }}>
                                [{blk.style}] {blk.text}
                              </div>
                            ))}
                          </div>
                        ) : null}
                      </>
                    )}
                    {clause.source_ref ? (
                      <div className="mono muted" style={{ marginTop: 6, fontSize: "0.75rem" }}>
                        Source: {clause.source_ref}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>

            {editorState.can_edit ? (
              <div style={{ marginTop: 12 }}>
                <input
                  type="text"
                  className="input-control"
                  style={{ width: "100%", marginBottom: 10 }}
                  placeholder="Revision summary..."
                  value={revisionSummary}
                  onChange={(e) => setRevisionSummary(e.target.value)}
                />
              </div>
            ) : null}

            <div className="btn-row">
              {editorState.can_edit ? (
                <>
                  <button
                    type="button"
                    className="btn primary"
                    disabled={accessRevoked}
                    onClick={() => void handleSaveRevision()}
                  >
                    Save Draft Revision
                  </button>
                  <button type="button" className="btn" onClick={handleAddClause}>
                    + Add Clause
                  </button>
                  <button
                    type="button"
                    className="btn"
                    disabled={accessRevoked}
                    onClick={() => void handleQueueOffline()}
                  >
                    Queue Offline Draft
                  </button>
                </>
              ) : null}
              <button type="button" className="btn" onClick={() => void handleExport()}>
                Export DOCX
              </button>
            </div>
          </section>

          <div>
            {showSourceViewer ? (
              <section className="card">
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 8,
                    flexWrap: "wrap",
                    marginBottom: 10,
                  }}
                >
                  <h2 style={{ marginBottom: 0 }}>Side-by-Side Source Viewer</h2>
                  <div className="btn-row">
                    {caseDocuments.length > 0 ? (
                      <select
                        className="select-control"
                        value={sourceDocId}
                        onChange={(e) => void openSourceViewer(e.target.value, undefined)}
                        aria-label="Select source document"
                      >
                        {caseDocuments.map((doc) => (
                          <option key={doc.id} value={doc.id}>
                            {doc.file_name || doc.title}
                          </option>
                        ))}
                      </select>
                    ) : null}
                    <button
                      type="button"
                      className="btn"
                      onClick={() => setShowSourceViewer(false)}
                    >
                      Close
                    </button>
                  </div>
                </div>

                {sourceLoading ? <LoadingBlock label="Loading source document..." /> : null}
                {sourceError ? <ErrorBlock message={sourceError} /> : null}

                {!sourceLoading && !sourceError && sourceDocId ? (
                  isSourcePdf ? (
                    <div>
                      <div className="mono muted" style={{ marginBottom: 6, fontSize: "0.75rem" }}>
                        {sourcePreview?.file_name ?? selectedSourceDoc?.file_name} · v
                        {sourceVersion ??
                          sourcePreview?.version_number ??
                          selectedSourceDoc?.current_version_number ??
                          1}
                      </div>
                      <iframe
                        title="Source PDF Viewer"
                        src={getDocumentInlineFileUrl(
                          sourceDocId,
                          selectedUserId,
                          sourceVersion
                        )}
                        style={{
                          width: "100%",
                          height: 420,
                          border: "1px solid var(--border)",
                          borderRadius: 8,
                        }}
                      />
                    </div>
                  ) : sourcePreview ? (
                    <div>
                      <div className="mono muted" style={{ marginBottom: 8, fontSize: "0.75rem" }}>
                        {sourcePreview.file_name} · v{sourcePreview.version_number}
                      </div>
                      <div
                        style={{
                          maxHeight: 360,
                          overflowY: "auto",
                          padding: 12,
                          borderRadius: 8,
                          background: "var(--bg)",
                          border: "1px solid var(--border)",
                        }}
                      >
                        {sourcePreview.paragraphs.length === 0 ? (
                          <p className="muted">No text paragraphs extracted.</p>
                        ) : (
                          sourcePreview.paragraphs.map((p, idx) => (
                            <p key={idx} style={{ margin: "0 0 8px", whiteSpace: "pre-wrap" }}>
                              {p}
                            </p>
                          ))
                        )}
                      </div>
                    </div>
                  ) : null
                ) : null}
              </section>
            ) : null}

            <section className="card">
              <h2>Source &amp; Fact Review Table</h2>
              <table className="table">
                <thead>
                  <tr>
                    <th>Detail</th>
                    <th>Values Found &amp; Sources</th>
                    <th>Review Status</th>
                  </tr>
                </thead>
                <tbody>
                  {editorState.facts.map((row) => {
                    const isEditing = editingFactKey === row.detail_key;
                    return (
                      <tr key={row.detail_key || row.detail}>
                        <td>
                          <strong>{row.detail}</strong>
                        </td>
                        <td className="muted">
                          <div>
                            <span className="mono" style={{ fontSize: "0.72rem" }}>
                              Original:
                            </span>{" "}
                            {row.value_found}
                          </div>
                          {row.correction_value ? (
                            <div
                              style={{
                                marginTop: 4,
                                padding: "4px 8px",
                                borderRadius: 6,
                                background: "var(--warn-bg)",
                                color: "var(--warn-text)",
                              }}
                            >
                              <strong>
                                {row.is_partner_approved
                                  ? "Lawyer Correction (Partner Approved)"
                                  : "Lawyer Correction (Pending Partner Approval)"}
                                :
                              </strong>{" "}
                              {row.correction_value}
                              {row.correction_note ? ` — ${row.correction_note}` : ""}
                            </div>
                          ) : null}
                          <div className="mono" style={{ fontSize: "0.75rem", marginTop: 4 }}>
                            {row.source}
                          </div>
                          {row.source_links && row.source_links.length > 0 ? (
                            <div
                              style={{
                                display: "flex",
                                flexDirection: "column",
                                gap: 4,
                                marginTop: 6,
                              }}
                            >
                              {row.source_links.map((link, lIdx) => (
                                <div
                                  key={lIdx}
                                  style={{
                                    display: "flex",
                                    alignItems: "center",
                                    gap: 6,
                                    flexWrap: "wrap",
                                  }}
                                >
                                  <button
                                    type="button"
                                    className="btn"
                                    style={{ padding: "2px 8px", fontSize: "0.75rem" }}
                                    onClick={() =>
                                      void openSourceViewer(
                                        link.document_id,
                                        link.version_number
                                      )
                                    }
                                  >
                                    {link.label} (v{link.version_number})
                                  </button>
                                  {link.is_older_version ? (
                                    <span className="badge warn">Older version</span>
                                  ) : null}
                                  {link.source_unavailable ? (
                                    <span className="badge danger">Source unavailable</span>
                                  ) : null}
                                </div>
                              ))}
                            </div>
                          ) : null}

                          {isEditing ? (
                            <div
                              style={{
                                marginTop: 8,
                                display: "flex",
                                flexDirection: "column",
                                gap: 6,
                              }}
                            >
                              <input
                                type="text"
                                className="input-control"
                                placeholder="Corrected value..."
                                value={factCorrectionValue}
                                onChange={(e) => setFactCorrectionValue(e.target.value)}
                              />
                              <input
                                type="text"
                                className="input-control"
                                placeholder="Correction note (optional)..."
                                value={factCorrectionNote}
                                onChange={(e) => setFactCorrectionNote(e.target.value)}
                              />
                              <div className="btn-row">
                                <button
                                  type="button"
                                  className="btn primary"
                                  style={{ padding: "4px 10px", fontSize: "0.78rem" }}
                                  onClick={() =>
                                    void handleSaveFactCorrection(
                                      row.detail_key as
                                        | "effective_date"
                                        | "liability_cap"
                                        | "notice_period"
                                    )
                                  }
                                >
                                  Save Correction
                                </button>
                                <button
                                  type="button"
                                  className="btn"
                                  style={{ padding: "4px 10px", fontSize: "0.78rem" }}
                                  onClick={() => setEditingFactKey(null)}
                                >
                                  Cancel
                                </button>
                              </div>
                            </div>
                          ) : editorState.can_edit ? (
                            <div style={{ marginTop: 6 }}>
                              <button
                                type="button"
                                className="btn"
                                style={{ padding: "2px 8px", fontSize: "0.75rem" }}
                                onClick={() => {
                                  setEditingFactKey(row.detail_key);
                                  setFactCorrectionValue(row.correction_value ?? row.value_found);
                                  setFactCorrectionNote(row.correction_note ?? "");
                                }}
                              >
                                {row.correction_value ? "Edit Correction" : "Add Lawyer Correction"}
                              </button>
                            </div>
                          ) : null}
                        </td>
                        <td>
                          <span
                            className={`badge ${
                              row.status === "Verified in Source" ? "success" : "warn"
                            }`}
                          >
                            {row.status}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </section>

            <section className="card">
              <h2>Anchored Comments ({editorState.comments.length})</h2>
              {editorState.comments.map((cmt) => (
                <div key={cmt.id} className="notice-banner" style={{ marginBottom: 10 }}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      gap: 8,
                      alignItems: "center",
                      flexWrap: "wrap",
                    }}
                  >
                    <div>
                      <strong>{cmt.author_name}</strong> ·{" "}
                      <span className="mono muted">{cmt.anchor_location}</span>
                    </div>
                    <div className="btn-row">
                      {cmt.anchor_status === "unresolved" ? (
                        <span className="badge danger">Unresolved Location</span>
                      ) : null}
                      <span
                        className={`badge ${cmt.status === "open" ? "warn" : "success"}`}
                      >
                        {cmt.status}
                      </span>
                      <button
                        type="button"
                        className="btn"
                        onClick={() => void handleToggleComment(cmt.id, cmt.status)}
                      >
                        {cmt.status === "open" ? "Resolve" : "Reopen"}
                      </button>
                    </div>
                  </div>
                  <p style={{ margin: "6px 0 0" }}>{cmt.body}</p>
                </div>
              ))}

              {editorState.can_comment ? (
                <form onSubmit={handleAddComment} style={{ marginTop: 12 }}>
                  <textarea
                    className="input-control"
                    rows={2}
                    style={{ width: "100%", marginBottom: 8 }}
                    placeholder={`Add comment anchored to ${activeClause?.id ?? "document"}...`}
                    value={commentBody}
                    onChange={(e) => setCommentBody(e.target.value)}
                    required
                  />
                  <button type="submit" className="btn primary">
                    Add Comment
                  </button>
                </form>
              ) : null}
            </section>
          </div>
        </div>
      ) : null}
    </div>
  );
}
