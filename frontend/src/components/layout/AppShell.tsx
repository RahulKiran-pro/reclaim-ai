import { useState, type ReactNode } from "react";
import { NavLink, Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Bell,
  Bot,
  Compass,
  FileSearch,
  FlaskConical,
  LayoutDashboard,
  Menu,
  Moon,
  PlusCircle,
  SearchCheck,
  Settings,
  ShieldCheck,
  Sun,
  X,
} from "lucide-react";
import { clsx } from "clsx";
import { api } from "@/services/api";
import { useTheme } from "@/hooks/useTheme";
import { useSession } from "@/hooks/useSession";
import { Badge, Button } from "@/components/ui/Primitives";
import { formatDateTime, providerStatusMeta } from "@/utils/format";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/report/lost", label: "Report Lost", icon: PlusCircle },
  { to: "/report/found", label: "Report Found", icon: SearchCheck },
  { to: "/investigations", label: "Investigation Center", icon: Compass },
  { to: "/matches", label: "Match Explorer", icon: FileSearch },
  { to: "/detective", label: "AI Detective", icon: Bot },
  { to: "/claims", label: "Claims & Recovery", icon: ShieldCheck },
  { to: "/settings", label: "Settings", icon: Settings },
] as const;

export function AppShell({ children }: { children: ReactNode }) {
  const { theme, toggleTheme } = useTheme();
  const { session, startDemo } = useSession();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);

  const notifQuery = useQuery({
    queryKey: ["notifications"],
    queryFn: api.listNotifications,
    enabled: Boolean(session),
    refetchInterval: 20_000,
  });

  const unread = notifQuery.data?.unread_count ?? 0;

  const handleLaunchDemo = async () => {
    try {
      setDemoLoading(true);
      await startDemo();
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-bg text-foreground flex flex-col lg:flex-row">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      {/* Mobile Backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 lg:hidden"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Sidebar */}
      <aside
        aria-label="Primary Navigation"
        className={clsx(
          "fixed inset-y-0 left-0 z-50 w-64 shrink-0 border-r border-border bg-sidebar flex flex-col transition-transform duration-200 lg:static lg:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="flex items-center justify-between border-b border-border px-5 py-4">
          <Link to="/" className="flex items-center gap-2.5 group" onClick={() => setMobileOpen(false)}>
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-primary-fg font-bold shadow-sm">
              R
            </div>
            <div>
              <span className="block text-sm font-bold tracking-tight text-foreground">
                Reclaim AI
              </span>
              <span className="block text-[11px] text-muted">Lost doesn&apos;t mean gone.</span>
            </div>
          </Link>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="rounded-lg p-1.5 text-muted hover:bg-surface lg:hidden"
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  clsx(
                    "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-primary/15 text-indigo-700 dark:text-indigo-300 border border-primary/25"
                      : "text-muted hover:bg-surface hover:text-foreground",
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-border p-4 space-y-3">
          <div className="rounded-lg border border-border bg-surface/60 p-3 space-y-1.5">
            {(() => {
              const meta = providerStatusMeta(
                session?.provider_status,
                undefined,
                session?.gemini_configured,
              );
              return (
                <>
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-muted">Inference Engine</span>
                    <Badge tone={meta.tone}>{meta.label}</Badge>
                  </div>
                  <p className="text-[11px] text-muted leading-relaxed">{meta.description}</p>
                </>
              );
            })()}
          </div>
          <Button
            variant="secondary"
            size="sm"
            className="w-full"
            onClick={handleLaunchDemo}
            disabled={demoLoading}
          >
            <FlaskConical className="h-4 w-4" aria-hidden="true" />
            {demoLoading
              ? "Loading 6 Scenarios..."
              : session?.demo_initialized
                ? "Reset Demo Scenarios"
                : "Load 6-Scenario Demo"}
          </Button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 border-b border-border bg-sidebar/95 backdrop-blur px-4 sm:px-6 py-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-border p-2 text-foreground hover:bg-surface lg:hidden"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-xs text-muted">
              <span className="font-medium text-foreground">Session isolated</span>
              <span aria-hidden="true">·</span>
              <span className="font-mono">{session?.session_id?.slice(0, 14) ?? "initializing..."}</span>
            </div>
          </div>

          <div className="flex items-center gap-2 relative">
            <Button
              variant="ghost"
              size="sm"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
            >
              {theme === "dark" ? (
                <Sun className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Moon className="h-4 w-4" aria-hidden="true" />
              )}
              <span className="hidden sm:inline">{theme === "dark" ? "Light" : "Dark"}</span>
            </Button>

            <button
              type="button"
              onClick={() => setNotifOpen((prev) => !prev)}
              className="relative rounded-lg border border-border bg-card p-2 text-foreground hover:bg-surface"
              aria-expanded={notifOpen}
            >
              <Bell className="h-4 w-4" aria-hidden="true" />
              <span className="sr-only">Notifications</span>
              {unread > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-accent px-1 text-[10px] font-bold text-accent-fg">
                  {unread}
                  <span className="sr-only"> unread</span>
                </span>
              )}
            </button>

            {notifOpen && (
              <div
                role="region"
                aria-label="Notifications"
                className="absolute right-0 top-12 z-50 w-80 rounded-xl border border-border bg-card p-3 shadow-xl space-y-2"
              >
                <div className="flex items-center justify-between border-b border-border pb-2">
                  <span className="text-xs font-semibold">Activity Notifications</span>
                  <button
                    type="button"
                    onClick={() => setNotifOpen(false)}
                    className="text-xs text-muted hover:text-foreground"
                  >
                    Close
                  </button>
                </div>
                <div className="max-h-64 overflow-y-auto space-y-2">
                  {notifQuery.data?.items.length ? (
                    notifQuery.data.items.map((n) => (
                      <div
                        key={n.id}
                        className={clsx(
                          "rounded-lg border p-2.5 text-xs space-y-1",
                          n.read ? "border-border bg-bg" : "border-primary/40 bg-primary/5",
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-foreground">{n.title}</span>
                          {!n.read && (
                            <button
                              type="button"
                              onClick={async () => {
                                await api.markNotificationRead(n.id);
                                await notifQuery.refetch();
                              }}
                              className="text-[11px] text-primary hover:underline"
                            >
                              Mark read
                            </button>
                          )}
                        </div>
                        <p className="text-muted">{n.message}</p>
                        <p className="text-[10px] text-muted">{formatDateTime(n.created_at)}</p>
                      </div>
                    ))
                  ) : (
                    <p className="py-4 text-center text-xs text-muted">
                      No notifications yet. Activity appears automatically during investigations and claims.
                    </p>
                  )}
                </div>
              </div>
            )}
          </div>
        </header>

        <main id="main-content" className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
