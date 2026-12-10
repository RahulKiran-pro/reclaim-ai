import { useState } from "react";
import { Lock, Moon, Sun, Trash2 } from "lucide-react";
import { useTheme } from "@/hooks/useTheme";
import { useSession } from "@/hooks/useSession";
import { AlertBanner, Badge, Button, Card } from "@/components/ui/Primitives";
import { formatDateTime } from "@/utils/format";

export default function SettingsPage() {
  const { theme, setTheme } = useTheme();
  const { session, resetAllData } = useSession();
  const [confirmReset, setConfirmReset] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [resetMessage, setResetMessage] = useState<string | null>(null);

  const handleDeleteAll = async () => {
    try {
      setDeleting(true);
      await resetAllData();
      setConfirmReset(false);
      setResetMessage("All session reports, matches, claims, media, and logs were deleted.");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Workspace Settings &amp; Privacy</h1>
        <p className="text-sm text-muted">
          Manage theme preferences, review session security status, and control your data.
        </p>
      </div>

      {resetMessage && (
        <AlertBanner tone="success" title="Session Data Cleared" description={resetMessage} />
      )}

      {/* Appearance */}
      <Card className="p-6 space-y-4">
        <h2 className="text-base font-semibold">Appearance &amp; Accessibility Theme</h2>
        <p className="text-xs text-muted">
          Choose between the dark detective workspace and crisp light mode. Preference persists
          locally across reloads.
        </p>
        <div className="flex flex-wrap gap-3">
          <Button
            variant={theme === "dark" ? "primary" : "secondary"}
            onClick={() => setTheme("dark")}
            aria-pressed={theme === "dark"}
          >
            <Moon className="h-4 w-4" aria-hidden="true" />
            Dark Theme
          </Button>
          <Button
            variant={theme === "light" ? "primary" : "secondary"}
            onClick={() => setTheme("light")}
            aria-pressed={theme === "light"}
          >
            <Sun className="h-4 w-4" aria-hidden="true" />
            Light Theme
          </Button>
        </div>
      </Card>

      {/* Session Info */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Active Session &amp; Security</h2>
          <Badge tone="accent">
            <Lock className="h-3.5 w-3.5" aria-hidden="true" />
            Signed HttpOnly Cookie + CSRF
          </Badge>
        </div>
        <dl className="grid gap-3 sm:grid-cols-2 text-sm">
          <div>
            <dt className="text-xs text-muted">Session ID</dt>
            <dd className="font-mono text-xs">{session?.session_id ?? "Loading..."}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Expires At</dt>
            <dd className="text-xs">{formatDateTime(session?.expires_at)}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Persistence Backend</dt>
            <dd className="font-mono text-xs">{session?.storage_backend ?? "—"}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Gemini Multimodal Status</dt>
            <dd className="text-xs">
              {session?.gemini_configured
                ? "Configured (Gemini Live)"
                : "Not configured (Deterministic Fallback active)"}
            </dd>
          </div>
        </dl>
      </Card>

      {/* Data Deletion Controls */}
      <Card className="p-6 space-y-4 border-rose-500/30">
        <h2 className="text-base font-semibold text-rose-600 dark:text-rose-400">
          Privacy &amp; Data Deletion
        </h2>
        <p className="text-xs text-muted">
          Permanently remove all reports, uploaded sanitized images, investigations, matches,
          claims, notifications, and audit events associated with your current session and rotate
          to a fresh session credential.
        </p>

        {!confirmReset ? (
          <Button variant="danger" size="sm" onClick={() => setConfirmReset(true)}>
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Delete All Session Data
          </Button>
        ) : (
          <div
            role="alertdialog"
            aria-label="Confirm session data deletion"
            className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-4 space-y-3"
          >
            <p className="text-sm font-semibold">
              Confirm permanent deletion of all records in this session?
            </p>
            <div className="flex gap-2">
              <Button
                variant="danger"
                size="sm"
                onClick={handleDeleteAll}
                disabled={deleting}
              >
                {deleting ? "Deleting..." : "Confirm Delete"}
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setConfirmReset(false)}
                disabled={deleting}
              >
                Cancel
              </Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
