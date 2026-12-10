import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Clock, Compass, RefreshCw, AlertTriangle } from "lucide-react";
import { api } from "@/services/api";
import { useSession } from "@/hooks/useSession";
import { AlertBanner, Badge, Button, Card, ScoreBar } from "@/components/ui/Primitives";
import { formatDateTime } from "@/utils/format";

export default function InvestigationCenterPage() {
  const { session } = useSession();
  const [searchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(searchParams.get("id"));

  const listQuery = useQuery({
    queryKey: ["investigations"],
    queryFn: api.listInvestigations,
    enabled: Boolean(session),
  });

  useEffect(() => {
    if (!selectedId && listQuery.data?.items[0]) {
      setSelectedId(listQuery.data.items[0].id);
    }
  }, [listQuery.data, selectedId]);

  const active =
    listQuery.data?.items.find((i) => i.id === selectedId) ?? listQuery.data?.items[0] ?? null;

  const reinvestigateMutation = useMutation({
    mutationFn: api.runInvestigation,
    onSuccess: async (updated) => {
      setSelectedId(updated.id);
      await queryClient.invalidateQueries();
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Autonomous Investigation Center</h1>
          <p className="text-sm text-muted">
            Inspect real persisted execution traces across all 5 investigation agents and ranked
            candidate outputs.
          </p>
        </div>
        {active && (
          <Button
            variant="primary"
            size="sm"
            onClick={() => reinvestigateMutation.mutate(active.source_report_id)}
            disabled={reinvestigateMutation.isPending}
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            {reinvestigateMutation.isPending ? "Re-running..." : "Re-run Investigation"}
          </Button>
        )}
      </div>

      {listQuery.isError && (
        <AlertBanner
          tone="error"
          title="Could not load investigations"
          description={
            listQuery.error instanceof Error ? listQuery.error.message : "Unknown error"
          }
        />
      )}

      {!listQuery.isLoading && !listQuery.data?.items.length ? (
        <Card className="p-8 text-center space-y-3">
          <Compass className="mx-auto h-8 w-8 text-primary" aria-hidden="true" />
          <p className="text-base font-semibold">No investigations recorded yet</p>
          <p className="text-sm text-muted max-w-md mx-auto">
            Submitting any lost or found report automatically executes the 5-agent workflow.
          </p>
          <div className="flex justify-center gap-3">
            <Link to="/report/lost">
              <Button variant="primary" size="sm">
                Report Lost Item
              </Button>
            </Link>
            <Link to="/report/found">
              <Button variant="secondary" size="sm">
                Report Found Item
              </Button>
            </Link>
          </div>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Investigation Selector */}
          <div className="lg:col-span-4 space-y-2.5">
            {listQuery.data?.items.map((inv) => (
              <button
                key={inv.id}
                type="button"
                onClick={() => setSelectedId(inv.id)}
                className={`w-full text-left rounded-xl border p-4 transition-colors ${
                  active?.id === inv.id
                    ? "border-primary bg-primary/10"
                    : "border-border bg-card hover:bg-surface"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <Badge tone={inv.source_report_type === "lost" ? "warning" : "accent"}>
                    {inv.source_report_type.toUpperCase()}
                  </Badge>
                  <Badge tone={inv.status === "completed" ? "success" : "primary"}>
                    {inv.status}
                  </Badge>
                </div>
                <p className="mt-2 font-mono text-xs text-foreground">{inv.id}</p>
                <p className="mt-1 text-xs text-muted">
                  Scanned {inv.total_candidates_scanned} candidate(s) · {inv.matches_found} match(es)
                </p>
                <p className="mt-1 text-[11px] text-muted">{formatDateTime(inv.started_at)}</p>
              </button>
            ))}
          </div>

          {/* Selected Investigation Trace */}
          {active && (
            <div className="lg:col-span-8 space-y-6">
              <Card className="p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
                  <div>
                    <h2 className="text-base font-semibold">5-Agent Workflow Timeline</h2>
                    <p className="text-xs text-muted">
                      Completed in <span className="font-mono">{active.duration_ms} ms</span> · Mode:{" "}
                      {active.analysis_mode}
                    </p>
                  </div>
                  <Badge tone={active.analysis_mode === "gemini_live" ? "accent" : "warning"}>
                    {active.analysis_mode === "gemini_live" ? "Gemini Live" : "Deterministic Fallback"}
                  </Badge>
                </div>

                <ol className="space-y-3">
                  {active.steps.map((step, idx) => (
                    <li
                      key={`${step.agent_name}-${idx}`}
                      className="rounded-lg border border-border bg-bg p-4 space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          {step.status === "warning" ? (
                            <AlertTriangle className="h-4 w-4 text-amber-500" aria-hidden="true" />
                          ) : (
                            <CheckCircle2 className="h-4 w-4 text-emerald-500" aria-hidden="true" />
                          )}
                          <span className="text-sm font-semibold">
                            Agent {idx + 1}: {step.agent_name}
                          </span>
                        </div>
                        <div className="flex items-center gap-2 text-xs text-muted font-mono">
                          <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{step.duration_ms.toFixed(1)} ms</span>
                        </div>
                      </div>
                      <p className="text-xs text-muted">{step.role}</p>
                      <p className="text-sm text-foreground">{step.summary}</p>
                    </li>
                  ))}
                </ol>
              </Card>

              <Card className="p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-semibold">Ranked Candidates ({active.matches.length})</h2>
                  <Link
                    to={`/matches?report_id=${active.source_report_id}`}
                    className="text-xs font-medium text-primary hover:underline"
                  >
                    Side-by-Side Match Explorer
                  </Link>
                </div>

                {active.matches.length ? (
                  <div className="space-y-3">
                    {active.matches.map((m) => (
                      <div key={m.id} className="rounded-lg border border-border bg-bg p-4 space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold">
                            {m.lost_report?.title} ↔ {m.found_report?.title}
                          </span>
                          <Link to={`/matches?selected=${m.id}`}>
                            <Button variant="secondary" size="sm">
                              Inspect Match
                            </Button>
                          </Link>
                        </div>
                        <ScoreBar label="Similarity Indicator" value={m.overall_score} />
                        <p className="text-xs text-muted">{m.explanation}</p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-muted">No opposite-type candidates met threshold.</p>
                )}
              </Card>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
