// The norms that another one of the expert seems to repeal, above its documents: a person decides each one. Without any, nothing is shown.
import { ApiError, getJSON, postJSON } from "@queve/ui-kit/api";
import { useEffect, useState } from "react";
import { t } from "../texts";

interface Repeal { document: { id: number; title: string }; by: { id: number; title: string }; quote: string }

/** `version`: what there is in the expert, which is asked again if it changes. `changed`: a norm is no longer in force, and the list of the documents has to be read again. */
export function Repeals({ api, version, changed }: { api: string; version: string; changed: () => Promise<void> }) {
  const [found, setFound] = useState<Repeal[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    getJSON<{ data: Repeal[] }>(`${api}/repeals`).then(({ data }) => live && setFound(data)).catch(() => undefined);
    return () => {
      live = false;
    };
  }, [api, version]);
  const decide = async (one: Repeal, repealed: boolean) => {
    setBusy(true);
    setError("");
    try {
      setFound((await postJSON<{ data: Repeal[] }>(`${api}/repeals`, { document: one.document.id, by: one.by.id, repealed })).data);
      await changed();
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : t("It could not be saved. Try again."));
    } finally {
      setBusy(false);
    }
  };
  if (!found.length) return null;
  const button = "rounded-lg border border-border-medium px-3 py-1.5 text-sm hover:bg-surface-hover disabled:opacity-50";
  return (
    <section aria-label={t("Norms that seem to be repealed")} className="mb-3 flex flex-col gap-3 rounded-2xl border border-border-light bg-surface-primary p-4 text-sm">
      <h2 className="font-semibold">{t("Norms that seem to be repealed")}</h2>
      <p className="text-text-secondary">{t("If one still applies to somebody, such as who began before the new one, say that it is in force: the expert tells them apart. What is repealed is never used in the answers.")}</p>
      <ul className="flex flex-col gap-4">
        {found.map((one) => (
          <li key={one.document.id}>
            <p>{t("«{0}» seems to be repealed by «{1}», which says:", one.document.title, one.by.title)}</p>
            <blockquote className="my-2 border-l-2 border-border-medium pl-3 text-text-secondary">{one.quote}</blockquote>
            <div className="flex flex-wrap gap-2">
              <button type="button" className={button} disabled={busy} aria-label={t("«{0}» is repealed", one.document.title)}
                      onClick={() => void decide(one, true)}>{t("It is repealed")}</button>
              <button type="button" className={button} disabled={busy} aria-label={t("«{0}» is in force", one.document.title)}
                      onClick={() => void decide(one, false)}>{t("It is in force")}</button>
            </div>
          </li>
        ))}
      </ul>
      {error ? <p role="alert" className="text-text-destructive">{error}</p> : null}
    </section>
  );
}
