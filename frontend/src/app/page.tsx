"use client";

import Link from "next/link";
import React from "react";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/StateBlocks";
import { useWorkspace } from "@/components/workspace/WorkspaceProvider";

export default function WorkspaceHomePage() {
  const { identity, selectedCase, setSelectedCaseId, loading, error, refresh } =
    useWorkspace();

  if (loading && !identity) {
    return <LoadingBlock label="Connecting to workspace backend..." />;
  }

  if (error) {
    return (
      <ErrorBlock
        title="Backend connection error"
        message={error}
        onRetry={refresh}
      />
    );
  }

  if (!identity) {
    return (
      <EmptyBlock
        title="No workspace identity loaded"
        description="Select a demo user from the top bar to view accessible firms and cases."
      />
    );
  }

  const restrictedCount = identity.accessible_cases.filter((c) => c.is_restricted).length;

  return (
    <div>
      <div className="page-header">
        <h1>Workspace Home</h1>
        <p>
          Signed in as <strong>{identity.user.full_name}</strong> ({identity.user.firm_name} ·{" "}
          <span className="badge">{identity.user.firm_role}</span>)
        </p>
      </div>

      <div className="grid-4">
        <div className="kpi-card">
          <div className="kpi-card-header">
            <div className="kpi-icon teal" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
              </svg>
            </div>
            <span className="badge success">Active</span>
          </div>
          <div className="kpi-label">Accessible Cases</div>
          <div className="kpi-value">{identity.accessible_cases.length}</div>
          <div className="kpi-sub">Server-enforced memberships</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-card-header">
            <div className="kpi-icon sky" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M3 21h18" />
                <path d="M5 21V7l8-4v18" />
                <path d="M19 21V11l-6-4" />
              </svg>
            </div>
            <span className="badge">{identity.user.firm_role}</span>
          </div>
          <div className="kpi-label">Active Firm</div>
          <div className="kpi-value" style={{ fontSize: "1.15rem" }}>
            {identity.user.firm_name}
          </div>
          <div className="kpi-sub">Current workspace tenant</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-card-header">
            <div className="kpi-icon emerald" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <polyline points="14 2 14 8 20 8" />
              </svg>
            </div>
            <span className="badge">{selectedCase?.user_role ?? "None"}</span>
          </div>
          <div className="kpi-label">Selected Case</div>
          <div className="kpi-value" style={{ fontSize: "1.15rem" }}>
            {selectedCase ? selectedCase.id : "None"}
          </div>
          <div className="kpi-sub">{selectedCase ? selectedCase.title : "Pick a case from topbar"}</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-card-header">
            <div className="kpi-icon amber" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
                <path d="M7 11V7a5 5 0 0 1 10 0v4" />
              </svg>
            </div>
            <span className={`badge${restrictedCount > 0 ? " warn" : ""}`}>
              {restrictedCount > 0 ? "Restricted" : "Standard"}
            </span>
          </div>
          <div className="kpi-label">Restricted Matters</div>
          <div className="kpi-value">{restrictedCount}</div>
          <div className="kpi-sub">Scoped access boundaries</div>
        </div>
      </div>

      <div className="notice-banner">
        <strong>Local Prototype Notice:</strong> {identity.auth_mode_notice}
      </div>

      <div className="grid-2">
        <section className="card">
          <h2>Accessible Cases ({identity.accessible_cases.length})</h2>
          {identity.accessible_cases.length === 0 ? (
            <p className="muted">No cases are assigned to this user.</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Client</th>
                  <th>Role</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {identity.accessible_cases.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <strong>{c.title}</strong>
                      <div className="mono muted">{c.id}</div>
                      {c.is_restricted ? <span className="badge warn">Restricted</span> : null}
                    </td>
                    <td>{c.client_name}</td>
                    <td>
                      <span className="badge">{c.user_role}</span>
                    </td>
                    <td>
                      <Link
                        href="/documents"
                        className="btn primary"
                        onClick={() => setSelectedCaseId(c.id)}
                      >
                        Open Case
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        <section className="card">
          <h2>Workspace Task Areas</h2>
          <p className="muted">
            Current context:{" "}
            <strong>{selectedCase ? `${selectedCase.id} (${selectedCase.title})` : "None"}</strong>
          </p>
          <ul className="task-area-list">
            <li className="task-area-item">
              <Link href="/firms">
                <strong>1. Case Workspace &amp; Permissions</strong>
              </Link>
              <div className="muted">
                Firms, clients, memberships, and server-enforced case boundaries.
              </div>
            </li>
            <li className="task-area-item">
              <Link href="/editor">
                <strong>2. Evidence-Linked Document Editing</strong>
              </Link>
              <div className="muted">
                Agreement view, placeholder review table, and anchored comments.
              </div>
            </li>
            <li className="task-area-item">
              <Link href="/activity">
                <strong>3. Real-Time Editing &amp; Recovery</strong>
              </Link>
              <div className="muted">
                Presence, save state, and conflict/recovery workflows.
              </div>
            </li>
            <li className="task-area-item">
              <Link href="/revisions">
                <strong>4. Git-Style Revisions &amp; Merges</strong>
              </Link>
              <div className="muted">
                Branches, revision history, review states, and merge preview.
              </div>
            </li>
            <li className="task-area-item">
              <Link href="/ai">
                <strong>5. AI Suggestions with Context</strong>
              </Link>
              <div className="muted">
                Demo-mode rewrite panel with accept/reject/cancel/retry/undo controls.
              </div>
            </li>
          </ul>
        </section>
      </div>
    </div>
  );
}
