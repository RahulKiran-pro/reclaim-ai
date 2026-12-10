import {
  forwardRef,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";
import { clsx } from "clsx";

export function Card({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={clsx(
        "rounded-xl border border-border bg-card text-foreground shadow-sm",
        className,
      )}
    >
      {children}
    </div>
  );
}

type ButtonVariant = "primary" | "secondary" | "accent" | "danger" | "ghost";
type ButtonSize = "sm" | "md" | "lg";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ variant = "primary", size = "md", className, type = "button", ...props }, ref) => {
    const variants: Record<ButtonVariant, string> = {
      primary:
        "bg-primary text-primary-fg hover:bg-primary-hover shadow-sm disabled:opacity-50",
      secondary:
        "border border-border bg-card text-foreground hover:bg-surface disabled:opacity-50",
      accent:
        "bg-accent text-accent-fg hover:opacity-90 shadow-sm disabled:opacity-50",
      danger:
        "bg-rose-600 text-white hover:bg-rose-700 dark:bg-rose-500 dark:text-slate-950 disabled:opacity-50",
      ghost:
        "text-muted hover:text-foreground hover:bg-surface disabled:opacity-50",
    };
    const sizes: Record<ButtonSize, string> = {
      sm: "px-3 py-1.5 text-xs font-medium rounded-lg",
      md: "px-4 py-2 text-sm font-medium rounded-lg",
      lg: "px-5 py-2.5 text-sm font-semibold rounded-xl",
    };
    return (
      <button
        ref={ref}
        type={type}
        className={clsx(
          "inline-flex items-center justify-center gap-2 transition-colors cursor-pointer disabled:cursor-not-allowed",
          variants[variant],
          sizes[size],
          className,
        )}
        {...props}
      />
    );
  },
);
Button.displayName = "Button";

type BadgeTone = "neutral" | "primary" | "accent" | "success" | "warning" | "danger";

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: BadgeTone;
  className?: string;
}) {
  const tones: Record<BadgeTone, string> = {
    neutral: "border-border bg-surface text-foreground",
    primary:
      "border-indigo-500/35 bg-indigo-500/15 text-indigo-700 dark:text-indigo-300",
    accent:
      "border-teal-600/35 bg-teal-500/15 text-teal-800 dark:text-teal-300",
    success:
      "border-emerald-500/35 bg-emerald-500/15 text-emerald-800 dark:text-emerald-300",
    warning:
      "border-amber-500/35 bg-amber-500/15 text-amber-800 dark:text-amber-300",
    danger:
      "border-rose-500/35 bg-rose-500/15 text-rose-800 dark:text-rose-300",
  };
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

export function ScoreBar({
  label,
  value,
  sublabel,
  tone = "primary",
}: {
  label: string;
  value: number | null;
  sublabel?: string;
  tone?: "primary" | "accent" | "warning" | "danger";
}) {
  const pct = value === null ? 0 : Math.round(value * 100);
  const barColors = {
    primary: "bg-primary",
    accent: "bg-accent",
    warning: "bg-amber-500",
    danger: "bg-rose-500",
  };
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="font-medium text-foreground">{label}</span>
        <span className="font-mono tabular-nums text-muted">
          {value === null ? "Unknown" : `${pct}%`}
          {sublabel ? ` · ${sublabel}` : ""}
        </span>
      </div>
      <div
        className="h-2 w-full overflow-hidden rounded-full bg-surface border border-border/60"
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={value === null ? 0 : pct}
        aria-valuetext={value === null ? "Unknown evidence" : `${pct}%`}
      >
        <div
          className={clsx("h-full rounded-full transition-all duration-300", barColors[tone])}
          style={{ width: `${value === null ? 0 : pct}%` }}
        />
      </div>
    </div>
  );
}

interface FieldWrapperProps {
  id: string;
  label: string;
  required?: boolean;
  hint?: string;
  error?: string;
  children: ReactNode;
}

export function Field({ id, label, required, hint, error, children }: FieldWrapperProps) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-foreground">
        {label}
        {required && (
          <span className="ml-1 text-rose-500" aria-hidden="true">
            *
          </span>
        )}
      </label>
      {children}
      {hint && !error && (
        <p id={`${id}-hint`} className="text-xs text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="text-xs font-medium text-rose-600 dark:text-rose-400">
          {error}
        </p>
      )}
    </div>
  );
}

const inputBaseClass =
  "w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus:border-primary focus:outline-none";

export const TextInput = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input ref={ref} className={clsx(inputBaseClass, className)} {...props} />
  ),
);
TextInput.displayName = "TextInput";

export const TextArea = forwardRef<
  HTMLTextAreaElement,
  TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea ref={ref} className={clsx(inputBaseClass, "min-h-[96px]", className)} {...props} />
));
TextArea.displayName = "TextArea";

export const SelectInput = forwardRef<
  HTMLSelectElement,
  SelectHTMLAttributes<HTMLSelectElement>
>(({ className, children, ...props }, ref) => (
  <select ref={ref} className={clsx(inputBaseClass, className)} {...props}>
    {children}
  </select>
));
SelectInput.displayName = "SelectInput";

export function AlertBanner({
  title,
  description,
  tone = "info",
  action,
}: {
  title: string;
  description?: string;
  tone?: "info" | "success" | "warning" | "error";
  action?: ReactNode;
}) {
  const styles = {
    info: "border-primary/40 bg-primary/10 text-foreground",
    success: "border-emerald-500/40 bg-emerald-500/10 text-foreground",
    warning: "border-amber-500/40 bg-amber-500/10 text-foreground",
    error: "border-rose-500/40 bg-rose-500/10 text-foreground",
  };
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={clsx(
        "flex flex-col gap-2 rounded-xl border p-4 sm:flex-row sm:items-center sm:justify-between",
        styles[tone],
      )}
    >
      <div className="space-y-0.5">
        <p className="text-sm font-semibold">{title}</p>
        {description && <p className="text-xs text-muted">{description}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
