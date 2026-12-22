"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { workspaceApi } from "@/lib/api/client";
import { DEFAULT_DEMO_USER_ID } from "@/lib/config/env";
import type { CaseSummary, CurrentIdentity, DemoUser } from "@/lib/types/workspace";

const AUTH_TOKEN_KEY = "vaidh_auth_token";
const DEMO_USER_KEY = "vaidh_demo_user_id";

interface WorkspaceContextValue {
  demoUsers: DemoUser[];
  selectedUserId: string;
  setSelectedUserId: (id: string) => void;
  identity: CurrentIdentity | null;
  selectedCaseId: string;
  setSelectedCaseId: (id: string) => void;
  selectedCase: CaseSummary | null;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [demoUsers, setDemoUsers] = useState<DemoUser[]>([]);
  const [selectedUserId, setSelectedUserIdState] = useState<string>(DEFAULT_DEMO_USER_ID);
  const [identity, setIdentity] = useState<CurrentIdentity | null>(null);
  const [selectedCaseId, setSelectedCaseId] = useState<string>("");
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async (userId: string) => {
    setLoading(true);
    setError(null);
    try {
      const [users, me] = await Promise.all([
        workspaceApi.listDemoUsers(),
        workspaceApi.getMe(userId),
      ]);
      setDemoUsers(users);
      setIdentity(me);
      setSelectedUserIdState(me.user.id);
      setSelectedCaseId((prev) => {
        if (prev && me.accessible_cases.some((c) => c.id === prev)) {
          return prev;
        }
        return me.accessible_cases[0]?.id ?? "";
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect to workspace API.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const hasToken =
      typeof window !== "undefined" && Boolean(window.localStorage.getItem(AUTH_TOKEN_KEY));
    const savedUser =
      typeof window !== "undefined" ? window.localStorage.getItem(DEMO_USER_KEY) : null;
    const initialUser = savedUser || DEFAULT_DEMO_USER_ID;
    setIsAuthenticated(hasToken);
    setSelectedUserIdState(initialUser);
    void loadWorkspace(initialUser);
  }, [loadWorkspace]);

  const setSelectedUserId = useCallback(
    (id: string) => {
      setSelectedUserIdState(id);
      setIsAuthenticated(false);
      if (typeof window !== "undefined") {
        window.localStorage.removeItem(AUTH_TOKEN_KEY);
        window.localStorage.setItem(DEMO_USER_KEY, id);
      }
      void loadWorkspace(id);
    },
    [loadWorkspace]
  );

  const login = useCallback(
    async (email: string, password: string) => {
      const session = await workspaceApi.login(email, password);
      if (typeof window !== "undefined") {
        window.localStorage.setItem(AUTH_TOKEN_KEY, session.access_token);
        window.localStorage.setItem(DEMO_USER_KEY, session.user.id);
      }
      setIsAuthenticated(true);
      setSelectedUserIdState(session.user.id);
      await loadWorkspace(session.user.id);
    },
    [loadWorkspace]
  );

  const logout = useCallback(async () => {
    try {
      await workspaceApi.logout();
    } catch {
      // Ignore logout API errors (e.g., expired token) and clear local session
    }
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(AUTH_TOKEN_KEY);
    }
    setIsAuthenticated(false);
    await loadWorkspace(selectedUserId);
  }, [loadWorkspace, selectedUserId]);

  const selectedCase =
    identity?.accessible_cases.find((c) => c.id === selectedCaseId) ?? null;

  return (
    <WorkspaceContext.Provider
      value={{
        demoUsers,
        selectedUserId,
        setSelectedUserId,
        identity,
        selectedCaseId,
        setSelectedCaseId,
        selectedCase,
        isAuthenticated,
        login,
        logout,
        loading,
        error,
        refresh: () => void loadWorkspace(selectedUserId),
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace(): WorkspaceContextValue {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used within WorkspaceProvider");
  }
  return ctx;
}
