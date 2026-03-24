import type { ButtonHTMLAttributes, PropsWithChildren } from "react";

import { classNames } from "../lib/utils";

export function LoadingState({ title = "Loading workspace..." }: { title?: string }) {
  return (
    <div className="flex min-h-screen items-center justify-center px-6">
      <div className="panel-card flex max-w-md flex-col items-center gap-4 px-10 py-12 text-center">
        <div className="h-12 w-12 animate-spin rounded-full border-4 border-paper-200 border-t-seal-500" />
        <div>
          <p className="section-label">System Status</p>
          <h1 className="mt-2 text-xl font-semibold text-ink-950">{title}</h1>
        </div>
      </div>
    </div>
  );
}

export function AppShell({ children }: PropsWithChildren) {
  return <div className="min-h-screen p-4 lg:p-6">{children}</div>;
}

type ButtonVariant = "primary" | "secondary" | "ghost";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  busy?: boolean;
  variant?: ButtonVariant;
  fullWidth?: boolean;
}

export function Button({
  busy = false,
  variant = "primary",
  fullWidth = false,
  className,
  children,
  ...props
}: ButtonProps) {
  return (
    <button
      {...props}
      disabled={busy || props.disabled}
      className={classNames(
        "inline-flex items-center justify-center rounded-2xl px-4 py-3 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-60",
        variant === "primary" &&
          "bg-ink-950 text-white shadow-card hover:bg-ink-900",
        variant === "secondary" &&
          "border border-ink-900/10 bg-paper-50 text-ink-950 hover:bg-paper-100",
        variant === "ghost" &&
          "bg-transparent text-ink-800 hover:bg-ink-900/5",
        fullWidth && "w-full",
        className,
      )}
    >
      {busy ? "Working..." : children}
    </button>
  );
}

export function InfoBanner({ tone = "neutral", children }: PropsWithChildren<{ tone?: "neutral" | "error" }>) {
  return (
    <div
      className={classNames(
        "rounded-2xl border px-4 py-3 text-sm",
        tone === "error"
          ? "border-danger-500/20 bg-danger-50 text-danger-600"
          : "border-ink-900/10 bg-white/80 text-ink-800",
      )}
    >
      {children}
    </div>
  );
}

export function TabBar({
  value,
  tabs,
  onChange,
}: {
  value: string;
  tabs: Array<{ value: string; label: string }>;
  onChange: (value: string) => void;
}) {
  return (
    <div className="inline-flex rounded-full border border-ink-900/10 bg-white/75 p-1">
      {tabs.map((tab) => (
        <button
          key={tab.value}
          onClick={() => onChange(tab.value)}
          className={classNames(
            "rounded-full px-4 py-2 text-sm font-medium transition",
            value === tab.value
              ? "bg-ink-950 text-white"
              : "text-ink-700 hover:bg-ink-900/5",
          )}
          type="button"
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}
