"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { authApi, orgApi, workspaceApi } from "@/lib/api";
import type { Organization, User, Workspace } from "@/types/auth";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  organizations: Organization[];
  activeOrg: Organization | null;
  workspaces: Workspace[];
  activeWorkspace: Workspace | null;
  setActiveOrgId: (id: string) => void;
  setActiveWorkspaceId: (id: string) => void;
  refreshUser: () => Promise<User | null>;
  refreshTenants: (preferOrgId?: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [activeOrgId, setActiveOrgIdState] = useState<string | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceIdState] = useState<string | null>(null);

  const loadWorkspaces = useCallback(async (orgId: string | null) => {
    if (!orgId) {
      setWorkspaces([]);
      setActiveWorkspaceIdState(null);
      return;
    }
    try {
      const wsList = await workspaceApi.list(orgId);
      setWorkspaces(wsList);
      setActiveWorkspaceIdState((prev) =>
        prev && wsList.some((w) => w.id === prev) ? prev : wsList[0]?.id || null
      );
    } catch {
      setWorkspaces([]);
      setActiveWorkspaceIdState(null);
    }
  }, []);

  const refreshTenants = useCallback(
    async (preferOrgId?: string) => {
      try {
        const orgs = await orgApi.list();
        setOrganizations(orgs);
        const nextOrgId =
          preferOrgId && orgs.some((o) => o.id === preferOrgId)
            ? preferOrgId
            : activeOrgId && orgs.some((o) => o.id === activeOrgId)
              ? activeOrgId
              : orgs[0]?.id || null;
        setActiveOrgIdState(nextOrgId);
        await loadWorkspaces(nextOrgId);
      } catch {
        setOrganizations([]);
        setActiveOrgIdState(null);
        setWorkspaces([]);
        setActiveWorkspaceIdState(null);
      }
    },
    [activeOrgId, loadWorkspaces]
  );

  const refreshUser = useCallback(async (): Promise<User | null> => {
    try {
      const current = await authApi.me();
      setUser(current);
      const orgs = await orgApi.list();
      setOrganizations(orgs);
      const nextOrgId = orgs[0]?.id || null;
      setActiveOrgIdState((prev) =>
        prev && orgs.some((o) => o.id === prev) ? prev : nextOrgId
      );
      await loadWorkspaces(nextOrgId);
      return current;
    } catch {
      setUser(null);
      setOrganizations([]);
      setWorkspaces([]);
      setActiveOrgIdState(null);
      setActiveWorkspaceIdState(null);
      return null;
    }
  }, [loadWorkspaces]);

  useEffect(() => {
    let mounted = true;
    (async () => {
      await refreshUser();
      if (mounted) setLoading(false);
    })();
    return () => {
      mounted = false;
    };
  }, [refreshUser]);

  const setActiveOrgId = useCallback(
    (id: string) => {
      setActiveOrgIdState(id);
      void loadWorkspaces(id);
    },
    [loadWorkspaces]
  );

  const setActiveWorkspaceId = useCallback((id: string) => {
    setActiveWorkspaceIdState(id);
  }, []);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // clear client state regardless
    }
    setUser(null);
    setOrganizations([]);
    setWorkspaces([]);
    setActiveOrgIdState(null);
    setActiveWorkspaceIdState(null);
  }, []);

  const activeOrg = organizations.find((o) => o.id === activeOrgId) || null;
  const activeWorkspace = workspaces.find((w) => w.id === activeWorkspaceId) || null;

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        organizations,
        activeOrg,
        workspaces,
        activeWorkspace,
        setActiveOrgId,
        setActiveWorkspaceId,
        refreshUser,
        refreshTenants,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
