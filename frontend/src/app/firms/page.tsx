"use client";

import React, { useCallback, useEffect, useState } from "react";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/StateBlocks";
import { useWorkspace } from "@/components/workspace/WorkspaceProvider";
import { workspaceApi } from "@/lib/api/client";
import type { CaseDetail, Firm } from "@/lib/types/workspace";

export default function FirmsAndCasesPage() {
  const { selectedUserId, identity, selectedCaseId, refresh } = useWorkspace();
  const [firms, setFirms] = useState<Firm[]>([]);
  const [caseDetail, setCaseDetail] = useState<CaseDetail | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Invite form state
  const [showInviteForm, setShowInviteForm] = useState(false);
  const [inviteName, setInviteName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"partner" | "editor" | "invited_reviewer">(
    "invited_reviewer"
  );
  const [inviteCaseId, setInviteCaseId] = useState<string>("");
  const [inviteHours, setInviteHours] = useState<number>(48);

  // Create case form state
  const [showCaseForm, setShowCaseForm] = useState(false);
  const [caseTitle, setCaseTitle] = useState("");
  const [clientName, setClientName] = useState("");
  const [isRestricted, setIsRestricted] = useState(false);

  // Case access manager state
  const [grantUserId, setGrantUserId] = useState("");
  const [grantRole, setGrantRole] = useState<"partner" | "editor" | "invited_reviewer">("editor");

  const isPartner = identity?.user.firm_role === "partner";

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await workspaceApi.listFirms(selectedUserId);
      setFirms(data);
      if (selectedCaseId) {
        const detail = await workspaceApi.getCaseDetail(selectedUserId, selectedCaseId);
        setCaseDetail(detail);
      } else {
        setCaseDetail(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load firms.");
    } finally {
      setLoading(false);
    }
  }, [selectedUserId, selectedCaseId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreateInvite = async (e: React.FormEvent, firmId: string) => {
    e.preventDefault();
    setNotice(null);
    setError(null);
    try {
      const inv = await workspaceApi.createInvitation(selectedUserId, firmId, {
        full_name: inviteName,
        email: inviteEmail,
        role: inviteRole,
        case_id: inviteCaseId || null,
        expires_in_hours: inviteHours,
      });
      setNotice(`Invitation created for ${inv.full_name} (token: ${inv.token}).`);
      setInviteName("");
      setInviteEmail("");
      setShowInviteForm(false);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create invitation.");
    }
  };

  const handleAcceptInvite = async (token: string) => {
    setNotice(null);
    setError(null);
    try {
      const acceptedUser = await workspaceApi.acceptInvitation(token);
      setNotice(
        `Invitation accepted! ${acceptedUser.full_name} (${acceptedUser.id}) is now active in the Demo User selector.`
      );
      refresh();
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to accept invitation.");
    }
  };

  const handleCreateCase = async (e: React.FormEvent, firmId: string) => {
    e.preventDefault();
    setNotice(null);
    setError(null);
    try {
      const created = await workspaceApi.createCase(selectedUserId, firmId, {
        title: caseTitle,
        client_name: clientName,
        is_restricted: isRestricted,
      });
      setNotice(`Created case ${created.id} — ${created.title}.`);
      setCaseTitle("");
      setClientName("");
      setIsRestricted(false);
      setShowCaseForm(false);
      refresh();
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create case.");
    }
  };

  const handleChangeFirmRole = async (firmId: string, userId: string, role: string) => {
    setNotice(null);
    setError(null);
    try {
      const updated = await workspaceApi.updateFirmMemberRole(selectedUserId, firmId, userId, role);
      setNotice(`Updated ${updated.full_name} firm role to ${updated.role}.`);
      refresh();
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to change role.");
    }
  };

  const handleCaseMemberUpdate = async (
    userId: string,
    role: string,
    invitationStatus: "accepted" | "revoked"
  ) => {
    if (!selectedCaseId) return;
    setNotice(null);
    setError(null);
    try {
      const updated = await workspaceApi.upsertCaseMember(selectedUserId, selectedCaseId, {
        user_id: userId,
        role,
        invitation_status: invitationStatus,
      });
      setNotice(
        `Updated ${updated.full_name} access on ${selectedCaseId}: ${updated.role} (${updated.invitation_status}).`
      );
      refresh();
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update case membership.");
    }
  };

  return (
    <div>
      <div className="page-header">
        <h1>Firms &amp; Cases</h1>
        <p>Firm memberships, single-use invitations, client matters, and server-enforced case boundaries.</p>
      </div>

      {notice ? <div className="notice-banner">{notice}</div> : null}
      {loading ? <LoadingBlock label="Loading firm directory..." /> : null}
      {error ? <ErrorBlock message={error} /> : null}
      {!loading && !error && firms.length === 0 ? (
        <EmptyBlock title="No firm found" description="The selected user has no firm membership." />
      ) : null}

      {firms.map((firm) => (
        <div key={firm.id} className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
            <div>
              <h2 style={{ marginBottom: 4 }}>{firm.name}</h2>
              <span className="muted">
                ID: <span className="mono">{firm.id}</span> · Location: {firm.city ?? "Unspecified"}
              </span>
            </div>
            <div className="btn-row">
              <button
                type="button"
                className="btn"
                disabled={!isPartner}
                title={isPartner ? "Invite a new member" : "Partner role required"}
                onClick={() => {
                  setShowInviteForm((v) => !v);
                  setShowCaseForm(false);
                }}
              >
                {showInviteForm ? "Close Invite Form" : "Invite Member"}
              </button>
              <button
                type="button"
                className="btn primary"
                disabled={!isPartner}
                title={isPartner ? "Create a new legal case" : "Partner role required"}
                onClick={() => {
                  setShowCaseForm((v) => !v);
                  setShowInviteForm(false);
                }}
              >
                {showCaseForm ? "Close Case Form" : "Create Case"}
              </button>
            </div>
          </div>

          {!isPartner ? (
            <p className="muted" style={{ marginTop: 10 }}>
              Note: Firm invitations, case creation, and role changes require the <strong>partner</strong> role.
            </p>
          ) : null}

          {showInviteForm ? (
            <form
              onSubmit={(e) => handleCreateInvite(e, firm.id)}
              className="notice-banner"
              style={{ marginTop: 14 }}
            >
              <h3 style={{ marginBottom: 10 }}>New Single-Use Invitation</h3>
              <div className="grid-3">
                <input
                  type="text"
                  className="input-control"
                  placeholder="Full name (e.g. Riya Patel)"
                  value={inviteName}
                  onChange={(e) => setInviteName(e.target.value)}
                  required
                />
                <input
                  type="email"
                  className="input-control"
                  placeholder="Email (e.g. riya@reviewer.example)"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  required
                />
                <select
                  className="select-control"
                  value={inviteRole}
                  onChange={(e) =>
                    setInviteRole(e.target.value as "partner" | "editor" | "invited_reviewer")
                  }
                >
                  <option value="invited_reviewer">invited_reviewer</option>
                  <option value="editor">editor</option>
                  <option value="partner">partner</option>
                </select>
                <select
                  className="select-control"
                  value={inviteCaseId}
                  onChange={(e) => setInviteCaseId(e.target.value)}
                >
                  <option value="">Firm-wide only (no initial case)</option>
                  {firm.cases.map((c) => (
                    <option key={c.id} value={c.id}>
                      Attach to {c.id} — {c.title}
                    </option>
                  ))}
                </select>
                <select
                  className="select-control"
                  value={inviteHours}
                  onChange={(e) => setInviteHours(Number(e.target.value))}
                >
                  <option value={48}>Expires in 48 hours</option>
                  <option value={1}>Expires in 1 hour</option>
                  <option value={-1}>Already expired (test expiry)</option>
                </select>
                <button type="submit" className="btn primary">
                  Send Invitation
                </button>
              </div>
            </form>
          ) : null}

          {showCaseForm ? (
            <form
              onSubmit={(e) => handleCreateCase(e, firm.id)}
              className="notice-banner"
              style={{ marginTop: 14 }}
            >
              <h3 style={{ marginBottom: 10 }}>Create New Case</h3>
              <div className="grid-3">
                <input
                  type="text"
                  className="input-control"
                  placeholder="Case title"
                  value={caseTitle}
                  onChange={(e) => setCaseTitle(e.target.value)}
                  required
                />
                <input
                  type="text"
                  className="input-control"
                  placeholder="Client name"
                  value={clientName}
                  onChange={(e) => setClientName(e.target.value)}
                  required
                />
                <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.875rem" }}>
                  <input
                    type="checkbox"
                    checked={isRestricted}
                    onChange={(e) => setIsRestricted(e.target.checked)}
                  />
                  Restricted access matter
                </label>
              </div>
              <div style={{ marginTop: 10 }}>
                <button type="submit" className="btn primary">
                  Create Matter
                </button>
              </div>
            </form>
          ) : null}

          <div className="grid-2" style={{ marginTop: 16 }}>
            <div>
              <h3>Firm Team Members</h3>
              <table className="table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Role</th>
                    <th>Change Role</th>
                  </tr>
                </thead>
                <tbody>
                  {firm.members.map((m) => (
                    <tr key={m.user_id}>
                      <td>
                        <strong>{m.full_name}</strong>
                        <div className="muted mono">{m.email}</div>
                      </td>
                      <td>
                        <span className="badge">{m.role}</span>
                      </td>
                      <td>
                        <select
                          className="select-control"
                          value={m.role}
                          disabled={!isPartner}
                          aria-label={`Change role for ${m.full_name}`}
                          onChange={(e) => handleChangeFirmRole(firm.id, m.user_id, e.target.value)}
                        >
                          <option value="partner">partner</option>
                          <option value="editor">editor</option>
                          <option value="invited_reviewer">invited_reviewer</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div>
              <h3>Accessible Cases in This Firm</h3>
              {firm.cases.length === 0 ? (
                <p className="muted">No cases visible to the current user.</p>
              ) : (
                <table className="table">
                  <thead>
                    <tr>
                      <th>Case</th>
                      <th>Client</th>
                      <th>Your Role</th>
                    </tr>
                  </thead>
                  <tbody>
                    {firm.cases.map((c) => (
                      <tr key={c.id}>
                        <td>
                          <strong>{c.title}</strong>
                          <div className="mono muted">{c.id}</div>
                          {c.is_restricted ? <span className="badge warn">Restricted</span> : null}
                        </td>
                        <td>{c.client_name}</td>
                        <td>
                          <span className="badge success">{c.user_role}</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>

          {firm.invitations.length > 0 ? (
            <div style={{ marginTop: 18 }}>
              <h3>Single-Use Invitations ({firm.invitations.length})</h3>
              <table className="table">
                <thead>
                  <tr>
                    <th>Invitee</th>
                    <th>Role &amp; Case</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {firm.invitations.map((inv) => (
                    <tr key={inv.id}>
                      <td>
                        <strong>{inv.full_name}</strong>
                        <div className="mono muted">{inv.email}</div>
                      </td>
                      <td>
                        <span className="badge">{inv.role}</span>{" "}
                        <span className="mono muted">{inv.case_id ?? "Firm-wide"}</span>
                      </td>
                      <td>
                        <span
                          className={`badge ${
                            inv.status === "accepted"
                              ? "success"
                              : inv.status === "expired"
                              ? "danger"
                              : "warn"
                          }`}
                        >
                          {inv.status}
                        </span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn"
                          onClick={() => handleAcceptInvite(inv.token)}
                        >
                          Simulate Accept
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}

          {caseDetail ? (
            <div style={{ marginTop: 18 }}>
              <h3>
                Active Case Team — {caseDetail.case.id} ({caseDetail.case.title})
              </h3>
              <table className="table">
                <thead>
                  <tr>
                    <th>Member</th>
                    <th>Case Role</th>
                    <th>Access Status</th>
                    <th>Manage</th>
                  </tr>
                </thead>
                <tbody>
                  {caseDetail.members.map((cm) => (
                    <tr key={cm.user_id}>
                      <td>
                        <strong>{cm.full_name}</strong>
                        <div className="mono muted">{cm.email}</div>
                      </td>
                      <td>
                        <span className="badge">{cm.role}</span>
                      </td>
                      <td>
                        <span
                          className={`badge ${
                            cm.invitation_status === "accepted" ? "success" : "danger"
                          }`}
                        >
                          {cm.invitation_status}
                        </span>
                      </td>
                      <td>
                        {cm.invitation_status === "accepted" ? (
                          <button
                            type="button"
                            className="btn"
                            disabled={!isPartner || cm.user_id === selectedUserId}
                            onClick={() =>
                              handleCaseMemberUpdate(cm.user_id, cm.role, "revoked")
                            }
                          >
                            Revoke Access
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="btn primary"
                            disabled={!isPartner}
                            onClick={() =>
                              handleCaseMemberUpdate(cm.user_id, cm.role, "accepted")
                            }
                          >
                            Restore Access
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              {isPartner ? (
                <div className="btn-row" style={{ marginTop: 10 }}>
                  <select
                    className="select-control"
                    value={grantUserId}
                    onChange={(e) => setGrantUserId(e.target.value)}
                  >
                    <option value="">Add/update firm member on case...</option>
                    {firm.members.map((m) => (
                      <option key={m.user_id} value={m.user_id}>
                        {m.full_name} ({m.user_id})
                      </option>
                    ))}
                  </select>
                  <select
                    className="select-control"
                    value={grantRole}
                    onChange={(e) =>
                      setGrantRole(e.target.value as "partner" | "editor" | "invited_reviewer")
                    }
                  >
                    <option value="editor">editor</option>
                    <option value="partner">partner</option>
                    <option value="invited_reviewer">invited_reviewer</option>
                  </select>
                  <button
                    type="button"
                    className="btn"
                    disabled={!grantUserId}
                    onClick={() => handleCaseMemberUpdate(grantUserId, grantRole, "accepted")}
                  >
                    Assign to Case
                  </button>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      ))}
    </div>
  );
}
