"use client";

import React, { useCallback, useEffect, useState } from "react";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/StateBlocks";
import { useWorkspace } from "@/components/workspace/WorkspaceProvider";
import { ApiError, getDocumentInlineFileUrl, workspaceApi } from "@/lib/api/client";
import type { CaseDetail, DocumentItem, DocumentPreview, Folder } from "@/lib/types/workspace";

const KNOWN_CASE_IDS = ["A-ACQ-001", "A-RESTRICTED-002", "B-MATTER-001"];

interface FolderNode {
  folder: Folder;
  depth: number;
  label: string;
}

function buildFolderHierarchy(folders: Folder[]): FolderNode[] {
  const byParent = new Map<string, Folder[]>();
  const idSet = new Set(folders.map((f) => f.id));

  for (const folder of folders) {
    const parentKey =
      folder.parent_folder_id && idSet.has(folder.parent_folder_id)
        ? folder.parent_folder_id
        : "";
    const list = byParent.get(parentKey) ?? [];
    list.push(folder);
    byParent.set(parentKey, list);
  }

  const result: FolderNode[] = [];
  const visited = new Set<string>();

  const visit = (parentId: string, depth: number) => {
    const children = byParent.get(parentId) ?? [];
    for (const child of children) {
      if (visited.has(child.id)) continue;
      visited.add(child.id);
      const prefix = depth > 0 ? `${"— ".repeat(depth)}` : "";
      result.push({ folder: child, depth, label: `${prefix}${child.name}` });
      visit(child.id, depth + 1);
    }
  };

  visit("", 0);
  return result;
}

export default function CaseDocumentsPage() {
  const { selectedUserId, selectedCaseId, identity } = useWorkspace();
  const [targetCaseId, setTargetCaseId] = useState<string>(selectedCaseId);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<{ status?: number; message: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Upload & folder creation
  const [showUpload, setShowUpload] = useState(false);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadFolderId, setUploadFolderId] = useState("");
  const [newFolderName, setNewFolderName] = useState("");
  const [newFolderParentId, setNewFolderParentId] = useState("");

  // Preview & inline rename/move
  const [preview, setPreview] = useState<DocumentPreview | null>(null);
  const [previewMode, setPreviewMode] = useState<"text" | "pdf">("text");
  const [editingDoc, setEditingDoc] = useState<DocumentItem | null>(null);
  const [renameTitle, setRenameTitle] = useState("");
  const [moveFolderId, setMoveFolderId] = useState("");

  useEffect(() => {
    if (selectedCaseId) {
      setTargetCaseId(selectedCaseId);
    }
  }, [selectedCaseId]);

  const loadCase = useCallback(async () => {
    if (!targetCaseId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await workspaceApi.getCaseDetail(selectedUserId, targetCaseId);
      setDetail(data);
    } catch (err) {
      setDetail(null);
      if (err instanceof ApiError) {
        setError({ status: err.status, message: err.message });
      } else {
        setError({ message: err instanceof Error ? err.message : "Failed to load case." });
      }
    } finally {
      setLoading(false);
    }
  }, [selectedUserId, targetCaseId]);

  useEffect(() => {
    void loadCase();
  }, [loadCase]);

  const canMutateDocs =
    detail?.case.user_role === "partner" || detail?.case.user_role === "editor";

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile || !detail) return;
    setNotice(null);
    setError(null);
    try {
      const doc = await workspaceApi.uploadDocument(
        selectedUserId,
        detail.case.id,
        uploadFile,
        uploadTitle || undefined,
        uploadFolderId || undefined
      );
      setNotice(`Uploaded '${doc.file_name}' (${doc.id}).`);
      setUploadFile(null);
      setUploadTitle("");
      setShowUpload(false);
      await loadCase();
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : "Upload failed." });
    }
  };

  const handleCreateFolder = async () => {
    if (!newFolderName.trim() || !detail) return;
    setNotice(null);
    setError(null);
    try {
      const folder = await workspaceApi.createFolder(
        selectedUserId,
        detail.case.id,
        newFolderName.trim(),
        newFolderParentId || null
      );
      setNotice(`Created folder '${folder.name}'.`);
      setNewFolderName("");
      setNewFolderParentId("");
      await loadCase();
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : "Folder creation failed." });
    }
  };

  const handlePreview = async (docId: string, versionNumber?: number) => {
    setError(null);
    try {
      const data = await workspaceApi.previewDocument(selectedUserId, docId, versionNumber);
      setPreview(data);
      setPreviewMode("text");
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : "Preview failed." });
    }
  };

  const handleActivateReplacement = async (doc: DocumentItem, versionNumber = 2) => {
    setNotice(null);
    setError(null);
    try {
      const updated = await workspaceApi.activateReplacementVersion(
        selectedUserId,
        doc.id,
        versionNumber
      );
      setNotice(`Activated v${versionNumber} replacement for '${updated.title}'.`);
      await loadCase();
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : "Activation failed." });
    }
  };

  const handleDownload = async (doc: DocumentItem) => {
    setError(null);
    try {
      await workspaceApi.downloadDocument(selectedUserId, doc.id, doc.file_name);
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : "Download failed." });
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingDoc) return;
    setNotice(null);
    setError(null);
    try {
      const updated = await workspaceApi.updateDocument(selectedUserId, editingDoc.id, {
        title: renameTitle,
        folder_id: moveFolderId,
      });
      setNotice(`Updated '${updated.title}'.`);
      setEditingDoc(null);
      await loadCase();
    } catch (err) {
      setError({ message: err instanceof Error ? err.message : "Update failed." });
    }
  };

  const caseButtons = Array.from(
    new Set([...KNOWN_CASE_IDS, ...(identity?.accessible_cases.map((c) => c.id) ?? [])])
  );

  const filteredDocs =
    detail?.documents.filter(
      (d) =>
        d.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
        d.file_name.toLowerCase().includes(searchQuery.toLowerCase())
    ) ?? [];

  const folderNameMap = new Map(detail?.folders.map((f) => [f.id, f.name]) ?? []);
  const folderHierarchy = buildFolderHierarchy(detail?.folders ?? []);

  return (
    <div>
      <div className="page-header">
        <h1>Case Workspace &amp; Documents</h1>
        <p>
          Inspect case folders, upload source files, preview extracted text, download, rename, and move documents.
        </p>
      </div>

      {notice ? <div className="notice-banner">{notice}</div> : null}

      <div className="card">
        <div className="btn-row" style={{ justifyContent: "space-between" }}>
          <div className="btn-row">
            <span className="muted">Verify Case Boundary:</span>
            {caseButtons.map((cid) => (
              <button
                key={cid}
                type="button"
                className={`btn${targetCaseId === cid ? " primary" : ""}`}
                onClick={() => {
                  setPreview(null);
                  setTargetCaseId(cid);
                }}
              >
                {cid}
              </button>
            ))}
          </div>
          <div className="btn-row">
            <input
              type="search"
              className="input-control"
              placeholder="Filter documents..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Filter documents"
            />
            <button
              type="button"
              className="btn primary"
              disabled={!canMutateDocs}
              title={canMutateDocs ? "Upload a file into this case" : "Editor or Partner role required"}
              onClick={() => setShowUpload((v) => !v)}
            >
              {showUpload ? "Cancel Upload" : "Upload File"}
            </button>
          </div>
        </div>

        {showUpload && detail ? (
          <form onSubmit={handleUpload} className="notice-banner" style={{ marginTop: 14 }}>
            <div className="grid-3">
              <input
                type="file"
                className="input-control"
                onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                required
              />
              <input
                type="text"
                className="input-control"
                placeholder="Document title (optional)"
                value={uploadTitle}
                onChange={(e) => setUploadTitle(e.target.value)}
              />
              <select
                className="select-control"
                value={uploadFolderId}
                onChange={(e) => setUploadFolderId(e.target.value)}
              >
                <option value="">Default folder</option>
                {folderHierarchy.map(({ folder, label }) => (
                  <option key={folder.id} value={folder.id}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div style={{ marginTop: 10 }}>
              <button type="submit" className="btn primary" disabled={!uploadFile}>
                Submit Upload
              </button>
            </div>
          </form>
        ) : null}
      </div>

      {loading ? <LoadingBlock label={`Loading case ${targetCaseId}...`} /> : null}

      {error ? (
        <ErrorBlock
          title={error.status === 403 ? "Access Denied (403 Forbidden)" : "Case / Document Error"}
          message={error.message}
        />
      ) : null}

      {!loading && !error && !detail ? (
        <EmptyBlock title="No case selected" description="Select a case to view its documents." />
      ) : null}

      {detail ? (
        <>
          <div className="grid-3">
            <div className="card">
              <h3>Case Context</h3>
              <p>
                <strong>{detail.case.title}</strong>
              </p>
              <p className="muted">
                Client: {detail.case.client_name} · Role:{" "}
                <span className="badge">{detail.case.user_role}</span>
              </p>
            </div>
            <div className="card">
              <h3>Folders ({detail.folders.length})</h3>
              {folderHierarchy.map(({ folder, depth }) => (
                <div
                  key={folder.id}
                  className="muted"
                  style={{ paddingLeft: depth * 18 }}
                >
                  {depth > 0 ? "↳ 📁 " : "📁 "}
                  {folder.name}
                </div>
              ))}
              {canMutateDocs ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
                  <div className="btn-row">
                    <input
                      type="text"
                      className="input-control"
                      placeholder="New folder name..."
                      value={newFolderName}
                      onChange={(e) => setNewFolderName(e.target.value)}
                    />
                    <select
                      className="select-control"
                      aria-label="Parent Folder"
                      value={newFolderParentId}
                      onChange={(e) => setNewFolderParentId(e.target.value)}
                    >
                      <option value="">Parent: Root</option>
                      {folderHierarchy.map(({ folder, label }) => (
                        <option key={folder.id} value={folder.id}>
                          {label}
                        </option>
                      ))}
                    </select>
                    <button type="button" className="btn" onClick={handleCreateFolder}>
                      Add Folder
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
            <div className="card">
              <h3>Branches &amp; Reviews</h3>
              <div className="muted">Branches: {detail.branches.length}</div>
              <div className="muted">Review Requests: {detail.review_requests.length}</div>
            </div>
          </div>

          {editingDoc ? (
            <form onSubmit={handleSaveEdit} className="card">
              <h3>Rename / Move Document: {editingDoc.file_name}</h3>
              <div className="grid-3">
                <input
                  type="text"
                  className="input-control"
                  value={renameTitle}
                  onChange={(e) => setRenameTitle(e.target.value)}
                  required
                />
                <select
                  className="select-control"
                  value={moveFolderId}
                  onChange={(e) => setMoveFolderId(e.target.value)}
                >
                  <option value="">Root (unassigned)</option>
                  {folderHierarchy.map(({ folder, label }) => (
                    <option key={folder.id} value={folder.id}>
                      {label}
                    </option>
                  ))}
                </select>
                <div className="btn-row">
                  <button type="submit" className="btn primary">
                    Save Changes
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => setEditingDoc(null)}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            </form>
          ) : null}

          {preview ? (
            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                <div>
                  <h2 style={{ marginBottom: 4 }}>Preview: {preview.title}</h2>
                  <span className="mono muted">
                    {preview.file_name} · v{preview.version_number}
                  </span>
                </div>
                <div className="btn-row">
                  {preview.mime_type === "application/pdf" ? (
                    <>
                      <button
                        type="button"
                        className={`btn${previewMode === "text" ? " primary" : ""}`}
                        onClick={() => setPreviewMode("text")}
                      >
                        Extracted Text
                      </button>
                      <button
                        type="button"
                        className={`btn${previewMode === "pdf" ? " primary" : ""}`}
                        onClick={() => setPreviewMode("pdf")}
                      >
                        Inline PDF / Source Viewer
                      </button>
                    </>
                  ) : null}
                  <button type="button" className="btn" onClick={() => setPreview(null)}>
                    Close Preview
                  </button>
                </div>
              </div>
              {previewMode === "pdf" && preview.mime_type === "application/pdf" ? (
                <iframe
                  src={getDocumentInlineFileUrl(
                    preview.document_id,
                    selectedUserId,
                    preview.version_number
                  )}
                  title={preview.title}
                  style={{
                    width: "100%",
                    height: 520,
                    marginTop: 12,
                    border: "1px solid var(--border-light)",
                    borderRadius: "var(--radius-sm)",
                    background: "var(--bg)",
                  }}
                />
              ) : (
                <div
                  style={{
                    marginTop: 12,
                    maxHeight: 320,
                    overflowY: "auto",
                    padding: 12,
                    background: "var(--bg)",
                    borderRadius: "var(--radius-sm)",
                    border: "1px solid var(--border-light)",
                  }}
                >
                  {preview.paragraphs.map((p, idx) => (
                    <p key={idx} style={{ margin: "0 0 8px", fontSize: "0.875rem" }}>
                      {p}
                    </p>
                  ))}
                </div>
              )}
            </div>
          ) : null}

          <div className="card">
            <h2>Documents ({filteredDocs.length})</h2>
            {filteredDocs.length === 0 ? (
              <p className="muted">No matching documents in this case.</p>
            ) : (
              <table className="table">
                <thead>
                  <tr>
                    <th>Document</th>
                    <th>Folder</th>
                    <th>Versions</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredDocs.map((doc) => {
                    const pendingReplacement = doc.versions.find(
                      (v) => v.status === "pending_replacement_check"
                    );
                    return (
                      <tr key={doc.id}>
                        <td>
                          <strong>{doc.title}</strong>
                          <div className="mono muted">{doc.file_name}</div>
                        </td>
                        <td className="muted">
                          {doc.folder_id ? folderNameMap.get(doc.folder_id) ?? doc.folder_id : "Root"}
                        </td>
                        <td>
                          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                            {doc.versions.map((v) => (
                              <div key={v.id} className="btn-row" style={{ gap: 6 }}>
                                <span className="muted">
                                  v{v.version_number} · <span className="badge">{v.status}</span>
                                </span>
                                <button
                                  type="button"
                                  className="btn"
                                  style={{ padding: "2px 8px", fontSize: "0.75rem" }}
                                  onClick={() => handlePreview(doc.id, v.version_number)}
                                >
                                  Preview v{v.version_number}
                                </button>
                              </div>
                            ))}
                          </div>
                        </td>
                        <td>
                          <div className="btn-row">
                            <button
                              type="button"
                              className="btn"
                              onClick={() => handlePreview(doc.id)}
                            >
                              Preview
                            </button>
                            {pendingReplacement ? (
                              <button
                                type="button"
                                className="btn primary"
                                disabled={!canMutateDocs}
                                onClick={() =>
                                  handleActivateReplacement(doc, pendingReplacement.version_number)
                                }
                              >
                                Activate Replacement (v{pendingReplacement.version_number})
                              </button>
                            ) : null}
                            <button
                              type="button"
                              className="btn"
                              onClick={() => handleDownload(doc)}
                            >
                              Download
                            </button>
                            <button
                              type="button"
                              className="btn"
                              disabled={!canMutateDocs}
                              onClick={() => {
                                setEditingDoc(doc);
                                setRenameTitle(doc.title);
                                setMoveFolderId(doc.folder_id ?? "");
                              }}
                            >
                              Rename / Move
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>

          <div className="grid-2">
            <div className="card">
              <h3>Case Team ({detail.members.length})</h3>
              <ul style={{ paddingLeft: 18, margin: 0 }}>
                {detail.members.map((m) => (
                  <li key={m.user_id}>
                    {m.full_name} — <span className="badge">{m.role}</span>{" "}
                    {m.invitation_status !== "accepted" ? (
                      <span className="badge danger">{m.invitation_status}</span>
                    ) : null}
                  </li>
                ))}
              </ul>
            </div>
            <div className="card">
              <h3>Recent Case Activity</h3>
              {detail.recent_activity.length === 0 ? (
                <p className="muted">No activity recorded yet.</p>
              ) : (
                <ul style={{ paddingLeft: 18, margin: 0 }}>
                  {detail.recent_activity.map((ev) => (
                    <li key={ev.id}>
                      <span className="badge">{ev.event_type}</span> {ev.summary}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
