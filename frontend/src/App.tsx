import { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "@/hooks/useTheme";
import { SessionProvider } from "@/hooks/useSession";
import { AppShell } from "@/components/layout/AppShell";

const LandingPage = lazy(() => import("@/pages/LandingPage"));
const DashboardPage = lazy(() => import("@/pages/DashboardPage"));
const ReportItemPage = lazy(() => import("@/pages/ReportItemPage"));
const InvestigationCenterPage = lazy(() => import("@/pages/InvestigationCenterPage"));
const MatchExplorerPage = lazy(() => import("@/pages/MatchExplorerPage"));
const DetectivePage = lazy(() => import("@/pages/DetectivePage"));
const ClaimsPage = lazy(() => import("@/pages/ClaimsPage"));
const SettingsPage = lazy(() => import("@/pages/SettingsPage"));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function RouteFallback() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center text-sm text-muted">
      Loading investigation view...
    </div>
  );
}

export function AppRoutes() {
  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route
          path="/dashboard"
          element={
            <AppShell>
              <DashboardPage />
            </AppShell>
          }
        />
        <Route
          path="/report/lost"
          element={
            <AppShell>
              <ReportItemPage key="lost" mode="lost" />
            </AppShell>
          }
        />
        <Route
          path="/report/found"
          element={
            <AppShell>
              <ReportItemPage key="found" mode="found" />
            </AppShell>
          }
        />
        <Route
          path="/investigations"
          element={
            <AppShell>
              <InvestigationCenterPage />
            </AppShell>
          }
        />
        <Route
          path="/matches"
          element={
            <AppShell>
              <MatchExplorerPage />
            </AppShell>
          }
        />
        <Route
          path="/detective"
          element={
            <AppShell>
              <DetectivePage />
            </AppShell>
          }
        />
        <Route
          path="/claims"
          element={
            <AppShell>
              <ClaimsPage />
            </AppShell>
          }
        />
        <Route
          path="/settings"
          element={
            <AppShell>
              <SettingsPage />
            </AppShell>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <SessionProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </SessionProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
