export type ReportType = "lost" | "found";
export type ReportStatus = "open" | "investigating" | "matched" | "recovered" | "closed";
export type AnalysisMode = "gemini_live" | "deterministic_fallback";
export type ProviderStatus = "live_gemini" | "deterministic_fallback" | "provider_unavailable";
export type ClaimStatus = "pending" | "under_review" | "approved" | "rejected" | "recovered";
export type InvestigationStatus = "queued" | "running" | "completed" | "failed";

export interface ExtractedEvidence {
  category: string;
  brand: string | null;
  model: string | null;
  primary_color: string | null;
  secondary_colors: string[];
  material: string | null;
  shape: string | null;
  distinctive_features: string[];
  visible_markings: string[];
  condition: string | null;
  uncertain_attributes: string[];
}

export interface EvidenceAnalysisResult {
  evidence: ExtractedEvidence;
  suggested_title: string | null;
  suggested_description: string | null;
  analysis_mode: AnalysisMode;
  provider_status?: ProviderStatus;
  model_identifier: string;
  cached: boolean;
  provider_warning: string | null;
  input_hash: string;
}

export interface VerificationQuestionPublic {
  question_id: string;
  prompt: string;
}

export interface VerificationQuestionInput {
  prompt: string;
  expected_answer: string;
}

export interface PublicReport {
  id: string;
  report_type: ReportType;
  status: ReportStatus;
  title: string;
  category: string;
  description: string;
  brand: string | null;
  model_name: string | null;
  primary_color: string | null;
  secondary_colors: string[];
  material: string | null;
  shape: string | null;
  distinctive_features: string[];
  visible_markings: string[];
  condition: string | null;
  location_text: string;
  event_time: string;
  media_urls: string[];
  extracted_evidence: ExtractedEvidence | null;
  analysis_mode: AnalysisMode;
  verification_questions: VerificationQuestionPublic[];
  latest_investigation_id: string | null;
  is_owner: boolean;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
  confidential_details?: string | null;
  private_contact?: string | null;
  latitude?: number | null;
  longitude?: number | null;
}

export interface ComponentScore {
  name: string;
  score: number | null;
  weight: number;
  available: boolean;
  summary: string;
}

export interface ContradictionItem {
  contradiction_type: string;
  severity: "minor" | "moderate" | "strong";
  penalty: number;
  description: string;
}

export interface MatchItem {
  id: string;
  lost_report_id: string;
  found_report_id: string;
  investigation_id: string;
  overall_score: number;
  evidence_coverage: number;
  semantic_score: number | null;
  visual_score: number | null;
  geographical_score: number | null;
  temporal_score: number | null;
  distinctive_score: number | null;
  distance_km: number | null;
  components: ComponentScore[];
  supporting_evidence: string[];
  contradictory_evidence: ContradictionItem[];
  missing_information: string[];
  explanation: string;
  explanation_mode: AnalysisMode;
  recommended_action: string;
  score_disclaimer: string;
  status: "candidate" | "claimed" | "verified" | "rejected" | "recovered";
  lost_report: PublicReport | null;
  found_report: PublicReport | null;
  created_at: string;
  updated_at: string;
}

export interface AgentStepTrace {
  agent_name: string;
  role: string;
  status: "completed" | "warning" | "skipped" | "failed";
  started_at: string;
  completed_at: string;
  duration_ms: number;
  summary: string;
  details: Record<string, unknown>;
}

export interface Investigation {
  id: string;
  source_report_id: string;
  source_report_type: ReportType;
  status: InvestigationStatus;
  analysis_mode: AnalysisMode;
  total_candidates_scanned: number;
  matches_found: number;
  steps: AgentStepTrace[];
  match_ids: string[];
  matches: MatchItem[];
  started_at: string;
  completed_at: string | null;
  duration_ms: number;
  error_message: string | null;
}

export interface ClaimQuestionEvaluation {
  question_id: string;
  prompt: string;
  matched: boolean;
}

export interface Claim {
  id: string;
  match_id: string;
  lost_report_id: string;
  found_report_id: string;
  status: ClaimStatus;
  claimant_note: string;
  attempts_used: number;
  max_attempts: number;
  automated_verification_passed: boolean;
  question_evaluations: ClaimQuestionEvaluation[];
  review_note: string | null;
  handoff_note: string | null;
  viewer_role: "claimant" | "finder" | "owner_and_finder";
  can_review: boolean;
  can_recover: boolean;
  created_at: string;
  updated_at: string;
  reviewed_at: string | null;
  recovered_at: string | null;
}

export interface NotificationItem {
  id: string;
  title: string;
  message: string;
  kind: "match_found" | "claim_submitted" | "claim_reviewed" | "item_recovered" | "security_alert";
  related_id: string | null;
  read: boolean;
  created_at: string;
}

export interface AuditEventItem {
  id: string;
  event_type: string;
  summary: string;
  entity_type: string;
  entity_id: string;
  created_at: string;
}

export interface DashboardData {
  stats: {
    my_lost_count: number;
    my_found_count: number;
    active_investigations_count: number;
    potential_matches_count: number;
    pending_claims_count: number;
    recovered_items_count: number;
    analysis_mode: AnalysisMode;
    provider_status?: ProviderStatus;
    gemini_configured: boolean;
  };
  recent_reports: PublicReport[];
  recent_investigations: Investigation[];
  top_matches: MatchItem[];
  recent_claims: Claim[];
  notifications: NotificationItem[];
  audit_events: AuditEventItem[];
}

export interface SessionInfo {
  session_id: string;
  csrf_token: string;
  expires_at: string;
  demo_initialized: boolean;
  gemini_configured: boolean;
  provider_status?: ProviderStatus;
  storage_backend: string;
}

export interface DemoSeedResponse {
  initialized: boolean;
  session_id: string;
  reports_created: number;
  investigations_executed: number;
  matches_computed: number;
  claims_seeded: number;
  scenario_summary: Array<Record<string, unknown>>;
  analysis_mode: AnalysisMode;
}

export interface DetectiveChatResponse {
  reply: string;
  mode: AnalysisMode;
  provider_status?: ProviderStatus;
  model_identifier: string;
  referenced_report_ids: string[];
  referenced_match_ids: string[];
  suggested_followups: string[];
  safety_notice: string | null;
}

export interface MediaUploadResponse {
  media_id: string;
  media_url: string;
  content_type: string;
  width: number;
  height: number;
  sha256: string;
}

export interface ReportCreatePayload {
  report_type: ReportType;
  title: string;
  category: string;
  description: string;
  brand?: string | null;
  model_name?: string | null;
  primary_color?: string | null;
  secondary_colors?: string[];
  material?: string | null;
  shape?: string | null;
  distinctive_features?: string[];
  visible_markings?: string[];
  condition?: string | null;
  location_text: string;
  latitude?: number | null;
  longitude?: number | null;
  event_time: string;
  media_ids?: string[];
  confidential_details?: string | null;
  private_contact?: string | null;
  verification_questions?: VerificationQuestionInput[];
  auto_investigate?: boolean;
}

export interface Paginated<T> {
  total: number;
  limit: number;
  offset: number;
  items: T[];
}
