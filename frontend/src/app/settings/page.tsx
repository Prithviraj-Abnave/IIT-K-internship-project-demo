"use client";

import React, { useEffect, useState } from "react";
import { ErrorBlock, LoadingBlock } from "@/components/ui/StateBlocks";
import { useWorkspace } from "@/components/workspace/WorkspaceProvider";
import { workspaceApi } from "@/lib/api/client";

export default function SettingsPage() {
  const { demoUsers, identity } = useWorkspace();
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

  return (
    <div>
      <div className="page-header">
        <h1>Settings &amp; Access Boundaries</h1>
        <p>Local prototype configuration, database health, and demo account reference.</p>
      </div>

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
