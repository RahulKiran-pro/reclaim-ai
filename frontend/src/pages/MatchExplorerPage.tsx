import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Filter,
  HelpCircle,
  Lock,
  Search,
  ShieldCheck,
} from "lucide-react";
import { api } from "@/services/api";
import { useSession } from "@/hooks/useSession";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  Field,
  ScoreBar,
  SelectInput,
  TextArea,
  TextInput,
} from "@/components/ui/Primitives";
import type { MatchItem } from "@/types/api";
import { formatCategory, formatDateTime, formatPct } from "@/utils/format";

type SortKey = "score_desc" | "coverage_desc" | "fewest_contradictions" | "recent";

export default function MatchExplorerPage() {
  const { session } = useSession();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const reportFilter = searchParams.get("report_id") ?? undefined;
  const initialSelected = searchParams.get("selected");

  const [searchQuery, setSearchQuery] = useState("");
  const [minScorePct, setMinScorePct] = useState<number>(0);
  const [sortBy, setSortBy] = useState<SortKey>("score_desc");
  const [selectedId, setSelectedId] = useState<string | null>(initialSelected);

  // Claim modal / inline drawer state
  const [claimModalOpen, setClaimModalOpen] = useState(false);
  const [claimNote, setClaimNote] = useState("");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [claimError, setClaimError] = useState<string | null>(null);

  const matchesQuery = useQuery({
    queryKey: ["matches", reportFilter ?? "all"],
    queryFn: () => api.listMatches(reportFilter ? { report_id: reportFilter } : undefined),
    enabled: Boolean(session),
  });

  const filteredMatches = useMemo(() => {
    const raw = matchesQuery.data?.items ?? [];
    const q = searchQuery.trim().toLowerCase();
    const filtered = raw.filter((m) => {
      if (m.overall_score * 100 < minScorePct) return false;
      if (!q) return true;
      const hay = [
        m.lost_report?.title,
        m.found_report?.title,
        m.lost_report?.category,
        m.explanation,
        m.lost_report?.location_text,
        m.found_report?.location_text,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });

    const sorted = [...filtered];
    sorted.sort((a, b) => {
      if (sortBy === "coverage_desc") return b.evidence_coverage - a.evidence_coverage;
      if (sortBy === "fewest_contradictions") {
        return a.contradictory_evidence.length - b.contradictory_evidence.length;
      }
      if (sortBy === "recent") {
        return new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime();
      }
      return b.overall_score - a.overall_score;
    });
    return sorted;
  }, [matchesQuery.data?.items, minScorePct, searchQuery, sortBy]);

  useEffect(() => {
    if (!filteredMatches.length) {
      setSelectedId(null);
      return;
    }
    if (!selectedId || !filteredMatches.some((m) => m.id === selectedId)) {
      setSelectedId(filteredMatches[0]?.id ?? null);
    }
  }, [filteredMatches, selectedId]);

  const activeMatch: MatchItem | null =
    filteredMatches.find((m) => m.id === selectedId) ?? filteredMatches[0] ?? null;

  const claimMutation = useMutation({
    mutationFn: api.submitClaim,
    onSuccess: async () => {
      setClaimModalOpen(false);
      setClaimNote("");
      setAnswers({});
      setClaimError(null);
      await queryClient.invalidateQueries();
      navigate("/claims");
    },
    onError: (err) => {
      setClaimError(err instanceof Error ? err.message : "Failed to submit claim.");
    },
  });

  const handleOpenClaim = () => {
    setClaimError(null);
    setAnswers({});
    setClaimModalOpen(true);
  };

  const handleSubmitClaim = (e: FormEvent) => {
    e.preventDefault();
    if (!activeMatch?.found_report) return;
    const qs = activeMatch.found_report.verification_questions;
    const payloadAnswers = qs.map((q) => ({
      question_id: q.question_id,
      answer: (answers[q.question_id] ?? "").trim(),
    }));
    if (qs.length > 0 && payloadAnswers.some((a) => !a.answer)) {
      setClaimError("Please answer all verification questions before submitting.");
      return;
    }
    claimMutation.mutate({
      match_id: activeMatch.id,
      claimant_note: claimNote.trim(),
      answers: payloadAnswers,
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Explainable Match Explorer</h1>
          <p className="text-sm text-muted">
            Inspect side-by-side item attributes, component similarity indicators, supporting signals,
            and factual contradictions.
          </p>
        </div>
      </div>

      {/* Filters & Sorting */}
      <Card className="p-4">
        <div className="grid gap-3 sm:grid-cols-4 items-end">
          <Field id="match-search" label="Search Matches">
            <div className="relative">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted" aria-hidden="true" />
              <TextInput
                id="match-search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Backpack, Sony, Library..."
                className="pl-9"
              />
            </div>
          </Field>

          <Field id="min-score-filter" label={`Minimum Score (${minScorePct}%)`}>
            <input
              id="min-score-filter"
              type="range"
              min={0}
              max={85}
              step={5}
              value={minScorePct}
              onChange={(e) => setMinScorePct(Number(e.target.value))}
              className="w-full accent-primary"
            />
          </Field>

          <Field id="sort-matches" label="Sort Order">
            <SelectInput
              id="sort-matches"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as SortKey)}
            >
              <option value="score_desc">Highest Similarity Score</option>
              <option value="coverage_desc">Highest Evidence Coverage</option>
              <option value="fewest_contradictions">Fewest Contradictions</option>
              <option value="recent">Most Recently Updated</option>
            </SelectInput>
          </Field>

          <div className="flex items-center justify-between sm:justify-end gap-2 pb-1 text-xs text-muted">
            <Filter className="h-4 w-4" aria-hidden="true" />
            <span>{filteredMatches.length} match(es) shown</span>
          </div>
        </div>
      </Card>

      {matchesQuery.isError && (
        <AlertBanner
          tone="error"
          title="Could not load matches"
          description={matchesQuery.error instanceof Error ? matchesQuery.error.message : "Error"}
        />
      )}

      {!matchesQuery.isLoading && !filteredMatches.length ? (
        <Card className="p-8 text-center space-y-2">
          <p className="text-base font-semibold">No matching candidates match your filters</p>
          <p className="text-xs text-muted">
            Submit a lost/found report, lower the minimum score filter, or load the 6-scenario demo.
          </p>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Match List */}
          <div className="lg:col-span-4 space-y-3">
            {filteredMatches.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => {
                  setSelectedId(m.id);
                  setClaimModalOpen(false);
                }}
                className={`w-full text-left rounded-xl border p-4 space-y-2.5 transition-colors ${
                  activeMatch?.id === m.id
                    ? "border-primary bg-primary/10"
                    : "border-border bg-card hover:bg-surface"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <Badge tone={m.contradictory_evidence.some((c) => c.severity === "strong") ? "danger" : "primary"}>
                    {formatPct(m.overall_score)} match
                  </Badge>
                  <Badge tone={m.status === "recovered" ? "success" : "neutral"}>{m.status}</Badge>
                </div>
                <p className="text-sm font-semibold text-foreground line-clamp-1">
                  {m.lost_report?.title ?? m.lost_report_id}
                </p>
                <p className="text-xs text-muted line-clamp-1">
                  ↔ {m.found_report?.title ?? m.found_report_id}
                </p>
                <div className="flex items-center justify-between text-[11px] text-muted">
                  <span>Coverage: {formatPct(m.evidence_coverage)}</span>
                  <span>{m.contradictory_evidence.length} contradiction(s)</span>
                </div>
              </button>
            ))}
          </div>

          {/* Detailed Inspector */}
          {activeMatch && (
            <div className="lg:col-span-8 space-y-5">
              <Card className="p-5 sm:p-6 space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone="primary">
                        {formatPct(activeMatch.overall_score)} Similarity Indicator
                      </Badge>
                      <Badge tone="accent">
                        {formatPct(activeMatch.evidence_coverage)} Evidence Coverage
                      </Badge>
                      <Badge tone={activeMatch.status === "recovered" ? "success" : "neutral"}>
                        {activeMatch.status}
                      </Badge>
                    </div>
                    <h2 className="text-lg font-bold pt-1">
                      {activeMatch.lost_report?.title} ↔ {activeMatch.found_report?.title}
                    </h2>
                    <p className="text-xs text-muted">{activeMatch.score_disclaimer}</p>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => navigate(`/detective?match_id=${activeMatch.id}`)}
                    >
                      <Bot className="h-4 w-4" aria-hidden="true" />
                      Ask Detective
                    </Button>
                    {activeMatch.lost_report?.is_owner &&
                      activeMatch.status !== "recovered" &&
                      activeMatch.found_report?.status !== "recovered" && (
                        <Button variant="primary" size="sm" onClick={handleOpenClaim}>
                          <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                          Claim Ownership
                        </Button>
                      )}
                  </div>
                </div>

                {/* Explanation */}
                <div className="rounded-lg border border-border bg-bg p-4 space-y-1.5">
                  <p className="text-xs font-semibold uppercase tracking-wider text-muted">
                    Evidence-Grounded Investigation Summary
                  </p>
                  <p className="text-sm leading-relaxed text-foreground">
                    {activeMatch.explanation}
                  </p>
                  <p className="text-xs font-medium text-accent pt-1">
                    Recommended next step: {activeMatch.recommended_action}
                  </p>
                </div>

                {/* 5-Component Breakdown */}
                <div className="space-y-3">
                  <h3 className="text-sm font-semibold">Hybrid Scoring Components</h3>
                  <div className="grid gap-3 sm:grid-cols-2">
                    {activeMatch.components.map((comp) => (
                      <div key={comp.name} className="rounded-lg border border-border bg-bg p-3 space-y-1.5">
                        <ScoreBar
                          label={`${comp.name.charAt(0).toUpperCase() + comp.name.slice(1)} (${Math.round(comp.weight * 100)}%)`}
                          value={comp.score}
                          tone={
                            comp.score === null
                              ? "warning"
                              : comp.score >= 0.7
                                ? "accent"
                                : comp.score >= 0.4
                                  ? "primary"
                                  : "danger"
                          }
                        />
                        <p className="text-[11px] text-muted">{comp.summary}</p>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Supporting, Contradictions, Missing */}
                <div className="grid gap-4 md:grid-cols-3">
                  <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3.5 space-y-2">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                      <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                      Supporting Evidence
                    </div>
                    {activeMatch.supporting_evidence.length ? (
                      <ul className="space-y-1 text-xs text-foreground list-disc pl-4">
                        {activeMatch.supporting_evidence.map((item, i) => (
                          <li key={i}>{item}</li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-xs text-muted">No strong supporting alignments recorded.</p>
                    )}
                  </div>

                  <div className="rounded-lg border border-rose-500/30 bg-rose-500/5 p-3.5 space-y-2">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-rose-700 dark:text-rose-300">
                      <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                      Contradictions ({activeMatch.contradictory_evidence.length})
                    </div>
                    {activeMatch.contradictory_evidence.length ? (
                      <ul className="space-y-1.5 text-xs text-foreground">
                        {activeMatch.contradictory_evidence.map((c, i) => (
                          <li key={i} className="space-y-0.5">
                            <span className="font-semibold uppercase text-[10px] text-rose-500">
                              {c.severity} (-{Math.round(c.penalty * 100)}%)
                            </span>
                            <p>{c.description}</p>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-xs text-muted">No conflicting evidence detected.</p>
                    )}
                  </div>

                  <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3.5 space-y-2">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-800 dark:text-amber-300">
                      <HelpCircle className="h-4 w-4" aria-hidden="true" />
                      Missing / Uncertain Info
                    </div>
                    {activeMatch.missing_information.length ? (
                      <ul className="space-y-1 text-xs text-foreground list-disc pl-4">
                        {activeMatch.missing_information.map((m, i) => (
                          <li key={i}>{m}</li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-xs text-muted">High attribute completeness across both reports.</p>
                    )}
                  </div>
                </div>

                {/* Side-by-Side Comparison */}
                <div className="space-y-3">
                  <h3 className="text-sm font-semibold">Side-by-Side Evidence Comparison</h3>
                  <div className="grid gap-4 sm:grid-cols-2">
                    {[
                      { label: "Lost Item Report", report: activeMatch.lost_report },
                      { label: "Found Item Report", report: activeMatch.found_report },
                    ].map(({ label, report }) => (
                      <div key={label} className="rounded-lg border border-border bg-bg p-4 space-y-3">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-semibold uppercase tracking-wider text-muted">
                            {label}
                          </span>
                          <Badge tone={report?.report_type === "lost" ? "warning" : "accent"}>
                            {report?.report_type.toUpperCase()}
                          </Badge>
                        </div>

                        {report?.media_urls[0] ? (
                          <img
                            src={report.media_urls[0]}
                            alt={`Visual evidence for ${report.title}`}
                            className="h-36 w-full rounded-lg object-cover border border-border"
                          />
                        ) : (
                          <div className="flex h-24 items-center justify-center rounded-lg border border-dashed border-border text-xs text-muted">
                            No photograph attached ({formatCategory(report?.category ?? "item")})
                          </div>
                        )}

                        <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-xs">
                          <dt className="text-muted">Category</dt>
                          <dd className="font-medium">{formatCategory(report?.category ?? "—")}</dd>
                          <dt className="text-muted">Brand</dt>
                          <dd className="font-medium">{report?.brand ?? "Unknown"}</dd>
                          <dt className="text-muted">Primary Color</dt>
                          <dd className="font-medium">{report?.primary_color ?? "Unknown"}</dd>
                          <dt className="text-muted">Material</dt>
                          <dd className="font-medium">{report?.material ?? "Unknown"}</dd>
                          <dt className="text-muted">Location</dt>
                          <dd className="font-medium">{report?.location_text ?? "—"}</dd>
                          <dt className="text-muted">Timestamp</dt>
                          <dd className="font-medium">{formatDateTime(report?.event_time)}</dd>
                          <dt className="text-muted">Markings</dt>
                          <dd className="font-medium">
                            {report?.visible_markings.join(", ") || "None noted"}
                          </dd>
                        </dl>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Inline Verification Claim Drawer */}
                {claimModalOpen && activeMatch.found_report && (
                  <form
                    onSubmit={handleSubmitClaim}
                    className="rounded-xl border border-primary bg-primary/5 p-5 space-y-4"
                    aria-label="Ownership Verification Claim Form"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2 text-sm font-semibold text-indigo-700 dark:text-indigo-300">
                        <Lock className="h-4 w-4" aria-hidden="true" />
                        Submit Ownership Claim
                      </div>
                      <button
                        type="button"
                        onClick={() => setClaimModalOpen(false)}
                        className="text-xs text-muted hover:text-foreground"
                      >
                        Cancel
                      </button>
                    </div>

                    {claimError && (
                      <AlertBanner tone="error" title="Claim Error" description={claimError} />
                    )}

                    {activeMatch.found_report.verification_questions.map((q) => (
                      <Field
                        key={q.question_id}
                        id={`claim-q-${q.question_id}`}
                        label={q.prompt}
                        required
                        hint="Verified securely against salted server hash; expected answers are never revealed."
                      >
                        <TextInput
                          id={`claim-q-${q.question_id}`}
                          value={answers[q.question_id] ?? ""}
                          onChange={(e) =>
                            setAnswers((prev) => ({
                              ...prev,
                              [q.question_id]: e.target.value,
                            }))
                          }
                          placeholder="Enter your secret answer"
                        />
                      </Field>
                    ))}

                    <Field
                      id="claim-note"
                      label="Additional Ownership Context (for Finder Review)"
                    >
                      <TextArea
                        id="claim-note"
                        value={claimNote}
                        onChange={(e) => setClaimNote(e.target.value)}
                        placeholder="Describe additional context proving this item is yours..."
                      />
                    </Field>

                    <div className="flex justify-end gap-2">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setClaimModalOpen(false)}
                      >
                        Cancel
                      </Button>
                      <Button
                        variant="primary"
                        size="sm"
                        type="submit"
                        disabled={claimMutation.isPending}
                      >
                        {claimMutation.isPending ? "Verifying & Submitting..." : "Submit Claim"}
                      </Button>
                    </div>
                  </form>
                )}
              </Card>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
