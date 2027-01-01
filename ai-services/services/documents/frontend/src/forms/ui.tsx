// Small pieces of the screens of the management, in the style of LibreChat.
import type { ReactNode } from "react";
import { ReportLink } from "../app/report";
import { t } from "../texts";

// The button and the confirmation, common to every interface of queve.
export { Button, Confirm } from "@queve/ui-kit/dialogs";

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "ok" | "warn" | "error" }) {
  const colours = { neutral: "border-border-medium", ok: "border-[var(--green-700)] text-[var(--green-700)]", warn: "border-text-warning", error: "border-border-destructive text-text-destructive" };
  return <span className={`inline-block rounded-full border px-2 py-0.5 text-xs ${colours[tone]}`}>{children}</span>;
}

export function Notice({ children, tone = "info" }: { children: ReactNode; tone?: "info" | "warn" | "error" | "ok" }) {
  const border = { info: "border-border-heavy", warn: "border-text-warning", error: "border-border-destructive", ok: "border-[var(--green-700)]" }[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`rounded-lg border-l-4 ${border} bg-surface-secondary px-3 py-2 text-sm`}>
      {children}
      {/* Every message of error offers «Informar» (docs/design/error-monitoring.md, 4.11). */}
      {tone === "error" ? <ReportLink before=" · " className="underline text-text-secondary">{t("Report")}</ReportLink> : null}
    </div>
  );
}

export function Section({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  const id = `section-${title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
  return (
    <section aria-labelledby={id} className="rounded-2xl border border-border-light bg-surface-primary p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 id={id} className="text-base font-semibold">{title}</h2>
        {actions}
      </div>
      {children}
    </section>
  );
}
