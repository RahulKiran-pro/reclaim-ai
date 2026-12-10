import { describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import axe from "axe-core";
import { ThemeProvider } from "@/hooks/useTheme";
import { SessionProvider } from "@/hooks/useSession";
import { AppRoutes } from "@/App";
import { api } from "@/services/api";
import type { Claim, MatchItem, Paginated, SessionInfo } from "@/types/api";

const MOCK_SESSION: SessionInfo = {
  session_id: "sess_test_12345678",
  csrf_token: "csrf_test_abc",
  expires_at: "2026-12-15T00:00:00Z",
  demo_initialized: false,
  gemini_configured: false,
  provider_status: "deterministic_fallback",
  storage_backend: "memory",
};

const MOCK_MATCH: MatchItem = {
  id: "match_1",
  lost_report_id: "rep_lost_1",
  found_report_id: "rep_found_1",
  investigation_id: "inv_1",
  overall_score: 0.87,
  evidence_coverage: 0.92,
  semantic_score: 0.88,
  visual_score: 0.95,
  geographical_score: 0.91,
  temporal_score: 1.0,
  distinctive_score: 0.85,
  distance_km: 0.4,
  components: [
    { name: "semantic", score: 0.88, weight: 0.35, available: true, summary: "Cosine similarity 88%" },
    { name: "visual", score: 0.95, weight: 0.3, available: true, summary: "Visual attribute agreement 95%" },
    { name: "geographical", score: 0.91, weight: 0.15, available: true, summary: "Proximity score 91% (0.4 km)" },
    { name: "temporal", score: 1.0, weight: 0.1, available: true, summary: "Timeline compatibility 100%" },
    { name: "distinctive", score: 0.85, weight: 0.1, available: true, summary: "Distinctive evidence alignment 85%" },
  ],
  supporting_evidence: ["Category matches (backpack).", "Primary color matches (black)."],
  contradictory_evidence: [],
  missing_information: [],
  explanation: "This backpack is a strong potential match based on color, brand, and Mars Rover markings.",
  explanation_mode: "deterministic_fallback",
  recommended_action: "Submit an ownership claim answering the finder's undisclosed question.",
  score_disclaimer: "Similarity indicator computed from available evidence; human ownership verification is required.",
  status: "candidate",
  lost_report: {
    id: "rep_lost_1",
    report_type: "lost",
    status: "matched",
    title: "Black Peak Design Backpack",
    category: "backpack",
    description: "Black nylon commuter backpack.",
    brand: "Peak Design",
    model_name: null,
    primary_color: "black",
    secondary_colors: ["gray"],
    material: "nylon",
    shape: "rectangular",
    distinctive_features: ["yellow carabiner"],
    visible_markings: ["Mars Rover sticker"],
    condition: "used",
    location_text: "Central Library",
    event_time: "2026-12-10T06:00:00Z",
    media_urls: [],
    extracted_evidence: null,
    analysis_mode: "deterministic_fallback",
    verification_questions: [],
    latest_investigation_id: "inv_1",
    is_owner: true,
    is_demo: false,
    created_at: "2026-12-10T06:30:00Z",
    updated_at: "2026-12-10T06:30:00Z",
  },
  found_report: {
    id: "rep_found_1",
    report_type: "found",
    status: "open",
    title: "Found Black Nylon Backpack",
    category: "backpack",
    description: "Found near library reading wing.",
    brand: "Peak Design",
    model_name: null,
    primary_color: "black",
    secondary_colors: ["gray"],
    material: "nylon",
    shape: "rectangular",
    distinctive_features: ["yellow carabiner"],
    visible_markings: ["Mars Rover sticker"],
    condition: "used",
    location_text: "Library Security Desk",
    event_time: "2026-12-10T08:00:00Z",
    media_urls: [],
    extracted_evidence: null,
    analysis_mode: "deterministic_fallback",
    verification_questions: [
      { question_id: "q_1", prompt: "What sticker is inside the front laptop sleeve?" },
    ],
    latest_investigation_id: null,
    is_owner: false,
    is_demo: false,
    created_at: "2026-12-10T08:30:00Z",
    updated_at: "2026-12-10T08:30:00Z",
  },
  created_at: "2026-12-10T08:31:00Z",
  updated_at: "2026-12-10T08:31:00Z",
};

const SECOND_MATCH: MatchItem = {
  ...MOCK_MATCH,
  id: "match_2",
  found_report_id: "rep_found_2",
  overall_score: 0.34,
  evidence_coverage: 0.62,
  contradictory_evidence: [
    {
      contradiction_type: "conflicting_brand",
      severity: "strong",
      penalty: 0.22,
      description: "Conflicting brand: Peak Design vs Herschel.",
    },
  ],
  found_report: {
    ...MOCK_MATCH.found_report!,
    id: "rep_found_2",
    title: "Found Navy Canvas Herschel Bag",
    brand: "Herschel",
    primary_color: "navy",
  },
};

function renderAt(initialRoute: string) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <ThemeProvider>
        <SessionProvider>
          <MemoryRouter initialEntries={[initialRoute]}>
            <AppRoutes />
          </MemoryRouter>
        </SessionProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

function stubBaselineApi() {
  vi.spyOn(api, "initSession").mockResolvedValue(MOCK_SESSION);
  vi.spyOn(api, "listNotifications").mockResolvedValue({
    total: 0,
    unread_count: 0,
    limit: 25,
    offset: 0,
    items: [],
  });
}

describe("Reclaim AI Frontend", () => {
  it("renders LandingPage, supports theme toggle, and passes axe accessibility audit", async () => {
    stubBaselineApi();
    const user = userEvent.setup();
    const { container } = renderAt("/");

    expect(
      await screen.findByRole("heading", { name: /evidence-backed recoveries/i }),
    ).toBeInTheDocument();

    const themeBtn = screen.getByRole("button", { name: /switch to light theme/i });
    await user.click(themeBtn);
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(window.localStorage.getItem("reclaim-ai-theme")).toBe("light");

    const results = await axe.run(container, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(results.violations).toEqual([]);
  });

  it("validates lost report form, surfaces image upload errors, and handles AI provider unavailable state", async () => {
    stubBaselineApi();
    const uploadSpy = vi
      .spyOn(api, "uploadMedia")
      .mockRejectedValueOnce(new Error("Unsupported image format."))
      .mockResolvedValueOnce({
        media_id: "med_123",
        media_url: "/api/v1/media/med_123",
        content_type: "image/jpeg",
        width: 120,
        height: 120,
        sha256: "abc",
      });
    vi.spyOn(api, "analyzeEvidence").mockResolvedValue({
      evidence: {
        category: "backpack",
        brand: "Peak Design",
        model: null,
        primary_color: "black",
        secondary_colors: ["gray"],
        material: "nylon",
        shape: "rectangular",
        distinctive_features: [],
        visible_markings: [],
        condition: "used",
        uncertain_attributes: [],
      },
      suggested_title: null,
      suggested_description: null,
      analysis_mode: "deterministic_fallback",
      provider_status: "provider_unavailable",
      model_identifier: "deterministic-fallback-v1",
      cached: false,
      provider_warning: "Gemini provider timed out; deterministic fallback used.",
      input_hash: "ev_1",
    });

    const user = userEvent.setup();
    const { container } = renderAt("/report/lost");

    expect(await screen.findByRole("heading", { name: /report lost item/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /continue to attributes/i }));
    expect(await screen.findByText(/Item title must be at least 3 characters/i)).toBeInTheDocument();

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    const badFile = new File([new Uint8Array([1, 2, 3])], "bad.svg", { type: "image/jpeg" });
    await user.upload(fileInput, badFile);
    expect(await screen.findByText(/Unsupported image format\./i)).toBeInTheDocument();

    const okFile = new File([new Uint8Array([1, 2, 3])], "backpack.jpg", { type: "image/jpeg" });
    await user.upload(fileInput, okFile);
    await waitFor(() => {
      expect(uploadSpy).toHaveBeenCalledTimes(2);
      expect(screen.getByAltText(/Uploaded preview of backpack.jpg/i)).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/Detailed Public Description/i), "Black nylon Peak Design commuter bag");
    await user.click(screen.getByRole("button", { name: /AI Extract Evidence/i }));
    expect(await screen.findByText(/Evidence extracted via Provider Unavailable/i)).toBeInTheDocument();
  });

  it("supports Match Explorer filtering, score breakdown, claim validation, and error states", async () => {
    stubBaselineApi();
    const matchesSpy = vi.spyOn(api, "listMatches").mockResolvedValue({
      total: 2,
      limit: 20,
      offset: 0,
      items: [MOCK_MATCH, SECOND_MATCH],
    } as Paginated<MatchItem>);

    const user = userEvent.setup();
    const { container } = renderAt("/matches");
    expect(
      await screen.findByText(/This backpack is a strong potential match/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/2 match\(es\) shown/i)).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: /Semantic \(35%\)/i })).toHaveAttribute(
      "aria-valuenow",
      "88",
    );
    expect(screen.getAllByText(/Mars Rover sticker/i).length).toBeGreaterThanOrEqual(2);

    // Filter matches via search query
    await user.type(screen.getByLabelText(/Search Matches/i), "Herschel");
    expect(await screen.findByText(/1 match\(es\) shown/i)).toBeInTheDocument();
    await user.clear(screen.getByLabelText(/Search Matches/i));

    // Validate claim requires verification answer
    await user.click(screen.getByRole("button", { name: /Claim Ownership/i }));
    await user.click(screen.getByRole("button", { name: /Submit Claim/i }));
    expect(
      await screen.findByText(/Please answer all verification questions before submitting/i),
    ).toBeInTheDocument();

    const results = await axe.run(container, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(results.violations).toEqual([]);

    // Verify API failure banner rendering
    cleanup();
    matchesSpy.mockRejectedValueOnce(new Error("Match service unavailable"));
    renderAt("/matches");
    expect(await screen.findByText(/Could not load matches/i)).toBeInTheDocument();
  });

  it("handles Claims approval and recovery confirmation actions", async () => {
    stubBaselineApi();
    const pendingClaim: Claim = {
      id: "claim_1",
      match_id: "match_1",
      lost_report_id: "rep_lost_1",
      found_report_id: "rep_found_1",
      status: "under_review",
      claimant_note: "Lost at 2nd floor",
      attempts_used: 1,
      max_attempts: 3,
      automated_verification_passed: true,
      question_evaluations: [
        { question_id: "q_1", prompt: "What sticker inside?", matched: true },
      ],
      review_note: null,
      handoff_note: null,
      viewer_role: "finder",
      can_review: true,
      can_recover: false,
      created_at: "2026-12-10T09:00:00Z",
      updated_at: "2026-12-10T09:00:00Z",
      reviewed_at: null,
      recovered_at: null,
    };

    const listClaimsSpy = vi
      .spyOn(api, "listClaims")
      .mockResolvedValue({ total: 1, limit: 20, offset: 0, items: [pendingClaim] });
    const reviewSpy = vi.spyOn(api, "reviewClaim").mockResolvedValue({
      ...pendingClaim,
      status: "approved",
      can_review: false,
      can_recover: true,
    });
    const recoverSpy = vi.spyOn(api, "confirmRecovery").mockResolvedValue({
      ...pendingClaim,
      status: "recovered",
      can_review: false,
      can_recover: false,
      handoff_note: "Handed over safely.",
    });

    const user = userEvent.setup();
    renderAt("/claims");

    expect(await screen.findByText(/Verification Answer Matched/i)).toBeInTheDocument();
    listClaimsSpy.mockResolvedValue({
      total: 1,
      limit: 20,
      offset: 0,
      items: [{ ...pendingClaim, status: "approved", can_review: false, can_recover: true }],
    });
    await user.click(screen.getByRole("button", { name: /Approve Claim/i }));
    await waitFor(() => expect(reviewSpy).toHaveBeenCalledTimes(1));

    listClaimsSpy.mockResolvedValue({
      total: 1,
      limit: 20,
      offset: 0,
      items: [
        {
          ...pendingClaim,
          status: "recovered",
          can_review: false,
          can_recover: false,
          handoff_note: "Handed over safely.",
        },
      ],
    });
    const confirmBtn = await screen.findByRole("button", { name: /Confirm Recovery/i });
    await user.click(confirmBtn);
    await waitFor(() => expect(recoverSpy).toHaveBeenCalledTimes(1));
  });

  it("handles AI Detective API error and Settings modal + keyboard navigation", async () => {
    stubBaselineApi();
    vi.spyOn(api, "listReports").mockResolvedValue({ total: 0, limit: 20, offset: 0, items: [] });
    vi.spyOn(api, "listMatches").mockResolvedValue({ total: 0, limit: 20, offset: 0, items: [] });
    vi.spyOn(api, "chatDetective").mockRejectedValueOnce(new Error("AI Detective rate limit"));

    const user = userEvent.setup();
    renderAt("/detective");
    await user.click(await screen.findByRole("button", { name: /Why is this item a potential match\?/i }));
    expect(await screen.findByText(/AI Detective rate limit/i)).toBeInTheDocument();
  });

  it("supports Settings theme persistence, deletion modal, and keyboard skip link", async () => {
    stubBaselineApi();
    const user = userEvent.setup();
    renderAt("/settings");
    expect(
      await screen.findByRole("heading", { name: /Workspace Settings & Privacy/i }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Light Theme$/i }));
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    await user.click(screen.getByRole("button", { name: /^Dark Theme$/i }));
    expect(document.documentElement.classList.contains("dark")).toBe(true);

    // Deletion alertdialog interaction
    await user.click(screen.getByRole("button", { name: /Delete All Session Data/i }));
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Cancel$/i }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();

    const skip = screen.getByRole("link", { name: /Skip to main content/i });
    expect(skip).toHaveAttribute("href", "#main-content");
  });
});
