import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Bot,
  Eye,
  FlaskConical,
  Lock,
  Moon,
  Scale,
  SearchCheck,
  ShieldCheck,
  Sparkles,
  Sun,
} from "lucide-react";
import { useTheme } from "@/hooks/useTheme";
import { useSession } from "@/hooks/useSession";
import { Badge, Button, Card } from "@/components/ui/Primitives";

const STEPS = [
  {
    step: "01",
    title: "Report Lost or Found",
    desc: "Upload item photos and descriptions. EXIF metadata is stripped automatically and confidential secrets stay isolated.",
  },
  {
    step: "02",
    title: "Multimodal Evidence Extraction",
    desc: "Gemini vision & text analysis (or deterministic fallback) extracts structured brand, color, material, shape, and markings.",
  },
  {
    step: "03",
    title: "Autonomous 5-Agent Investigation",
    desc: "Specialized agents normalize clues, search semantic vectors, compute hybrid scores, and audit verification readiness.",
  },
  {
    step: "04",
    title: "Explainable Hybrid Matching",
    desc: "Review side-by-side supporting signals, contradiction penalties, and missing evidence with transparent similarity weights.",
  },
  {
    step: "05",
    title: "Secret Verification & Recovery",
    desc: "Claimants answer salted scrypt-hashed verification questions, followed by mandatory human finder authorization.",
  },
] as const;

export default function LandingPage() {
  const { theme, toggleTheme } = useTheme();
  const { startDemo } = useSession();
  const navigate = useNavigate();
  const [demoLoading, setDemoLoading] = useState(false);

  const handleLaunchDemo = async () => {
    try {
      setDemoLoading(true);
      await startDemo();
      navigate("/dashboard");
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-bg text-foreground">
      <a href="#landing-main" className="skip-link">
        Skip to main content
      </a>

      <header className="sticky top-0 z-30 border-b border-border bg-sidebar/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-primary-fg font-bold">
              R
            </div>
            <div>
              <span className="block text-sm font-bold tracking-tight">Reclaim AI</span>
              <span className="block text-[11px] text-muted">Lost doesn&apos;t mean gone.</span>
            </div>
          </Link>

          <nav aria-label="Landing Navigation" className="flex items-center gap-2 sm:gap-3">
            <Link
              to="/dashboard"
              className="hidden sm:inline-flex text-sm font-medium text-muted hover:text-foreground px-2 py-1"
            >
              Dashboard
            </Link>
            <Link
              to="/matches"
              className="hidden md:inline-flex text-sm font-medium text-muted hover:text-foreground px-2 py-1"
            >
              Match Explorer
            </Link>
            <Button
              variant="ghost"
              size="sm"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </Button>
            <Button variant="primary" size="sm" onClick={handleLaunchDemo} disabled={demoLoading}>
              <FlaskConical className="h-4 w-4" aria-hidden="true" />
              {demoLoading ? "Seeding Demo..." : "Interactive Demo"}
            </Button>
          </nav>
        </div>
      </header>

      <main id="landing-main" className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:py-16 space-y-20">
        {/* Hero */}
        <section className="grid gap-10 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-7 space-y-6">
            <Badge tone="accent">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Autonomous Multimodal Lost &amp; Found Detective
            </Badge>
            <h1 className="text-4xl font-bold tracking-tight sm:text-5xl leading-[1.12]">
              Turn fragmented lost &amp; found reports into{" "}
              <span className="text-primary">evidence-backed recoveries</span>.
            </h1>
            <p className="max-w-2xl text-base sm:text-lg text-muted leading-relaxed">
              Lost doesn&apos;t mean gone. Reclaim AI analyzes item photos, structured clues,
              geographical proximity, and timelines through a bounded 5-agent investigation
              pipeline—ranking potential matches transparently while protecting confidential
              ownership proof.
            </p>
            <div className="flex flex-wrap gap-3 pt-1">
              <Link to="/report/lost">
                <Button variant="primary" size="lg">
                  Report Lost Item
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Button>
              </Link>
              <Link to="/report/found">
                <Button variant="secondary" size="lg">
                  <SearchCheck className="h-4 w-4" aria-hidden="true" />
                  Report Found Item
                </Button>
              </Link>
              <Button variant="accent" size="lg" onClick={handleLaunchDemo} disabled={demoLoading}>
                <FlaskConical className="h-4 w-4" aria-hidden="true" />
                {demoLoading ? "Initializing Demo..." : "Try 6-Scenario Demo"}
              </Button>
            </div>
          </div>

          <Card className="lg:col-span-5 p-6 space-y-5">
            <div className="flex items-center justify-between border-b border-border pb-3">
              <span className="text-xs font-semibold uppercase tracking-wider text-muted">
                Hybrid Evidence Architecture
              </span>
              <Badge tone="primary">Deterministic Scoring</Badge>
            </div>
            <div className="space-y-3 text-sm">
              {[
                { label: "Semantic Vector Similarity", weight: "35%" },
                { label: "Visual Attribute Alignment", weight: "30%" },
                { label: "Geographical Proximity (Haversine)", weight: "15%" },
                { label: "Temporal Timeline Compatibility", weight: "10%" },
                { label: "Distinctive Markings & Clues", weight: "10%" },
              ].map((item) => (
                <div
                  key={item.label}
                  className="flex items-center justify-between rounded-lg border border-border bg-bg px-3.5 py-2.5"
                >
                  <span className="font-medium text-foreground">{item.label}</span>
                  <span className="font-mono text-xs font-bold text-primary">{item.weight}</span>
                </div>
              ))}
            </div>
            <p className="text-xs text-muted leading-relaxed">
              Contradictory brands, incompatible categories, &gt;100 km gaps, or impossible
              timelines automatically apply penalties and surface explicit warnings.
            </p>
          </Card>
        </section>

        {/* How It Works */}
        <section aria-labelledby="how-it-works-heading" className="space-y-8">
          <div className="space-y-2">
            <h2 id="how-it-works-heading" className="text-2xl font-bold tracking-tight">
              Investigation Workflow: Report to Recovery
            </h2>
            <p className="text-sm text-muted max-w-2xl">
              Every submission executes a real persisted workflow with verifiable step timings,
              evidence coverage metrics, and authorized recovery gates.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {STEPS.map((s) => (
              <Card key={s.step} className="p-5 space-y-2.5">
                <span className="font-mono text-xs font-bold text-accent">STEP {s.step}</span>
                <h3 className="text-sm font-semibold text-foreground">{s.title}</h3>
                <p className="text-xs text-muted leading-relaxed">{s.desc}</p>
              </Card>
            ))}
          </div>
        </section>

        {/* Key AI & Security Pillars */}
        <section aria-labelledby="capabilities-heading" className="grid gap-6 md:grid-cols-3">
          <h2 id="capabilities-heading" className="sr-only">
            Key AI and Security Capabilities
          </h2>
          <Card className="p-6 space-y-3">
            <Eye className="h-6 w-6 text-primary" aria-hidden="true" />
            <h3 className="text-base font-semibold">Multimodal Clues &amp; Transparency</h3>
            <p className="text-sm text-muted leading-relaxed">
              Gemini structured extraction identifies visible brands, colors, materials, and
              markings without inventing unseen attributes, with explicit fallback labeling when
              offline.
            </p>
          </Card>
          <Card className="p-6 space-y-3">
            <Scale className="h-6 w-6 text-accent" aria-hidden="true" />
            <h3 className="text-base font-semibold">Explainable Contradiction Analysis</h3>
            <p className="text-sm text-muted leading-relaxed">
              Missing evidence is dampened rather than treated as a match. Conflicting categories,
              brands, or impossible found-before-lost timestamps are clearly flagged.
            </p>
          </Card>
          <Card className="p-6 space-y-3">
            <Lock className="h-6 w-6 text-primary" aria-hidden="true" />
            <h3 className="text-base font-semibold">Privacy-Preserving Verification</h3>
            <p className="text-sm text-muted leading-relaxed">
              Undisclosed finder questions are stored using salted scrypt hashes, rate-limited
              against brute force, and always require authorized human approval before recovery.
            </p>
          </Card>
        </section>

        {/* Privacy & Trust Banner */}
        <section aria-labelledby="trust-heading">
          <Card className="p-6 sm:p-8 flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
            <div className="space-y-2 max-w-2xl">
              <div className="flex items-center gap-2 text-accent text-xs font-semibold uppercase tracking-wider">
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                Zero-Friction Secure Guest Sessions
              </div>
              <h2 id="trust-heading" className="text-xl font-bold">
                Built for strict privacy, isolated evaluation, and safe handoff
              </h2>
              <p className="text-sm text-muted">
                Signed HttpOnly session cookies, CSRF protection, EXIF stripping on uploaded
                images, and one-click full session data deletion in Settings.
              </p>
            </div>
            <div className="flex flex-wrap gap-3 shrink-0">
              <Link to="/detective">
                <Button variant="secondary">
                  <Bot className="h-4 w-4" aria-hidden="true" />
                  Ask AI Detective
                </Button>
              </Link>
              <Link to="/dashboard">
                <Button variant="primary">Open Workspace</Button>
              </Link>
            </div>
          </Card>
        </section>
      </main>
    </div>
  );
}
