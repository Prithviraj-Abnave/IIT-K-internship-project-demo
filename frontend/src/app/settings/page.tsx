"use client";

import React, { useEffect, useState } from "react";
import { ErrorBlock, LoadingBlock } from "@/components/ui/StateBlocks";
import { type ThemePreference, useWorkspace } from "@/components/workspace/WorkspaceProvider";
import { workspaceApi } from "@/lib/api/client";

type ThemeOptionConfig = {
  id: ThemePreference;
  label: string;
  icon: React.ReactNode;
};

function ThemePreviewPane({ variant }: { variant: "light" | "dark" }) {
  return (
    <div className={`theme-preview-pane ${variant}`} aria-hidden="true">
      <div className="theme-preview-sidebar">
        <div className="theme-preview-bar accent" style={{ width: "65%" }} />
        <div className="theme-preview-bar muted" style={{ width: "85%", marginTop: 4 }} />
        <div className="theme-preview-bar" style={{ width: "70%" }} />
        <div className="theme-preview-bar muted" style={{ width: "78%" }} />
      </div>
      <div className="theme-preview-main">
        <div className="theme-preview-topbar">
          <div className="theme-preview-bar" style={{ width: "36%" }} />
          <div className="theme-preview-bar accent" style={{ width: "18%" }} />
        </div>
        <div className="theme-preview-body">
          <div className="theme-preview-card">
            <div className="theme-preview-bar accent" style={{ width: "44%" }} />
            <div className="theme-preview-bar" style={{ width: "90%" }} />
          </div>
          <div className="theme-preview-card">
            <div className="theme-preview-bar" style={{ width: "76%" }} />
            <div className="theme-preview-bar muted" style={{ width: "58%" }} />
          </div>
        </div>
      </div>
    </div>
  );
}

const THEME_OPTIONS: ThemeOptionConfig[] = [
  {
    id: "light",
    label: "Light",
    icon: (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
      </svg>
    ),
  },
  {
    id: "dark",
    label: "Dark",
    icon: (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
      </svg>
    ),
  },
  {
    id: "system",
    label: "System",
    icon: (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="2" y="3" width="20" height="14" rx="2" ry="2" />
        <line x1="8" y1="21" x2="16" y2="21" />
        <line x1="12" y1="17" x2="12" y2="21" />
      </svg>
    ),
  },
];

export default function SettingsPage() {
  const { demoUsers, identity, themePreference, resolvedTheme, setThemePreference } =
    useWorkspace();
  const [health, setHealth] = useState<{
    status: string;
    database: string;
    environment: string;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    workspaceApi
      .getHealth()
      .then((data) => setHealth(data))
      .catch((err) => setError(err instanceof Error ? err.message : "Health check failed"))
      .finally(() => setLoading(false));
  }, []);

  const activeModeLabel = resolvedTheme === "dark" ? "Dark" : "Light";

  return (
    <div>
      <div className="page-header">
        <h1>Settings &amp; Access Boundaries</h1>
        <p>Appearance preferences, prototype configuration, database health, and demo accounts.</p>
      </div>

      <section className="card" aria-labelledby="appearance-heading">
        <div className="theme-card-header">
          <div>
            <h2 id="appearance-heading">Appearance &amp; Theme</h2>
            <p className="muted" style={{ margin: 0 }}>
              Choose the color mode for the workspace.
            </p>
          </div>
          <span className="badge success">
            Active: {activeModeLabel}
            {themePreference === "system" ? " (System)" : ""}
          </span>
        </div>

        <div className="theme-grid" role="radiogroup" aria-label="Workspace theme">
          {THEME_OPTIONS.map((option) => {
            const isSelected = themePreference === option.id;
            return (
              <button
                key={option.id}
                type="button"
                role="radio"
                aria-checked={isSelected}
                className={`theme-option${isSelected ? " is-active" : ""}`}
                onClick={() => setThemePreference(option.id)}
              >
                <div className="theme-preview">
                  {option.id === "system" ? (
                    <>
                      <ThemePreviewPane variant="light" />
                      <div className="theme-preview-split-divider" aria-hidden="true" />
                      <ThemePreviewPane variant="dark" />
                    </>
                  ) : (
                    <ThemePreviewPane variant={option.id} />
                  )}
                </div>

                <div className="theme-option-meta">
                  <span className="theme-option-title">
                    {option.icon}
                    {option.label}
                  </span>
                  <span className="theme-check" aria-hidden="true">
                    {isSelected ? (
                      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round">
                        <polyline points="20 6 9 17 4 12" />
                      </svg>
                    ) : null}
                  </span>
                </div>
              </button>
            );
          })}
        </div>

        <p className="theme-footnote">
          Preference is saved locally in this browser and synced across open workspace tabs.
        </p>
      </section>

      <div className="card">
        <h2>Backend &amp; PostgreSQL Health</h2>
        {loading ? <LoadingBlock label="Checking backend health..." /> : null}
        {error ? <ErrorBlock message={error} /> : null}
        {health ? (
          <p>
            API: <span className="badge success">{health.status}</span> · Database:{" "}
            <span className="badge success">{health.database}</span> · Environment:{" "}
            <span className="badge">{health.environment}</span>
          </p>
        ) : null}
      </div>

      <div className="card">
        <h2>Local Demo Accounts</h2>
        <p className="muted">
          Active user: <strong>{identity?.user.full_name ?? "None"}</strong>. These credentials
          are local-only prototype accounts and must not be used in production.
        </p>
        <table className="table">
          <thead>
            <tr>
              <th>User ID</th>
              <th>Name</th>
              <th>Firm</th>
              <th>Role</th>
              <th>Demo Password Label</th>
            </tr>
          </thead>
          <tbody>
            {demoUsers.map((u) => (
              <tr key={u.id}>
                <td className="mono">{u.id}</td>
                <td>{u.full_name}</td>
                <td>{u.firm_name}</td>
                <td>
                  <span className="badge">{u.firm_role}</span>
                </td>
                <td className="mono">{u.demo_password_label}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
