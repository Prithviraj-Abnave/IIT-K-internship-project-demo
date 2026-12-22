import type { ClauseItem } from "@/lib/types/workspace";

export interface OfflineDraftRecord {
  key: string; // `${userId}:${caseId}:${documentId}:${branchId}`
  caseId: string;
  branchId: string;
  branchName: string;
  documentId: string;
  baseRevisionId: string | null;
  summary: string;
  clauses: ClauseItem[];
  savedAt: string;
  userId: string;
  accessRevoked?: boolean;
}

export function buildOfflineDraftKey(
  userId: string,
  caseId: string,
  documentId: string,
  branchId: string
): string {
  return `${userId}:${caseId}:${documentId}:${branchId}`;
}

const DB_NAME = "vaidh_offline_drafts";
const STORE_NAME = "drafts";
const LS_FALLBACK_KEY = "vaidh_offline_drafts_fallback";

function openDb(): Promise<IDBDatabase | null> {
  if (typeof window === "undefined" || !("indexedDB" in window)) {
    return Promise.resolve(null);
  }
  return new Promise((resolve) => {
    try {
      const req = window.indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME, { keyPath: "key" });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

export async function saveOfflineDraft(record: OfflineDraftRecord): Promise<void> {
  const db = await openDb();
  if (db) {
    await new Promise<void>((resolve) => {
      const tx = db.transaction(STORE_NAME, "readwrite");
      tx.objectStore(STORE_NAME).put(record);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    });
    return;
  }
  try {
    const raw = localStorage.getItem(LS_FALLBACK_KEY);
    const map: Record<string, OfflineDraftRecord> = raw ? JSON.parse(raw) : {};
    map[record.key] = record;
    localStorage.setItem(LS_FALLBACK_KEY, JSON.stringify(map));
  } catch {
    // ignore storage quota errors
  }
}

export async function listOfflineDrafts(caseId?: string): Promise<OfflineDraftRecord[]> {
  const db = await openDb();
  if (db) {
    const all = await new Promise<OfflineDraftRecord[]>((resolve) => {
      const tx = db.transaction(STORE_NAME, "readonly");
      const req = tx.objectStore(STORE_NAME).getAll();
      req.onsuccess = () => resolve((req.result as OfflineDraftRecord[]) ?? []);
      req.onerror = () => resolve([]);
    });
    return caseId ? all.filter((d) => d.caseId === caseId) : all;
  }
  try {
    const raw = localStorage.getItem(LS_FALLBACK_KEY);
    const map: Record<string, OfflineDraftRecord> = raw ? JSON.parse(raw) : {};
    const all = Object.values(map);
    return caseId ? all.filter((d) => d.caseId === caseId) : all;
  } catch {
    return [];
  }
}

export async function removeOfflineDraft(key: string): Promise<void> {
  const db = await openDb();
  if (db) {
    await new Promise<void>((resolve) => {
      const tx = db.transaction(STORE_NAME, "readwrite");
      tx.objectStore(STORE_NAME).delete(key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    });
    return;
  }
  try {
    const raw = localStorage.getItem(LS_FALLBACK_KEY);
    const map: Record<string, OfflineDraftRecord> = raw ? JSON.parse(raw) : {};
    delete map[key];
    localStorage.setItem(LS_FALLBACK_KEY, JSON.stringify(map));
  } catch {
    // ignore
  }
}

