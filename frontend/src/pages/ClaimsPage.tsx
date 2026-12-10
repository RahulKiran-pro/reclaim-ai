import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, KeyRound, ShieldCheck, XCircle } from "lucide-react";
import { api } from "@/services/api";
import { useSession } from "@/hooks/useSession";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  Field,
  TextInput,
} from "@/components/ui/Primitives";
import type { Claim } from "@/types/api";
import { claimStatusTone, formatDateTime } from "@/utils/format";

export default function ClaimsPage() {
  const { session } = useSession();
  const queryClient = useQueryClient();

  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [handoffNotes, setHandoffNotes] = useState<Record<string, string>>({});
  const [retryAnswers, setRetryAnswers] = useState<Record<string, Record<string, string>>>({});
  const [actionError, setActionError] = useState<string | null>(null);

  const claimsQuery = useQuery({
    queryKey: ["claims"],
    queryFn: api.listClaims,
    enabled: Boolean(session),
  });

  const reviewMutation = useMutation({
    mutationFn: ({
      claimId,
      decision,
      note,
    }: {
      claimId: string;
      decision: "approve" | "reject";
      note: string;
    }) => api.reviewClaim(claimId, decision, note),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Review failed."),
  });

  const recoverMutation = useMutation({
    mutationFn: ({ claimId, note }: { claimId: string; note: string }) =>
      api.confirmRecovery(claimId, note),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Recovery update failed."),
  });

  const retryMutation = useMutation({
    mutationFn: ({
      claimId,
      answers,
    }: {
      claimId: string;
      answers: Array<{ question_id: string; answer: string }>;
    }) => api.retryClaimVerification(claimId, answers),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries();
    },
    onError: (err) =>
      setActionError(err instanceof Error ? err.message : "Verification retry failed."),
  });

  const renderClaimCard = (claim: Claim) => {
    const canRetry =
      !claim.automated_verification_passed &&
      claim.status === "under_review" &&
      claim.attempts_used < claim.max_attempts &&
      claim.question_evaluations.length > 0;

    return (
      <Card key={claim.id} className="p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={claimStatusTone(claim.status)}>{claim.status.replace("_", " ")}</Badge>
              <Badge tone={claim.automated_verification_passed ? "success" : "warning"}>
                {claim.automated_verification_passed
                  ? "Verification Answer Matched"
                  : "Answer Check Not Passed"}
              </Badge>
              <Badge tone="neutral">Role: {claim.viewer_role.replace(/_/g, " ")}</Badge>
            </div>
            <p className="font-mono text-xs text-muted pt-1">
              Claim {claim.id} · Match {claim.match_id}
            </p>
          </div>
          <span className="text-xs text-muted">
            Attempts: {claim.attempts_used}/{claim.max_attempts} · {formatDateTime(claim.updated_at)}
          </span>
        </div>

        {claim.claimant_note && (
          <p className="text-sm text-foreground">
            <span className="font-medium text-muted">Claimant note:</span> {claim.claimant_note}
          </p>
        )}

        {/* Per-question evaluation (never exposes expected answers) */}
        {claim.question_evaluations.length > 0 && (
          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-muted">
              Undisclosed Verification Checks
            </p>
            <div className="grid gap-2 sm:grid-cols-2">
              {claim.question_evaluations.map((qe) => (
                <div
                  key={qe.question_id}
                  className="rounded-lg border border-border bg-bg p-3 flex items-center justify-between gap-2 text-xs"
                >
                  <span className="font-medium text-foreground">{qe.prompt}</span>
                  {qe.matched ? (
                    <Badge tone="success">Matched</Badge>
                  ) : (
                    <Badge tone="danger">Mismatch</Badge>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Retry Verification when allowed */}
        {canRetry && (
          <div className="rounded-lg border border-border bg-bg p-4 space-y-3">
            <div className="flex items-center gap-2 text-xs font-semibold">
              <KeyRound className="h-4 w-4 text-primary" aria-hidden="true" />
              Retry Verification Answer ({claim.max_attempts - claim.attempts_used} attempt(s) left)
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {claim.question_evaluations.map((qe) => (
                <Field
                  key={qe.question_id}
                  id={`retry-${claim.id}-${qe.question_id}`}
                  label={qe.prompt}
                >
                  <TextInput
                    id={`retry-${claim.id}-${qe.question_id}`}
                    value={retryAnswers[claim.id]?.[qe.question_id] ?? ""}
                    onChange={(e) =>
                      setRetryAnswers((prev) => ({
                        ...prev,
                        [claim.id]: {
                          ...(prev[claim.id] ?? {}),
                          [qe.question_id]: e.target.value,
                        },
                      }))
                    }
                    placeholder="Enter verification answer"
                  />
                </Field>
              ))}
            </div>
            <Button
              variant="secondary"
              size="sm"
              disabled={retryMutation.isPending}
              onClick={() =>
                retryMutation.mutate({
                  claimId: claim.id,
                  answers: claim.question_evaluations.map((qe) => ({
                    question_id: qe.question_id,
                    answer: retryAnswers[claim.id]?.[qe.question_id] ?? "",
                  })),
                })
              }
            >
              Submit Retry Answer
            </Button>
          </div>
        )}

        {/* Authorized Finder Human Review */}
        {claim.can_review && (
          <div className="rounded-lg border border-primary/30 bg-primary/5 p-4 space-y-3">
            <p className="text-xs font-semibold text-indigo-700 dark:text-indigo-300">
              Authorized Finder Review Required (automated checks never auto-transfer ownership)
            </p>
            <Field id={`review-note-${claim.id}`} label="Finder Review Decision Note">
              <TextInput
                id={`review-note-${claim.id}`}
                value={reviewNotes[claim.id] ?? ""}
                onChange={(e) =>
                  setReviewNotes((prev) => ({ ...prev, [claim.id]: e.target.value }))
                }
                placeholder="Confirm verification details or explain rejection..."
              />
            </Field>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="accent"
                size="sm"
                disabled={reviewMutation.isPending}
                onClick={() =>
                  reviewMutation.mutate({
                    claimId: claim.id,
                    decision: "approve",
                    note: reviewNotes[claim.id] ?? "Ownership approved by finder.",
                  })
                }
              >
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                Approve Claim
              </Button>
              <Button
                variant="danger"
                size="sm"
                disabled={reviewMutation.isPending}
                onClick={() =>
                  reviewMutation.mutate({
                    claimId: claim.id,
                    decision: "reject",
                    note: reviewNotes[claim.id] ?? "Claim rejected after review.",
                  })
                }
              >
                <XCircle className="h-4 w-4" aria-hidden="true" />
                Reject Claim
              </Button>
            </div>
          </div>
        )}

        {/* Authorized Recovery Confirmation */}
        {claim.can_recover && (
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-4 space-y-3">
            <p className="text-xs font-semibold text-emerald-700 dark:text-emerald-300">
              Claim Approved — Confirm In-Person Handoff &amp; Mark Recovered
            </p>
            <Field id={`handoff-note-${claim.id}`} label="Safe Handoff Note">
              <TextInput
                id={`handoff-note-${claim.id}`}
                value={handoffNotes[claim.id] ?? ""}
                onChange={(e) =>
                  setHandoffNotes((prev) => ({ ...prev, [claim.id]: e.target.value }))
                }
                placeholder="Handed over at Security Desk..."
              />
            </Field>
            <Button
              variant="primary"
              size="sm"
              disabled={recoverMutation.isPending}
              onClick={() =>
                recoverMutation.mutate({
                  claimId: claim.id,
                  note: handoffNotes[claim.id] ?? "Recovered by verified owner.",
                })
              }
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              Confirm Recovery
            </Button>
          </div>
        )}

        {claim.review_note && (
          <p className="text-xs text-muted">
            <strong>Review Note:</strong> {claim.review_note}
          </p>
        )}
        {claim.handoff_note && (
          <p className="text-xs text-emerald-700 dark:text-emerald-300">
            <strong>Recovery Note:</strong> {claim.handoff_note} (Recovered{" "}
            {formatDateTime(claim.recovered_at)})
          </p>
        )}
      </Card>
    );
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Claims &amp; Recovery</h1>
        <p className="text-sm text-muted">
          Track ownership claims, retry verification safely, authorize matches as a finder, and
          confirm item recovery.
        </p>
      </div>

      {actionError && <AlertBanner tone="error" title="Action Blocked" description={actionError} />}

      {claimsQuery.isLoading ? (
        <Card className="p-6 text-sm text-muted">Loading claims...</Card>
      ) : claimsQuery.data?.items.length ? (
        <div className="space-y-4">{claimsQuery.data.items.map(renderClaimCard)}</div>
      ) : (
        <Card className="p-8 text-center space-y-2">
          <ShieldCheck className="mx-auto h-8 w-8 text-accent" aria-hidden="true" />
          <p className="text-base font-semibold">No ownership claims yet</p>
          <p className="text-xs text-muted">
            Inspect a match in the Match Explorer and click Claim Ownership to begin verification.
          </p>
        </Card>
      )}
    </div>
  );
}
