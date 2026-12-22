"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/StateBlocks";
import { useWorkspace } from "@/components/workspace/WorkspaceProvider";
import { ApiError, getCaseWebSocketUrl, workspaceApi } from "@/lib/api/client";
import { API_BASE_URL } from "@/lib/config/env";
import {
  listOfflineDrafts,
  removeOfflineDraft,
  type OfflineDraftRecord,
} from "@/lib/storage/offlineDrafts";
import type { PresenceMember } from "@/lib/types/workspace";

interface MergeConflictItem {
  clause_id: string;
  heading: string;
  base_text: string;
  local_text: string;
  server_text: string;
}

interface ConflictResolutionState {
  draft: OfflineDraftRecord;
  conflicts: MergeConflictItem[];
  resolutions: Record<string, string>;
}

async function fetchSmartMergeConflicts(
  userId: string,
  draft: OfflineDraftRecord
): Promise<MergeConflictItem[] | null> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "X-Demo-User-Id": userId,
  };
  if (typeof window !== "undefined") {
    const token = window.localStorage.getItem("vaidh_auth_token");
    if (token) headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(
    `${API_BASE_URL}/api/v1/cases/${encodeURIComponent(draft.caseId)}/recovery/resolve`,
    {
      method: "POST",
      headers,
      body: JSON.stringify({
        branch_id: draft.branchId,
        base_revision_id: draft.baseRevisionId,
        resolution: "smart_merge",
        local_clauses: draft.clauses,
        summary: draft.summary,
      }),
    }
  );
  if (res.status === 409) {
    const data = await res.json();
    const conflicts = data?.detail?.conflicts;
    if (Array.isArray(conflicts)) {
      return conflicts as MergeConflictItem[];
    }
  }
  return null;
}

export default function CollaborationActivityPage() {
  const { selectedUserId, selectedCaseId, selectedCase } = useWorkspace();
  const [simulatedOnline, setSimulatedOnline] = useState(true);
  const [wsConnected, setWsConnected] = useState(false);
  const [presence, setPresence] = useState<PresenceMember[]>([]);
  const [offlineDrafts, setOfflineDrafts] = useState<OfflineDraftRecord[]>([]);
  const [liveEvents, setLiveEvents] = useState<string[]>([]);
  const [conflictState, setConflictState] = useState<ConflictResolutionState | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  const loadSnapshot = useCallback(async () => {
    if (!selectedCaseId) {
      setPresence([]);
      setOfflineDrafts([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [members, drafts] = await Promise.all([
        workspaceApi.getCasePresence(selectedUserId, selectedCaseId),
        listOfflineDrafts(selectedCaseId),
      ]);
      setPresence(members);
      setOfflineDrafts(drafts);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load collaboration state.");
    } finally {
      setLoading(false);
    }
  }, [selectedUserId, selectedCaseId]);

  useEffect(() => {
    void loadSnapshot();
  }, [loadSnapshot]);

  useEffect(() => {
    if (!selectedCaseId || !selectedUserId || !simulatedOnline) {
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
      setWsConnected(false);
      return;
    }

    const url = getCaseWebSocketUrl(selectedCaseId, selectedUserId);
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      setWsConnected(true);
      setLiveEvents((prev) => [
        `Connected live WebSocket session for ${selectedCaseId}`,
        ...prev.slice(0, 9),
      ]);
    };

    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type === "presence") {
          void workspaceApi
            .getCasePresence(selectedUserId, selectedCaseId)
            .then(setPresence)
            .catch(() => {});
        } else {
          setLiveEvents((prev) => [`Event: ${msg.type}`, ...prev.slice(0, 9)]);
        }
      } catch {
        // ignore malformed message
      }
    };

    ws.onclose = () => {
      setWsConnected(false);
    };

    const timer = window.setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "heartbeat", status: "online" }));
      }
    }, 15000);

    return () => {
      window.clearInterval(timer);
      ws.close();
      wsRef.current = null;
    };
  }, [selectedCaseId, selectedUserId, simulatedOnline]);

  const handleResolveDraft = async (
    draft: OfflineDraftRecord,
    resolution: "keep_local" | "accept_server" | "create_recovery_branch" | "smart_merge",
    resolutions?: Record<string, string>
  ) => {
    setError(null);
    setNotice(null);
    try {
      const rev = await workspaceApi.resolveRecovery(selectedUserId, draft.caseId, {
        branch_id: draft.branchId,
        base_revision_id: draft.baseRevisionId,
        resolution,
        local_clauses: draft.clauses,
        resolutions,
        summary: draft.summary,
      });
      await removeOfflineDraft(draft.key);
      setConflictState(null);
      setNotice(`Recovery completed (${resolution}) — revision ${rev.id}.`);
      await loadSnapshot();
    } catch (err) {
      if (resolution === "smart_merge" && err instanceof ApiError && err.status === 409) {
        const conflicts = await fetchSmartMergeConflicts(selectedUserId, draft).catch(
          () => null
        );
        if (conflicts && conflicts.length > 0) {
          const initialResolutions: Record<string, string> = {};
          for (const c of conflicts) {
            initialResolutions[c.clause_id] = c.local_text;
          }
          setConflictState({
            draft,
            conflicts,
            resolutions: initialResolutions,
          });
          setError(
            "Smart 3-Way Merge detected conflicting edits on the same clause(s). Choose or combine local and server text below."
          );
          return;
        }
      }
      setError(err instanceof Error ? err.message : "Failed to resolve offline draft.");
    }
  };

  const canMutate =
    selectedCase?.user_role === "partner" || selectedCase?.user_role === "editor";

  return (
    <div>
      <div className="page-header">
        <h1>Real-Time Editing &amp; Recovery</h1>
        <p>
          WebSocket participant presence, live workspace events, and IndexedDB offline draft
          recovery for{" "}
          <strong>
            {selectedCase ? `${selectedCase.id} — ${selectedCase.title}` : "selected case"}
          </strong>
          .
        </p>
      </div>

      {notice ? <div className="notice-banner">{notice}</div> : null}
      {loading ? <LoadingBlock label="Connecting live collaboration channel..." /> : null}
      {error ? <ErrorBlock message={error} /> : null}
      {!loading && !selectedCaseId ? (
        <EmptyBlock
          title="No case selected"
          description="Select an accessible case from the topbar."
        />
      ) : null}

      {selectedCaseId ? (
        <div className="grid-2">
          <section className="card">
            <h2>Active Session &amp; Live Presence</h2>
            <p className="muted">
              WebSocket connection:{" "}
              <span className={`badge ${wsConnected ? "success" : "warn"}`}>
                {wsConnected
                  ? "Connected (Live)"
                  : simulatedOnline
                  ? "Connecting / Closed"
                  : "Offline (Simulated)"}
              </span>
            </p>
            <div className="btn-row" style={{ marginBottom: 14 }}>
              <button
                type="button"
                className="btn"
                onClick={() => setSimulatedOnline((v) => !v)}
              >
                {simulatedOnline ? "Simulate Offline Disconnect" : "Reconnect Online"}
              </button>
              <button type="button" className="btn" onClick={() => void loadSnapshot()}>
                Refresh Presence
              </button>
            </div>

            <h3>Case Participants ({presence.length})</h3>
            <table className="table">
              <thead>
                <tr>
                  <th>Member</th>
                  <th>Presence</th>
                  <th>Case Role</th>
                </tr>
              </thead>
              <tbody>
                {presence.map((m) => (
                  <tr key={m.user_id}>
                    <td>{m.full_name}</td>
                    <td>
                      <span className={`badge ${m.status === "online" ? "success" : ""}`}>
                        {m.status}
                      </span>
                    </td>
                    <td>{m.role}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            {liveEvents.length > 0 ? (
              <div style={{ marginTop: 14 }}>
                <h3>Live Channel Log</h3>
                <ul style={{ paddingLeft: 18, margin: 0 }}>
                  {liveEvents.map((ev, i) => (
                    <li key={i} className="mono muted">
                      {ev}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </section>

          <section className="card">
            <h2>Offline Drafts &amp; Conflict Recovery ({offlineDrafts.length})</h2>
            {offlineDrafts.length === 0 ? (
              <div className="notice-banner">
                <strong>No pending offline drafts.</strong>
                <p className="muted" style={{ margin: "6px 0 0" }}>
                  You can queue an offline draft from the Evidence Editor (&ldquo;Queue Offline
                  Draft&rdquo;), or if a save conflicts with a newer server revision it will appear
                  here for recovery.
                </p>
              </div>
            ) : (
              offlineDrafts.map((draft) => (
                <div key={draft.key} className="notice-banner warn" style={{ marginBottom: 12 }}>
                  <div>
                    <strong>Branch:</strong> <span className="mono">{draft.branchName}</span> ·{" "}
                    <strong>Document:</strong> <span className="mono">{draft.documentId}</span> ·{" "}
                    <strong>Base:</strong>{" "}
                    <span className="mono">{draft.baseRevisionId ?? "none"}</span>
                  </div>
                  <div className="muted" style={{ margin: "4px 0 10px" }}>
                    User: <span className="mono">{draft.userId}</span> · Saved locally at{" "}
                    {new Date(draft.savedAt).toLocaleString()} — {draft.clauses.length} clause(s)
                  </div>
                  <div className="btn-row">
                    <button
                      type="button"
                      className="btn primary"
                      disabled={!canMutate}
                      onClick={() => void handleResolveDraft(draft, "smart_merge")}
                    >
                      Smart 3-Way Merge
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={!canMutate}
                      onClick={() => void handleResolveDraft(draft, "keep_local")}
                    >
                      Keep Local Draft
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={!canMutate}
                      onClick={() => void handleResolveDraft(draft, "accept_server")}
                    >
                      Accept Server Revision
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={!canMutate}
                      onClick={() => void handleResolveDraft(draft, "create_recovery_branch")}
                    >
                      Create Recovery Branch
                    </button>
                  </div>
                </div>
              ))
            )}

            {conflictState ? (
              <div
                className="card"
                style={{ marginTop: 16, borderColor: "var(--warning)" }}
              >
                <h3>
                  Smart 3-Way Merge Conflicts ({conflictState.conflicts.length})
                </h3>
                <p className="muted">
                  Compare local offline edits against the current server head, choose or combine
                  them, and submit the resolved merge.
                </p>

                {conflictState.conflicts.map((conflict) => {
                  const currentVal =
                    conflictState.resolutions[conflict.clause_id] ?? conflict.local_text;
                  return (
                    <div
                      key={conflict.clause_id}
                      style={{
                        padding: 12,
                        borderRadius: 8,
                        border: "1px solid var(--border)",
                        background: "var(--bg)",
                        marginBottom: 12,
                      }}
                    >
                      <div style={{ marginBottom: 8 }}>
                        <strong>{conflict.heading}</strong>{" "}
                        <span className="mono muted">({conflict.clause_id})</span>
                      </div>

                      <div className="grid-2" style={{ marginBottom: 10 }}>
                        <div
                          style={{
                            padding: 10,
                            borderRadius: 6,
                            border: "1px solid var(--border)",
                            background: "var(--surface)",
                          }}
                        >
                          <div className="mono muted" style={{ fontSize: "0.75rem", marginBottom: 4 }}>
                            Local Offline Text
                          </div>
                          <p style={{ margin: 0, whiteSpace: "pre-wrap" }}>
                            {conflict.local_text || "(deleted locally)"}
                          </p>
                        </div>

                        <div
                          style={{
                            padding: 10,
                            borderRadius: 6,
                            border: "1px solid var(--border)",
                            background: "var(--surface)",
                          }}
                        >
                          <div className="mono muted" style={{ fontSize: "0.75rem", marginBottom: 4 }}>
                            Current Server Text
                          </div>
                          <p style={{ margin: 0, whiteSpace: "pre-wrap" }}>
                            {conflict.server_text || "(deleted on server)"}
                          </p>
                        </div>
                      </div>

                      <div className="btn-row" style={{ marginBottom: 8 }}>
                        <button
                          type="button"
                          className="btn"
                          onClick={() =>
                            setConflictState((prev) =>
                              prev
                                ? {
                                    ...prev,
                                    resolutions: {
                                      ...prev.resolutions,
                                      [conflict.clause_id]: conflict.local_text,
                                    },
                                  }
                                : null
                            )
                          }
                        >
                          Use Local
                        </button>
                        <button
                          type="button"
                          className="btn"
                          onClick={() =>
                            setConflictState((prev) =>
                              prev
                                ? {
                                    ...prev,
                                    resolutions: {
                                      ...prev.resolutions,
                                      [conflict.clause_id]: conflict.server_text,
                                    },
                                  }
                                : null
                            )
                          }
                        >
                          Use Server
                        </button>
                        <button
                          type="button"
                          className="btn"
                          onClick={() =>
                            setConflictState((prev) =>
                              prev
                                ? {
                                    ...prev,
                                    resolutions: {
                                      ...prev.resolutions,
                                      [conflict.clause_id]: [
                                        conflict.local_text,
                                        conflict.server_text,
                                      ]
                                        .filter(Boolean)
                                        .join("\n"),
                                    },
                                  }
                                : null
                            )
                          }
                        >
                          Combine Both
                        </button>
                      </div>

                      <textarea
                        className="input-control"
                        rows={3}
                        style={{ width: "100%" }}
                        value={currentVal}
                        onChange={(e) => {
                          const val = e.target.value;
                          setConflictState((prev) =>
                            prev
                              ? {
                                  ...prev,
                                  resolutions: {
                                    ...prev.resolutions,
                                    [conflict.clause_id]: val,
                                  },
                                }
                              : null
                          );
                        }}
                      />
                    </div>
                  );
                })}

                <div className="btn-row">
                  <button
                    type="button"
                    className="btn primary"
                    disabled={!canMutate}
                    onClick={() =>
                      void handleResolveDraft(
                        conflictState.draft,
                        "smart_merge",
                        conflictState.resolutions
                      )
                    }
                  >
                    Submit Resolved Smart Merge
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => setConflictState(null)}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : null}
          </section>
        </div>
      ) : null}
    </div>
  );
}
