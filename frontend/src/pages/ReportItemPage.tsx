import { useState, type ChangeEvent, type DragEvent, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import {
  CheckCircle2,
  ImagePlus,
  Lock,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { api } from "@/services/api";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  Field,
  SelectInput,
  TextArea,
  TextInput,
} from "@/components/ui/Primitives";
import type { EvidenceAnalysisResult, Investigation, MediaUploadResponse, PublicReport, ReportType } from "@/types/api";
import { ITEM_CATEGORIES, providerStatusMeta } from "@/utils/format";

const reportSchema = z.object({
  title: z.string().trim().min(3, "Item title must be at least 3 characters.").max(140),
  category: z.string().trim().min(2, "Select a category."),
  description: z
    .string()
    .trim()
    .min(10, "Provide a helpful description of at least 10 characters.")
    .max(2000),
  location_text: z.string().trim().min(2, "Provide an approximate location.").max(180),
  event_time: z.string().min(1, "Select date and time."),
});

interface UploadedPhoto {
  media: MediaUploadResponse;
  previewName: string;
}

export default function ReportItemPage({ mode }: { mode: ReportType }) {
  const isFound = mode === "found";
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [photos, setPhotos] = useState<UploadedPhoto[]>([]);
  const [uploadingPhoto, setUploadingPhoto] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("backpack");
  const [description, setDescription] = useState("");
  const [brand, setBrand] = useState("");
  const [modelName, setModelName] = useState("");
  const [primaryColor, setPrimaryColor] = useState("");
  const [secondaryColorsText, setSecondaryColorsText] = useState("");
  const [material, setMaterial] = useState("");
  const [shape, setShape] = useState("");
  const [condition, setCondition] = useState("");
  const [distinctiveText, setDistinctiveText] = useState("");
  const [markingsText, setMarkingsText] = useState("");

  const [locationText, setLocationText] = useState("");
  const [latitudeText, setLatitudeText] = useState("");
  const [longitudeText, setLongitudeText] = useState("");
  const [eventTime, setEventTime] = useState(() => {
    const dt = new Date(Date.now() - 2 * 3600 * 1000);
    return dt.toISOString().slice(0, 16);
  });

  const [confidentialDetails, setConfidentialDetails] = useState("");
  const [privateContact, setPrivateContact] = useState("");
  const [verificationPrompt, setVerificationPrompt] = useState("");
  const [verificationAnswer, setVerificationAnswer] = useState("");

  const [analysis, setAnalysis] = useState<EvidenceAnalysisResult | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [createdResult, setCreatedResult] = useState<{
    report: PublicReport;
    investigation: Investigation | null;
  } | null>(null);

  const analyzeMutation = useMutation({
    mutationFn: () =>
      api.analyzeEvidence({
        title,
        description,
        categoryHint: category,
        mediaIds: photos.map((p) => p.media.media_id),
      }),
    onSuccess: (res) => {
      setAnalysis(res);
      const ev = res.evidence;
      if (ev.category) setCategory(ev.category);
      if (ev.brand && !brand) setBrand(ev.brand);
      if (ev.model && !modelName) setModelName(ev.model);
      if (ev.primary_color && !primaryColor) setPrimaryColor(ev.primary_color);
      if (ev.secondary_colors.length && !secondaryColorsText) {
        setSecondaryColorsText(ev.secondary_colors.join(", "));
      }
      if (ev.material && !material) setMaterial(ev.material);
      if (ev.shape && !shape) setShape(ev.shape);
      if (ev.condition && !condition) setCondition(ev.condition);
      if (ev.distinctive_features.length && !distinctiveText) {
        setDistinctiveText(ev.distinctive_features.join(", "));
      }
      if (ev.visible_markings.length && !markingsText) {
        setMarkingsText(ev.visible_markings.join(", "));
      }
      if (!title.trim() && res.suggested_title) {
        setTitle(res.suggested_title);
      }
      if (description.trim().length < 15 && res.suggested_description) {
        setDescription(res.suggested_description);
      }
    },
  });

  const createMutation = useMutation({
    mutationFn: api.createReport,
    onSuccess: async (res) => {
      setCreatedResult(res);
      await queryClient.invalidateQueries();
    },
    onError: (err) => {
      setSubmitError(err instanceof Error ? err.message : "Failed to submit report.");
    },
  });

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList?.length) return;
    setUploadError(null);
    const remainingSlots = Math.max(0, 3 - photos.length);
    const chosen = Array.from(fileList).slice(0, remainingSlots);
    if (!chosen.length) {
      setUploadError("Maximum of 3 images allowed per report.");
      return;
    }

    setUploadingPhoto(true);
    try {
      for (const f of chosen) {
        const uploaded = await api.uploadMedia(f);
        setPhotos((prev) => [...prev, { media: uploaded, previewName: f.name }]);
      }
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Image upload failed.");
    } finally {
      setUploadingPhoto(false);
    }
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    void handleFiles(e.dataTransfer.files);
  };

  const handleFileInput = (e: ChangeEvent<HTMLInputElement>) => {
    void handleFiles(e.target.files);
    e.target.value = "";
  };

  const splitCsv = (raw: string) =>
    raw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

  const validateStep1 = (): boolean => {
    const parsed = reportSchema.pick({ title: true, category: true, description: true }).safeParse({
      title,
      category,
      description,
    });
    if (!parsed.success) {
      const next: Record<string, string> = {};
      for (const issue of parsed.error.issues) {
        const key = String(issue.path[0] ?? "form");
        next[key] = issue.message;
      }
      setFieldErrors(next);
      return false;
    }
    setFieldErrors({});
    return true;
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    const parsed = reportSchema.safeParse({
      title,
      category,
      description,
      location_text: locationText,
      event_time: eventTime,
    });
    const nextErrors: Record<string, string> = {};
    if (!parsed.success) {
      for (const issue of parsed.error.issues) {
        const key = String(issue.path[0] ?? "form");
        nextErrors[key] = issue.message;
      }
    }
    if (isFound) {
      if (verificationPrompt.trim().length < 5) {
        nextErrors.verificationPrompt =
          "Found items require an undisclosed verification question (min 5 chars).";
      }
      if (!verificationAnswer.trim()) {
        nextErrors.verificationAnswer = "Provide the expected verification answer.";
      }
    }
    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors);
      return;
    }
    setFieldErrors({});

    const lat = latitudeText.trim() ? Number(latitudeText) : null;
    const lon = longitudeText.trim() ? Number(longitudeText) : null;

    createMutation.mutate({
      report_type: mode,
      title: title.trim(),
      category: category.trim(),
      description: description.trim(),
      brand: brand.trim() || null,
      model_name: modelName.trim() || null,
      primary_color: primaryColor.trim() || null,
      secondary_colors: splitCsv(secondaryColorsText),
      material: material.trim() || null,
      shape: shape.trim() || null,
      condition: condition.trim() || null,
      distinctive_features: splitCsv(distinctiveText),
      visible_markings: splitCsv(markingsText),
      location_text: locationText.trim(),
      latitude: lat !== null && Number.isFinite(lat) ? lat : null,
      longitude: lon !== null && Number.isFinite(lon) ? lon : null,
      event_time: new Date(eventTime).toISOString(),
      media_ids: photos.map((p) => p.media.media_id),
      confidential_details: confidentialDetails.trim() || null,
      private_contact: privateContact.trim() || null,
      verification_questions: isFound
        ? [
            {
              prompt: verificationPrompt.trim(),
              expected_answer: verificationAnswer.trim(),
            },
          ]
        : [],
      auto_investigate: true,
    });
  };

  if (createdResult) {
    const inv = createdResult.investigation;
    return (
      <Card className="mx-auto max-w-2xl p-6 sm:p-8 space-y-5">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-500">
            <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-bold">
              {isFound ? "Found" : "Lost"} Item Report Created &amp; Investigated
            </h1>
            <p className="text-xs text-muted">Report ID: {createdResult.report.id}</p>
          </div>
        </div>

        <p className="text-sm text-muted">
          Your report <strong>{createdResult.report.title}</strong> was persisted securely and
          investigated automatically across {inv?.total_candidates_scanned ?? 0} opposite-type
          candidate(s), uncovering <strong>{inv?.matches_found ?? 0}</strong> ranked match(es).
        </p>

        <div className="flex flex-wrap gap-3 pt-2">
          {inv && (
            <Button variant="primary" onClick={() => navigate(`/investigations?id=${inv.id}`)}>
              View Investigation Trace
            </Button>
          )}
          <Button
            variant="accent"
            onClick={() => navigate(`/matches?report_id=${createdResult.report.id}`)}
          >
            Open Match Explorer
          </Button>
          <Link to="/dashboard">
            <Button variant="secondary">Return to Dashboard</Button>
          </Link>
        </div>
      </Card>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            {isFound ? "Report Found Item" : "Report Lost Item"}
          </h1>
          <p className="text-sm text-muted">
            {isFound
              ? "Extract observable evidence from found item photos and configure an undisclosed verification question."
              : "Describe your missing belonging and let Reclaim AI investigate matching found reports."}
          </p>
        </div>
        <Badge tone={isFound ? "accent" : "warning"}>
          Step {step} of 3
        </Badge>
      </div>

      {/* Stepper */}
      <nav aria-label="Report Workflow Steps" className="grid grid-cols-3 gap-2">
        {[
          { num: 1, label: "1. Photos & Description" },
          { num: 2, label: "2. Extracted Attributes" },
          { num: 3, label: isFound ? "3. Location & Verification" : "3. Location & Secrets" },
        ].map((s) => (
          <button
            key={s.num}
            type="button"
            onClick={() => {
              if (s.num === 1 || validateStep1()) setStep(s.num as 1 | 2 | 3);
            }}
            className={`rounded-lg border px-3 py-2 text-xs font-semibold transition-colors text-left ${
              step === s.num
                ? "border-primary bg-primary/15 text-indigo-700 dark:text-indigo-300"
                : "border-border bg-card text-muted hover:text-foreground"
            }`}
          >
            {s.label}
          </button>
        ))}
      </nav>

      <form onSubmit={handleSubmit} noValidate>
        <Card className="p-6 space-y-6">
          {submitError && <AlertBanner tone="error" title="Submission Error" description={submitError} />}

          {step === 1 && (
            <div className="space-y-5">
              {/* Drag & Drop Image Upload */}
              <div className="space-y-2">
                <span className="block text-sm font-medium">
                  Item Photographs (optional, max 3 · EXIF metadata automatically stripped)
                </span>
                <div
                  onDragOver={(e) => {
                    e.preventDefault();
                    setIsDragging(true);
                  }}
                  onDragLeave={() => setIsDragging(false)}
                  onDrop={handleDrop}
                  className={`rounded-xl border-2 border-dashed p-6 text-center transition-colors ${
                    isDragging
                      ? "border-primary bg-primary/10"
                      : "border-border bg-bg hover:border-primary/50"
                  }`}
                >
                  <ImagePlus className="mx-auto h-7 w-7 text-muted" aria-hidden="true" />
                  <p className="mt-2 text-sm font-medium">
                    Drag and drop JPEG, PNG, or WEBP images here
                  </p>
                  <p className="text-xs text-muted">
                    Images are re-encoded cleanly up to 1024px to strip GPS/EXIF metadata.
                  </p>
                  <label className="mt-3 inline-flex cursor-pointer items-center gap-2 rounded-lg border border-border bg-card px-3.5 py-2 text-xs font-semibold hover:bg-surface">
                    <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{uploadingPhoto ? "Sanitizing & Uploading..." : "Choose Images"}</span>
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      multiple
                      onChange={handleFileInput}
                      className="sr-only"
                    />
                  </label>
                </div>

                {uploadError && (
                  <p role="alert" className="text-xs font-medium text-rose-500">
                    {uploadError}
                  </p>
                )}

                {photos.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
                    {photos.map((p) => (
                      <div
                        key={p.media.media_id}
                        className="rounded-lg border border-border bg-bg p-2 space-y-2"
                      >
                        <img
                          src={p.media.media_url}
                          alt={`Uploaded preview of ${p.previewName}`}
                          className="h-28 w-full rounded object-cover"
                        />
                        <div className="flex items-center justify-between text-xs">
                          <span className="truncate text-muted">{p.previewName}</span>
                          <button
                            type="button"
                            onClick={() =>
                              setPhotos((prev) =>
                                prev.filter((x) => x.media.media_id !== p.media.media_id),
                              )
                            }
                            className="text-rose-500 hover:underline inline-flex items-center gap-1"
                            aria-label={`Remove ${p.previewName}`}
                          >
                            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                            Remove
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <Field
                  id="report-title"
                  label="Item Name / Title"
                  required
                  error={fieldErrors.title}
                >
                  <TextInput
                    id="report-title"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="e.g., Black Peak Design Everyday Backpack"
                    aria-invalid={Boolean(fieldErrors.title)}
                  />
                </Field>

                <Field id="report-category" label="Category" required error={fieldErrors.category}>
                  <SelectInput
                    id="report-category"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                  >
                    {ITEM_CATEGORIES.map((c) => (
                      <option key={c.value} value={c.value}>
                        {c.label}
                      </option>
                    ))}
                  </SelectInput>
                </Field>
              </div>

              <Field
                id="report-description"
                label="Detailed Public Description"
                required
                hint="Describe visible color, brand, material, condition, and non-secret clues."
                error={fieldErrors.description}
              >
                <TextArea
                  id="report-description"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Black nylon commuter backpack with gray dividers and a yellow carabiner clipped to the side strap..."
                  aria-invalid={Boolean(fieldErrors.description)}
                />
              </Field>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
                <Button
                  variant="accent"
                  onClick={() => analyzeMutation.mutate()}
                  disabled={analyzeMutation.isPending || (!description.trim() && !photos.length)}
                >
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                  {analyzeMutation.isPending
                    ? "Extracting Structured Clues..."
                    : "AI Extract Evidence"}
                </Button>

                <Button
                  variant="primary"
                  onClick={() => {
                    if (validateStep1()) setStep(2);
                  }}
                >
                  Continue to Attributes
                </Button>
              </div>

              {analyzeMutation.isError && (
                <AlertBanner
                  tone="error"
                  title="AI Evidence Extraction Failed"
                  description={
                    analyzeMutation.error instanceof Error
                      ? analyzeMutation.error.message
                      : "Unable to analyze item evidence right now."
                  }
                />
              )}

              {analysis &&
                (() => {
                  const meta = providerStatusMeta(analysis.provider_status, analysis.analysis_mode);
                  return (
                    <AlertBanner
                      tone={
                        meta.tone === "accent"
                          ? "success"
                          : meta.tone === "danger"
                            ? "warning"
                            : "info"
                      }
                      title={`Evidence extracted via ${meta.label}${analysis.cached ? " (Cached)" : ""}`}
                      description={
                        analysis.provider_warning ??
                        `Model: ${analysis.model_identifier}. Attributes below have been prefilled for review.`
                      }
                    />
                  );
                })()}
            </div>
          )}

          {step === 2 && (
            <div className="space-y-5">
              <div className="flex items-center justify-between">
                <p className="text-sm text-muted">
                  Review and refine extracted attributes before matching. Unknown fields stay blank
                  rather than guessing.
                </p>
                {analysis?.evidence.uncertain_attributes.length ? (
                  <Badge tone="warning">
                    {analysis.evidence.uncertain_attributes.length} uncertain
                  </Badge>
                ) : null}
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <Field id="attr-brand" label="Brand">
                  <TextInput
                    id="attr-brand"
                    value={brand}
                    onChange={(e) => setBrand(e.target.value)}
                    placeholder="e.g., Peak Design, Sony"
                  />
                </Field>
                <Field id="attr-model" label="Model">
                  <TextInput
                    id="attr-model"
                    value={modelName}
                    onChange={(e) => setModelName(e.target.value)}
                    placeholder="e.g., Everyday 20L"
                  />
                </Field>
                <Field id="attr-color" label="Primary Color">
                  <TextInput
                    id="attr-color"
                    value={primaryColor}
                    onChange={(e) => setPrimaryColor(e.target.value)}
                    placeholder="e.g., black, silver"
                  />
                </Field>
                <Field id="attr-secondary" label="Secondary Colors (comma-separated)">
                  <TextInput
                    id="attr-secondary"
                    value={secondaryColorsText}
                    onChange={(e) => setSecondaryColorsText(e.target.value)}
                    placeholder="gray, yellow"
                  />
                </Field>
                <Field id="attr-material" label="Material">
                  <TextInput
                    id="attr-material"
                    value={material}
                    onChange={(e) => setMaterial(e.target.value)}
                    placeholder="nylon, aluminum, leather"
                  />
                </Field>
                <Field id="attr-shape" label="Shape / Form">
                  <TextInput
                    id="attr-shape"
                    value={shape}
                    onChange={(e) => setShape(e.target.value)}
                    placeholder="rectangular, oval"
                  />
                </Field>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <Field id="attr-condition" label="Observable Condition">
                  <TextInput
                    id="attr-condition"
                    value={condition}
                    onChange={(e) => setCondition(e.target.value)}
                    placeholder="good, used, scratched"
                  />
                </Field>
                <Field id="attr-markings" label="Visible Markings / Logos (comma-separated)">
                  <TextInput
                    id="attr-markings"
                    value={markingsText}
                    onChange={(e) => setMarkingsText(e.target.value)}
                    placeholder="Mars Rover sticker, RK engraving"
                  />
                </Field>
              </div>

              <Field id="attr-distinctive" label="Distinctive Features (comma-separated)">
                <TextInput
                  id="attr-distinctive"
                  value={distinctiveText}
                  onChange={(e) => setDistinctiveText(e.target.value)}
                  placeholder="yellow carabiner on side strap, scuff on bottom corner"
                />
              </Field>

              <div className="flex justify-between border-t border-border pt-4">
                <Button variant="secondary" onClick={() => setStep(1)}>
                  Back
                </Button>
                <Button variant="primary" onClick={() => setStep(3)}>
                  Continue to Location &amp; Privacy
                </Button>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field
                  id="loc-text"
                  label={isFound ? "Approximate Found Area" : "Approximate Lost Area"}
                  required
                  hint="Use a public landmark or building; avoid sharing home addresses."
                  error={fieldErrors.location_text}
                >
                  <TextInput
                    id="loc-text"
                    value={locationText}
                    onChange={(e) => setLocationText(e.target.value)}
                    placeholder="Central University Library, 2nd Floor"
                  />
                </Field>

                <Field
                  id="event-time"
                  label={isFound ? "Date & Time Found" : "Approximate Date & Time Lost"}
                  required
                  error={fieldErrors.event_time}
                >
                  <TextInput
                    id="event-time"
                    type="datetime-local"
                    value={eventTime}
                    onChange={(e) => setEventTime(e.target.value)}
                  />
                </Field>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <Field id="loc-lat" label="Approximate Latitude (optional)">
                  <TextInput
                    id="loc-lat"
                    type="number"
                    step="any"
                    value={latitudeText}
                    onChange={(e) => setLatitudeText(e.target.value)}
                    placeholder="12.9716"
                  />
                </Field>
                <Field id="loc-lon" label="Approximate Longitude (optional)">
                  <TextInput
                    id="loc-lon"
                    type="number"
                    step="any"
                    value={longitudeText}
                    onChange={(e) => setLongitudeText(e.target.value)}
                    placeholder="77.5946"
                  />
                </Field>
              </div>

              <div className="rounded-xl border border-primary/30 bg-primary/5 p-4 space-y-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-indigo-700 dark:text-indigo-300">
                  <Lock className="h-4 w-4" aria-hidden="true" />
                  {isFound
                    ? "Undisclosed Ownership Verification Question"
                    : "Confidential Ownership Protection"}
                </div>

                {isFound ? (
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field
                      id="verif-prompt"
                      label="Verification Question for Claimants"
                      required
                      hint="Shown to potential claimants; keep specific to non-public proof."
                      error={fieldErrors.verificationPrompt}
                    >
                      <TextInput
                        id="verif-prompt"
                        value={verificationPrompt}
                        onChange={(e) => setVerificationPrompt(e.target.value)}
                        placeholder="What sticker is inside the front laptop sleeve?"
                      />
                    </Field>
                    <Field
                      id="verif-answer"
                      label="Expected Secret Answer"
                      required
                      hint="Hashed with salted scrypt; never stored in plaintext or exposed."
                      error={fieldErrors.verificationAnswer}
                    >
                      <TextInput
                        id="verif-answer"
                        type="password"
                        value={verificationAnswer}
                        onChange={(e) => setVerificationAnswer(e.target.value)}
                        placeholder="Secret answer"
                      />
                    </Field>
                  </div>
                ) : (
                  <Field
                    id="conf-details"
                    label="Confidential Ownership Details (optional)"
                    hint="Stored privately for your session only; never exposed publicly or sent to Gemini."
                  >
                    <TextArea
                      id="conf-details"
                      value={confidentialDetails}
                      onChange={(e) => setConfidentialDetails(e.target.value)}
                      placeholder="Serial number, inner pocket contents, engraving details..."
                    />
                  </Field>
                )}

                <Field
                  id="priv-contact"
                  label="Private Contact Note (optional, owner-only)"
                  hint="Never included in public endpoints."
                >
                  <TextInput
                    id="priv-contact"
                    value={privateContact}
                    onChange={(e) => setPrivateContact(e.target.value)}
                    placeholder="Campus extension or preferred safe desk handoff note"
                  />
                </Field>
              </div>

              <div className="flex justify-between border-t border-border pt-4">
                <Button variant="secondary" onClick={() => setStep(2)}>
                  Back
                </Button>
                <Button variant="primary" type="submit" disabled={createMutation.isPending}>
                  {createMutation.isPending
                    ? "Submitting & Running Investigation..."
                    : `Submit ${isFound ? "Found" : "Lost"} Report & Investigate`}
                </Button>
              </div>
            </div>
          )}
        </Card>
      </form>
    </div>
  );
}
