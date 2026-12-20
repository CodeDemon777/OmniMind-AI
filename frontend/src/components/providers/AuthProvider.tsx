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

const ORG_STORAGE_KEY = "omnimind_active_org_id";
const WS_STORAGE_KEY = "omnimind_active_workspace_id";

function readStorage(key: string): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key: string, value: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (value) window.localStorage.setItem(key, value);
    else window.localStorage.removeItem(key);
  } catch {
    // ignore storage errors (e.g. private mode quota)
  }
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [activeOrgId, setActiveOrgIdState] = useState<string | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceIdState] = useState<string | null>(null);

  const loadWorkspaces = useCallback(async (orgId: string | null, preferWsId?: string | null) => {
    if (!orgId) {
      setWorkspaces([]);
      setActiveWorkspaceIdState(null);
      writeStorage(WS_STORAGE_KEY, null);
      return;
    }
    try {
      const wsList = await workspaceApi.list(orgId);
      setWorkspaces(wsList);
      const savedWsId = preferWsId ?? readStorage(WS_STORAGE_KEY);
      setActiveWorkspaceIdState((prev) => {
        const next =
          (savedWsId && wsList.some((w) => w.id === savedWsId) && savedWsId) ||
          (prev && wsList.some((w) => w.id === prev) && prev) ||
          wsList[0]?.id ||
          null;
        writeStorage(WS_STORAGE_KEY, next);
        return next;
      });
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
        const savedOrgId = preferOrgId ?? activeOrgId ?? readStorage(ORG_STORAGE_KEY);
        const nextOrgId =
          (savedOrgId && orgs.some((o) => o.id === savedOrgId) && savedOrgId) ||
          orgs[0]?.id ||
          null;
        setActiveOrgIdState(nextOrgId);
        writeStorage(ORG_STORAGE_KEY, nextOrgId);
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
      const savedOrgId = readStorage(ORG_STORAGE_KEY);
      const nextOrgId =
        (savedOrgId && orgs.some((o) => o.id === savedOrgId) && savedOrgId) ||
        orgs[0]?.id ||
        null;
      setActiveOrgIdState(nextOrgId);
      writeStorage(ORG_STORAGE_KEY, nextOrgId);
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
      writeStorage(ORG_STORAGE_KEY, id);
      writeStorage(WS_STORAGE_KEY, null);
      void loadWorkspaces(id, null);
    },
    [loadWorkspaces]
  );

  const setActiveWorkspaceId = useCallback((id: string) => {
    setActiveWorkspaceIdState(id);
    writeStorage(WS_STORAGE_KEY, id);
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
    writeStorage(ORG_STORAGE_KEY, null);
    writeStorage(WS_STORAGE_KEY, null);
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
