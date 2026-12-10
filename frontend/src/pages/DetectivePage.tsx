import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, Send, ShieldAlert, Sparkles } from "lucide-react";
import { api } from "@/services/api";
import { useSession } from "@/hooks/useSession";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  Field,
  SelectInput,
  TextInput,
} from "@/components/ui/Primitives";
import type { AnalysisMode, ProviderStatus } from "@/types/api";
import { providerStatusMeta } from "@/utils/format";

interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  mode?: AnalysisMode;
  providerStatus?: ProviderStatus;
  modelIdentifier?: string;
  safetyNotice?: string | null;
}

const DEFAULT_PROMPTS = [
  "Help me find my lost backpack.",
  "Why is this item a potential match?",
  "What additional evidence should I provide?",
  "What is the current status of my investigation?",
  "How can I verify ownership?",
];

export default function DetectivePage() {
  const { session } = useSession();
  const [searchParams] = useSearchParams();
  const [selectedMatchId, setSelectedMatchId] = useState(searchParams.get("match_id") ?? "");
  const [selectedReportId, setSelectedReportId] = useState(searchParams.get("report_id") ?? "");
  const [input, setInput] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        "I am Reclaim Detective. I can explain candidate match evidence, point out missing clues, summarize active investigations, and guide safe ownership verification without ever revealing confidential secrets.",
    },
  ]);

  const reportsQuery = useQuery({
    queryKey: ["reports", "mine"],
    queryFn: () => api.listReports({ mine_only: true }),
    enabled: Boolean(session),
  });

  const matchesQuery = useQuery({
    queryKey: ["matches", "detective"],
    queryFn: () => api.listMatches(),
    enabled: Boolean(session),
  });

  const chatMutation = useMutation({
    mutationFn: api.chatDetective,
    onSuccess: (res) => {
      setTurns((prev) => [
        ...prev,
        {
          id: `a_${Date.now()}`,
          role: "assistant",
          content: res.reply,
          mode: res.mode,
          providerStatus: res.provider_status,
          modelIdentifier: res.model_identifier,
          safetyNotice: res.safety_notice,
        },
      ]);
    },
  });

  const sendMessage = (text: string) => {
    const clean = text.trim();
    if (!clean || chatMutation.isPending) return;
    setTurns((prev) => [...prev, { id: `u_${Date.now()}`, role: "user", content: clean }]);
    setInput("");
    chatMutation.mutate({
      message: clean,
      report_id: selectedReportId || undefined,
      match_id: selectedMatchId || undefined,
    });
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    sendMessage(input);
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Bot className="h-6 w-6 text-primary" aria-hidden="true" />
            Reclaim Detective
          </h1>
          <p className="text-sm text-muted">
            Retrieval-grounded conversational assistant constrained strictly to your authorized
            session records.
          </p>
        </div>
        {(() => {
          const meta = providerStatusMeta(
            session?.provider_status,
            undefined,
            session?.gemini_configured,
          );
          return <Badge tone={meta.tone}>{meta.label}</Badge>;
        })()}
      </div>

      {/* Case Context Selectors */}
      <Card className="p-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="detective-report-ctx" label="Focus Report (optional)">
            <SelectInput
              id="detective-report-ctx"
              value={selectedReportId}
              onChange={(e) => setSelectedReportId(e.target.value)}
            >
              <option value="">All my reports</option>
              {reportsQuery.data?.items.map((r) => (
                <option key={r.id} value={r.id}>
                  [{r.report_type.toUpperCase()}] {r.title}
                </option>
              ))}
            </SelectInput>
          </Field>

          <Field id="detective-match-ctx" label="Focus Match (optional)">
            <SelectInput
              id="detective-match-ctx"
              value={selectedMatchId}
              onChange={(e) => setSelectedMatchId(e.target.value)}
            >
              <option value="">Top matches in session</option>
              {matchesQuery.data?.items.map((m) => (
                <option key={m.id} value={m.id}>
                  {Math.round(m.overall_score * 100)}% — {m.lost_report?.title} ↔{" "}
                  {m.found_report?.title}
                </option>
              ))}
            </SelectInput>
          </Field>
        </div>
      </Card>

      {/* Suggested Prompts */}
      <div className="flex flex-wrap gap-2" aria-label="Suggested investigation prompts">
        {DEFAULT_PROMPTS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            onClick={() => sendMessage(prompt)}
            className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 text-xs font-medium text-foreground hover:border-primary hover:bg-primary/10 transition-colors"
          >
            <Sparkles className="h-3 w-3 text-accent" aria-hidden="true" />
            {prompt}
          </button>
        ))}
      </div>

      {/* Conversation Log */}
      <Card className="flex flex-col overflow-hidden">
        <div
          role="log"
          aria-live="polite"
          aria-label="Conversation with Reclaim Detective"
          className="flex-1 space-y-4 p-5 max-h-[460px] overflow-y-auto"
        >
          {turns.map((turn) => (
            <div
              key={turn.id}
              className={`flex flex-col ${
                turn.role === "user" ? "items-end" : "items-start"
              }`}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm whitespace-pre-wrap leading-relaxed ${
                  turn.role === "user"
                    ? "bg-primary text-primary-fg"
                    : "border border-border bg-bg text-foreground"
                }`}
              >
                {turn.content}
              </div>
              {turn.role === "assistant" && turn.mode && (
                <div className="mt-1 flex items-center gap-2 text-[11px] text-muted">
                  <span>
                    {providerStatusMeta(turn.providerStatus, turn.mode).label} ·{" "}
                    {turn.modelIdentifier}
                  </span>
                </div>
              )}
              {turn.safetyNotice && (
                <div className="mt-1 inline-flex items-center gap-1 text-[11px] text-amber-600 dark:text-amber-300">
                  <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{turn.safetyNotice}</span>
                </div>
              )}
            </div>
          ))}
          {chatMutation.isPending && (
            <p className="text-xs text-muted">Reclaim Detective is reviewing authorized case records...</p>
          )}
        </div>

        {chatMutation.isError && (
          <div className="px-5 pb-3">
            <AlertBanner
              tone="error"
              title="Message failed"
              description={
                chatMutation.error instanceof Error ? chatMutation.error.message : "Request failed"
              }
            />
          </div>
        )}

        <form onSubmit={handleSubmit} className="border-t border-border p-4 flex gap-2">
          <label htmlFor="detective-input" className="sr-only">
            Ask Reclaim Detective
          </label>
          <TextInput
            id="detective-input"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about a match score, missing evidence, or safe verification steps..."
          />
          <Button type="submit" variant="primary" disabled={!input.trim() || chatMutation.isPending}>
            <Send className="h-4 w-4" aria-hidden="true" />
            Send
          </Button>
        </form>
      </Card>
    </div>
  );
}
