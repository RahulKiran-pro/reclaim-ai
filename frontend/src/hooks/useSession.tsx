import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import type { DemoSeedResponse, SessionInfo } from "@/types/api";

interface SessionContextValue {
  session: SessionInfo | null;
  loading: boolean;
  error: string | null;
  refreshSession: () => Promise<void>;
  startDemo: () => Promise<DemoSeedResponse>;
  resetAllData: () => Promise<void>;
}

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refreshSession = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.initSession();
      setSession(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to initialize secure session.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  const startDemo = useCallback(async (): Promise<DemoSeedResponse> => {
    if (!session) {
      await refreshSession();
    }
    const res = await api.seedDemo();
    const updated = await api.getSession();
    setSession(updated);
    await queryClient.invalidateQueries();
    return res;
  }, [queryClient, refreshSession, session]);

  const resetAllData = useCallback(async () => {
    await api.deleteSessionData();
    await queryClient.clear();
    await refreshSession();
  }, [queryClient, refreshSession]);

  return (
    <SessionContext.Provider
      value={{
        session,
        loading,
        error,
        refreshSession,
        startDemo,
        resetAllData,
      }}
    >
      {children}
    </SessionContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useSession(): SessionContextValue {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside SessionProvider");
  return ctx;
}
