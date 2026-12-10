import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Bot,
  CheckCircle2,
  Compass,
  FileSearch,
  FlaskConical,
  PlusCircle,
  SearchCheck,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/services/api";
import { useSession } from "@/hooks/useSession";
import { AlertBanner, Badge, Button, Card, ScoreBar } from "@/components/ui/Primitives";
import {
  formatCategory,
  formatDateTime,
  formatPct,
  providerStatusMeta,
  reportStatusTone,
} from "@/utils/format";

export default function DashboardPage() {
  const { session, startDemo } = useSession();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const dashboardQuery = useQuery({
    queryKey: ["dashboard"],
    queryFn: api.getDashboard,
    enabled: Boolean(session),
  });

  const demoMutation = useMutation({
    mutationFn: startDemo,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
  });

  const deleteReportMutation = useMutation({
    mutationFn: api.deleteReport,
    onSuccess: () => queryClient.invalidateQueries(),
  });

  const reinvestigateMutation = useMutation({
    mutationFn: api.runInvestigation,
    onSuccess: () => queryClient.invalidateQueries(),
  });

  const data = dashboardQuery.data;

  const chartData =
    data?.top_matches.map((m, idx) => ({
      name: `M${idx + 1}`,
      similarity: Math.round(m.overall_score * 100),
      coverage: Math.round(m.evidence_coverage * 100),
    })) ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Investigation Dashboard</h1>
          <p className="text-sm text-muted">
            Live workspace metrics computed directly from persisted reports, investigations, and
            claims.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/report/lost">
            <Button variant="primary" size="sm">
              <PlusCircle className="h-4 w-4" aria-hidden="true" />
              Report Lost
            </Button>
          </Link>
          <Link to="/report/found">
            <Button variant="secondary" size="sm">
              <SearchCheck className="h-4 w-4" aria-hidden="true" />
              Report Found
            </Button>
          </Link>
          <Button
            variant="accent"
            size="sm"
            onClick={() => demoMutation.mutate()}
            disabled={demoMutation.isPending}
          >
            <FlaskConical className="h-4 w-4" aria-hidden="true" />
            {demoMutation.isPending ? "Seeding..." : "Load Demo"}
          </Button>
        </div>
      </div>

      {dashboardQuery.isError && (
        <AlertBanner
          tone="error"
          title="Unable to load dashboard"
          description={
            dashboardQuery.error instanceof Error
              ? dashboardQuery.error.message
              : "Unknown error"
          }
          action={
            <Button variant="secondary" size="sm" onClick={() => dashboardQuery.refetch()}>
              Retry
            </Button>
          }
        />
      )}

      {data &&
        data.stats.provider_status !== "live_gemini" &&
        (() => {
          const meta = providerStatusMeta(
            data.stats.provider_status,
            data.stats.analysis_mode,
            data.stats.gemini_configured,
          );
          return (
            <AlertBanner
              tone={meta.tone === "danger" ? "warning" : "info"}
              title={`${meta.label} Mode Active`}
              description={meta.description}
            />
          );
        })()}

      {/* Stats Grid */}
      <section aria-label="Case Statistics" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
        {[
          { label: "My Lost Items", value: data?.stats.my_lost_count ?? 0 },
          { label: "My Found Items", value: data?.stats.my_found_count ?? 0 },
          { label: "Active Cases", value: data?.stats.active_investigations_count ?? 0 },
          { label: "Potential Matches", value: data?.stats.potential_matches_count ?? 0 },
          { label: "Pending Claims", value: data?.stats.pending_claims_count ?? 0 },
          { label: "Recovered Items", value: data?.stats.recovered_items_count ?? 0 },
        ].map((stat) => (
          <Card key={stat.label} className="p-4">
            <p className="text-xs font-medium text-muted">{stat.label}</p>
            <p className="mt-1 font-mono text-2xl font-bold tabular-nums text-foreground">
              {dashboardQuery.isLoading ? "…" : stat.value}
            </p>
          </Card>
        ))}
      </section>

      {/* Main Content Grid */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Top Matches + Chart */}
        <div className="lg:col-span-7 space-y-6">
          <Card className="p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <FileSearch className="h-4 w-4 text-primary" aria-hidden="true" />
                <h2 className="text-base font-semibold">Top Ranked Matches</h2>
              </div>
              <Link to="/matches" className="text-xs font-medium text-primary hover:underline">
                Open Match Explorer
              </Link>
            </div>

            {data?.top_matches.length ? (
              <div className="space-y-3">
                {data.top_matches.slice(0, 4).map((m) => (
                  <div
                    key={m.id}
                    className="rounded-lg border border-border bg-bg p-4 space-y-3"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <p className="text-sm font-semibold">
                          {m.lost_report?.title ?? "Lost Item"} ↔{" "}
                          {m.found_report?.title ?? "Found Item"}
                        </p>
                        <p className="text-xs text-muted">
                          {formatCategory(m.found_report?.category ?? "item")} ·{" "}
                          {m.contradictory_evidence.length} contradiction(s)
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge tone={m.status === "recovered" ? "success" : "primary"}>
                          {m.status}
                        </Badge>
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => navigate(`/matches?selected=${m.id}`)}
                        >
                          Inspect
                        </Button>
                      </div>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <ScoreBar label="Overall Similarity" value={m.overall_score} tone="primary" />
                      <ScoreBar
                        label="Evidence Coverage"
                        value={m.evidence_coverage}
                        tone="accent"
                      />
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="rounded-lg border border-dashed border-border p-8 text-center space-y-3">
                <p className="text-sm font-medium">No matches computed yet</p>
                <p className="text-xs text-muted max-w-md mx-auto">
                  Report a lost or found item or load the 6-scenario interactive demo to see live
                  hybrid matching and evidence explanations.
                </p>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => demoMutation.mutate()}
                  disabled={demoMutation.isPending}
                >
                  Load 6-Scenario Demo
                </Button>
              </div>
            )}
          </Card>

          {chartData.length > 0 && (
            <Card className="p-5 space-y-3">
              <h2 className="text-base font-semibold">Match Similarity vs. Evidence Coverage (%)</h2>
              <p className="text-xs text-muted">
                Visualizing similarity scores alongside available evidence coverage across your top
                candidates.
              </p>
              <div className="h-56 w-full" aria-hidden="true">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="name" stroke="currentColor" fontSize={12} />
                    <YAxis domain={[0, 100]} stroke="currentColor" fontSize={12} />
                    <Tooltip />
                    <Bar dataKey="similarity" name="Similarity %" fill="#818CF8" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="coverage" name="Coverage %" fill="#2DD4BF" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <ul className="sr-only">
                {chartData.map((d) => (
                  <li key={d.name}>
                    {d.name}: Similarity {d.similarity}%, Coverage {d.coverage}%
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>

        {/* My Reports + Timeline */}
        <div className="lg:col-span-5 space-y-6">
          <Card className="p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Compass className="h-4 w-4 text-accent" aria-hidden="true" />
                <h2 className="text-base font-semibold">My Reported Items</h2>
              </div>
              <Link to="/investigations" className="text-xs font-medium text-primary hover:underline">
                Investigations
              </Link>
            </div>

            {data?.recent_reports.length ? (
              <div className="space-y-2.5">
                {data.recent_reports.map((r) => (
                  <div
                    key={r.id}
                    className="rounded-lg border border-border bg-bg p-3 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <Badge tone={r.report_type === "lost" ? "warning" : "accent"}>
                          {r.report_type.toUpperCase()}
                        </Badge>
                        <Badge tone={reportStatusTone(r.status)}>{r.status}</Badge>
                      </div>
                      <p className="mt-1 truncate text-sm font-medium">{r.title}</p>
                      <p className="truncate text-xs text-muted">{r.location_text}</p>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => reinvestigateMutation.mutate(r.id)}
                        title="Re-run investigation"
                        aria-label={`Re-run investigation for ${r.title}`}
                      >
                        <Compass className="h-3.5 w-3.5" aria-hidden="true" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => deleteReportMutation.mutate(r.id)}
                        title="Delete report"
                        aria-label={`Delete ${r.title}`}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-rose-500" aria-hidden="true" />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-muted py-4 text-center">No items reported in this session.</p>
            )}
          </Card>

          <Card className="p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-primary" aria-hidden="true" />
                <h2 className="text-base font-semibold">Investigation &amp; Audit Timeline</h2>
              </div>
              <Link to="/detective" className="text-xs font-medium text-primary hover:underline flex items-center gap-1">
                <Bot className="h-3.5 w-3.5" aria-hidden="true" />
                Ask Detective
              </Link>
            </div>
            {data?.audit_events.length ? (
              <ol className="space-y-3 border-l border-border pl-4">
                {data.audit_events.slice(0, 8).map((ev) => (
                  <li key={ev.id} className="relative text-xs space-y-0.5">
                    <span
                      className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-primary border border-bg"
                      aria-hidden="true"
                    />
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-foreground">{ev.event_type}</span>
                      <span className="text-[11px] text-muted">{formatDateTime(ev.created_at)}</span>
                    </div>
                    <p className="text-muted">{ev.summary}</p>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="text-xs text-muted py-4 text-center">
                Real investigation and claim events will appear here automatically.
              </p>
            )}
          </Card>

          {data?.recent_claims.some((c) => c.can_review || c.can_recover) && (
            <AlertBanner
              tone="warning"
              title="Claims awaiting your authorization"
              description="Review verification checks and authorize recovery inside Claims & Recovery."
              action={
                <Link to="/claims">
                  <Button variant="primary" size="sm">
                    <ShieldAlert className="h-4 w-4" aria-hidden="true" />
                    Review Claims
                  </Button>
                </Link>
              }
            />
          )}

          {data && data.stats.recovered_items_count > 0 && (
            <AlertBanner
              tone="success"
              title={`${data.stats.recovered_items_count} item(s) safely recovered`}
              description={`Top match score in workspace: ${formatPct(data.top_matches[0]?.overall_score)}`}
              action={
                <Link to="/claims">
                  <Button variant="secondary" size="sm">
                    <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                    View Ledger
                  </Button>
                </Link>
              }
            />
          )}
        </div>
      </div>
    </div>
  );
}
