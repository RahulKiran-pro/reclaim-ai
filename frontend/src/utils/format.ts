import type { AnalysisMode, ClaimStatus, ProviderStatus, ReportStatus } from "@/types/api";

export function providerStatusMeta(
  status?: ProviderStatus,
  mode?: AnalysisMode,
  geminiConfigured?: boolean,
): {
  label: string;
  tone: "accent" | "warning" | "danger";
  description: string;
} {
  const effective: ProviderStatus =
    status ??
    (mode === "gemini_live"
      ? "live_gemini"
      : geminiConfigured
        ? "provider_unavailable"
        : "deterministic_fallback");

  if (effective === "live_gemini") {
    return {
      label: "Live Gemini",
      tone: "accent",
      description: "Live Google Gemini multimodal inference and embeddings active.",
    };
  }
  if (effective === "provider_unavailable") {
    return {
      label: "Provider Unavailable",
      tone: "danger",
      description:
        "Gemini provider failed or timed out; deterministic fallback used without fabricating AI output.",
    };
  }
  return {
    label: "Deterministic Fallback",
    tone: "warning",
    description:
      "GEMINI_API_KEY not configured; deterministic NLP, Pillow color, and hashed vector fallback active.",
  };
}

export const ITEM_CATEGORIES = [
  { value: "backpack", label: "Backpack / Bag" },
  { value: "earbuds", label: "Earbuds / Audio" },
  { value: "wallet", label: "Wallet / Purse" },
  { value: "phone", label: "Phone / Mobile" },
  { value: "laptop", label: "Laptop / Tablet" },
  { value: "keys", label: "Keys / Keychain" },
  { value: "watch", label: "Watch / Wearable" },
  { value: "glasses", label: "Glasses / Sunglasses" },
  { value: "water_bottle", label: "Water Bottle / Flask" },
  { value: "id_badge", label: "ID Badge / Card" },
  { value: "jacket", label: "Jacket / Apparel" },
  { value: "umbrella", label: "Umbrella" },
  { value: "other", label: "Other Item" },
] as const;

export function formatCategory(cat: string): string {
  return cat.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function formatPct(val: number | null | undefined): string {
  if (val === null || val === undefined) return "N/A";
  return `${Math.round(val * 100)}%`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function reportStatusTone(
  status: ReportStatus,
): "neutral" | "primary" | "accent" | "success" | "warning" {
  switch (status) {
    case "recovered":
      return "success";
    case "matched":
      return "accent";
    case "investigating":
      return "primary";
    case "closed":
      return "neutral";
    default:
      return "warning";
  }
}

export function claimStatusTone(
  status: ClaimStatus,
): "neutral" | "primary" | "accent" | "success" | "warning" | "danger" {
  switch (status) {
    case "recovered":
      return "success";
    case "approved":
      return "accent";
    case "rejected":
      return "danger";
    case "under_review":
      return "primary";
    default:
      return "warning";
  }
}
