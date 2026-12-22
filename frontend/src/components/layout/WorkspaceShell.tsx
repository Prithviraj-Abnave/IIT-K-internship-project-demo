"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { SidebarNav } from "@/components/navigation/SidebarNav";
import { useWorkspace } from "@/components/workspace/WorkspaceProvider";
import { workspaceApi } from "@/lib/api/client";
import type { SearchResultItem } from "@/lib/types/workspace";

export function WorkspaceShell({ children }: { children: React.ReactNode }) {
  const {
    demoUsers,
    selectedUserId,
    setSelectedUserId,
    identity,
    selectedCaseId,
    setSelectedCaseId,
    isAuthenticated,
    login,
    logout,
    loading,
  } = useWorkspace();

  const [sidebarCollapsed, setSidebarCollapsed] = useState(true);

  // Case-scoped search state
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<SearchResultItem[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);

  // Local Sign-In modal state
  const [showSignIn, setShowSignIn] = useState(false);
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [authSubmitting, setAuthSubmitting] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    setSearchResults(null);
    setSearchError(null);
  }, [selectedCaseId, selectedUserId]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) {
      setSearchResults(null);
      setSearchError(null);
      return;
    }
    setSearching(true);
    setSearchError(null);
    try {
      const res = await workspaceApi.searchWorkspace(
        selectedUserId,
        q,
        selectedCaseId || undefined
      );
      setSearchResults(res.results);
    } catch (err) {
      setSearchResults(null);
      setSearchError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setSearching(false);
    }
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!loginEmail.trim() || !loginPassword) return;
    setAuthSubmitting(true);
    setAuthError(null);
    try {
      await login(loginEmail.trim(), loginPassword);
      setShowSignIn(false);
      setLoginPassword("");
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Invalid credentials.");
    } finally {
      setAuthSubmitting(false);
    }
  };

  return (
    <div className={`app-shell${sidebarCollapsed ? " sidebar-collapsed" : ""}`}>
      <SidebarNav
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
      />
      <div className="main-area">
        <header className="topbar">
          <div className="context-group">
            <div className="status-badge" title="Workspace backend status">
              <span className="dot" />
              <span>{loading ? "Syncing..." : "Workspace Live"}</span>
            </div>

            <div>
              <span className="muted">Firm: </span>
              <strong>{identity?.user.firm_name ?? "Loading..."}</strong>
            </div>

            <div className="filter-select-wrapper">
              <label htmlFor="case-context-select" className="muted" style={{ fontSize: "0.78rem" }}>
                Case:
              </label>
              <select
                id="case-context-select"
                className="select-control"
                value={selectedCaseId}
                onChange={(e) => setSelectedCaseId(e.target.value)}
                disabled={!identity || identity.accessible_cases.length === 0}
              >
                {identity?.accessible_cases.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.id} — {c.title} ({c.user_role})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="context-group">
            <div style={{ position: "relative" }}>
              <form onSubmit={handleSearch} className="btn-row" style={{ gap: 6 }}>
                <input
                  type="search"
                  className="input-control"
                  style={{ minWidth: 200 }}
                  placeholder={
                    selectedCaseId
                      ? `Search case ${selectedCaseId}...`
                      : "Search workspace..."
                  }
                  value={searchQuery}
                  onChange={(e) => {
                    const val = e.target.value;
                    setSearchQuery(val);
                    if (!val.trim()) {
                      setSearchResults(null);
                      setSearchError(null);
                    }
                  }}
                  aria-label="Case-scoped search"
                />
                <button type="submit" className="btn" disabled={searching}>
                  {searching ? "..." : "Search"}
                </button>
              </form>

              {searchResults !== null || searchError ? (
                <div
                  className="card"
                  style={{
                    position: "absolute",
                    top: "calc(100% + 6px)",
                    right: 0,
                    width: 380,
                    maxHeight: 340,
                    overflowY: "auto",
                    zIndex: 60,
                    padding: 12,
                    boxShadow: "var(--shadow-card-hover)",
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      marginBottom: 8,
                    }}
                  >
                    <strong style={{ fontSize: "0.85rem" }}>
                      Search Results {selectedCaseId ? `(${selectedCaseId})` : ""}
                    </strong>
                    <button
                      type="button"
                      className="btn"
                      style={{ padding: "2px 8px", fontSize: "0.75rem" }}
                      onClick={() => {
                        setSearchResults(null);
                        setSearchError(null);
                      }}
                    >
                      Close
                    </button>
                  </div>
                  {searchError ? (
                    <div className="muted" style={{ fontSize: "0.85rem" }}>
                      {searchError}
                    </div>
                  ) : searchResults && searchResults.length === 0 ? (
                    <div className="muted" style={{ fontSize: "0.85rem" }}>
                      No permitted results found
                    </div>
                  ) : (
                    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                      {searchResults?.map((item, idx) => (
                        <Link
                          key={`${item.result_type}-${item.case_id}-${item.document_id ?? idx}`}
                          href={item.link || "/documents"}
                          onClick={() => setSearchResults(null)}
                          style={{
                            display: "block",
                            padding: 8,
                            borderRadius: "var(--radius-sm)",
                            border: "1px solid var(--border-light)",
                            background: "var(--bg)",
                            textDecoration: "none",
                          }}
                        >
                          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                            <span className="badge">{item.result_type}</span>
                            <strong style={{ fontSize: "0.85rem", color: "var(--text-heading)" }}>
                              {item.title}
                            </strong>
                          </div>
                          <div className="muted" style={{ fontSize: "0.78rem", marginTop: 2 }}>
                            {item.case_id} · {item.snippet}
                          </div>
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              ) : null}
            </div>

            <div className="filter-select-wrapper">
              <label htmlFor="demo-user-select" className="muted" style={{ fontSize: "0.78rem" }}>
                Demo User:
              </label>
              <select
                id="demo-user-select"
                className="select-control"
                value={selectedUserId}
                onChange={(e) => setSelectedUserId(e.target.value)}
              >
                {demoUsers.length > 0 ? (
                  demoUsers.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.full_name} ({u.firm_name} · {u.firm_role})
                    </option>
                  ))
                ) : (
                  <option value={selectedUserId}>{selectedUserId}</option>
                )}
              </select>
            </div>

            {isAuthenticated ? (
              <div className="btn-row" style={{ gap: 6 }}>
                <span className="badge" title="Authenticated via local session">
                  Local: {identity?.user.full_name ?? selectedUserId}
                </span>
                <button type="button" className="btn" onClick={() => void logout()}>
                  Sign Out
                </button>
              </div>
            ) : (
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setAuthError(null);
                  setShowSignIn(true);
                }}
              >
                Sign In
              </button>
            )}
          </div>
        </header>

        {showSignIn ? (
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Local Sign In"
            style={{
              position: "fixed",
              inset: 0,
              background: "rgba(15, 23, 21, 0.35)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              zIndex: 80,
              padding: 16,
            }}
          >
            <form
              onSubmit={handleLoginSubmit}
              className="card"
              style={{ width: "100%", maxWidth: 380, margin: 0 }}
            >
              <h3 style={{ marginTop: 0 }}>Sign In (Local Account)</h3>
              {authError ? (
                <div className="notice-banner" style={{ marginBottom: 10 }}>
                  {authError}
                </div>
              ) : null}
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <input
                  type="email"
                  className="input-control"
                  placeholder="Email address"
                  value={loginEmail}
                  onChange={(e) => setLoginEmail(e.target.value)}
                  required
                />
                <input
                  type="password"
                  className="input-control"
                  placeholder="Password"
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                  required
                />
              </div>
              <div className="btn-row" style={{ marginTop: 14, justifyContent: "flex-end" }}>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setShowSignIn(false)}
                  disabled={authSubmitting}
                >
                  Cancel
                </button>
                <button type="submit" className="btn primary" disabled={authSubmitting}>
                  {authSubmitting ? "Signing In..." : "Sign In"}
                </button>
              </div>
            </form>
          </div>
        ) : null}

        <main className="content animate-fade-in-up">{children}</main>
      </div>
    </div>
  );
}
