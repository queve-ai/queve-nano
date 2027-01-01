// «Report a problem» in the app (docs/design/error-monitoring.md, 4.11): in its menu and in every message of
// error, with what the app knows, where the boot says (nothing is painted without a manager of the incidents); the form
// is the one of the portal, in another tab (also from another web).
import { type ReactNode, useContext } from "react";
import type { Boot } from "./boot";
import { collectionOf } from "./boot";
import { AppContext } from "./context";
import { reportUrl } from "@queve/ui-kit/errors";
import { t } from "../texts";

/** The service of the form for the collection of the page. */
export function serviceOf(boot: Boot): string {
  const kind = collectionOf(boot)?.kind;
  return kind === "notebook" ? "notebooks" : kind === "my_documents" ? "documents" : "experts";
}

/** `before`: what separates it from the text it follows, painted only with the link. */
export function ReportLink({ requestId, before, children = t("Report this problem"), className = "underline" }: {
  requestId?: string; before?: ReactNode; children?: string; className?: string;
}) {
  const boot: Boot | undefined = useContext(AppContext)?.boot;
  if (boot?.reportUrl === null) return null;
  const href = reportUrl({
    service: boot ? serviceOf(boot) : "experts", expert: boot ? (collectionOf(boot)?.id ?? "") : "",
    project: boot?.project?.address, requestId,
  }, boot?.reportUrl);
  return <>{before}<a href={href} target="_blank" rel="noopener" className={className}>{children}</a></>;
}

/** The known problems that the administration announces (docs/design/error-monitoring.md, 4.10): a band over
 *  the app while they are on, as in the portal. */
export function ServiceNotices() {
  const notices = useContext(AppContext)?.boot.notices ?? [];
  if (!notices.length) return null;
  return (
    <ul role="status" aria-label={t("Notices of the service")} className="m-0 list-none p-0">
      {notices.map((notice) => (
        <li key={notice} className="border-b border-border-light bg-surface-secondary px-4 py-2 text-sm text-text-primary">
          {notice}<ReportLink before=" · " className="underline text-text-secondary">{t("Does it affect you?")}</ReportLink>
        </li>
      ))}
    </ul>
  );
}
