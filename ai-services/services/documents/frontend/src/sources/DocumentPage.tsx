// A document of a collection: its versions (with the review of each one), its data, a new version
// (a file or the same web again) and its retirement.
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import * as client from "./manage";
import { navigate } from "../app/router";
import { Form } from "../forms/Form";
import { busy, type DocumentData } from "./types";
import { Badge, Button, Confirm, Notice, Section } from "../forms/ui";
import { t } from "../texts";

const POLL_MS = 3000;

/** `api`: the base of the routes of its collection; `base`: the address of its pages. */
export function DocumentPage({ api, base, doc, onChanged }: { api: string; base: string; doc: number; onChanged: () => void }) {
  const [data, setData] = useState<DocumentData | null>(null);
  const [error, setError] = useState("");
  const [removing, setRemoving] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const [reimport, setReimport] = useState("");
  const load = useCallback(() => client.documentData(api, base, doc).then(setData).catch((e: Error) => setError(e.message)), [api, base, doc]);
  useEffect(() => void load(), [load]);
  useEffect(() => {
    if (!data || !busy({ last: data.versions[0] ?? null })) return;
    const timer = setTimeout(() => void load(), POLL_MS);
    return () => clearTimeout(timer);
  }, [data, load]);

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!data) return <p className="text-text-secondary">{t("Loading…")}</p>;
  const { document } = data;

  const replace = async (form: FormData) => {
    setMessage(null);
    try {
      await client.newVersion(api, doc, form, setProgress);
      await load();
      setMessage({ tone: "ok", text: t("New version uploaded. The published one stays available until you publish this one.") });
      onChanged();
    } catch (e) {
      setMessage({ tone: "error", text: e instanceof ApiError ? e.message : t("It could not be uploaded.") });
    } finally {
      setProgress(null);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <a href={`${base}manage/`} onClick={(e) => { e.preventDefault(); navigate(`${base}manage/`); }} className="text-sm underline">{t("Documents")}</a>
        <span aria-hidden>›</span>
        <h1 className="text-lg font-semibold">{document.title}</h1>
        {document.current ? <a href={document.url} className="ml-auto text-sm underline">{t("See it published")}</a> : <span className="ml-auto text-sm text-text-secondary">{t("It is not published yet.")}</span>}
      </div>
      <Section title={t("Versions")}>
        <ul className="flex flex-col divide-y divide-border-light">
          {data.versions.map((v) => (
            <li key={v.number} className="flex flex-wrap items-center gap-2 py-2 text-sm">
              <span className="font-medium">v{v.number}</span>
              {v.published ? <Badge tone="ok">{t("published")}</Badge> : null}
              <Badge tone={v.status === "failed" ? "error" : v.status === "review" ? "warn" : "neutral"}>{v.statusLabel}</Badge>
              <span className="text-text-secondary">{v.file}{v.source ? ` + ${v.source}` : ""}{v.pages ? t(" · {0} pages", v.pages) : ""}</span>
              {v.viewPdf === "failed" ? <span className="text-xs text-text-secondary">{t("No PDF to show: the text will be seen.")}</span> : null}
              {(v.status === "review" || v.status === "published") ? (
                <a href={v.review} onClick={(e) => { e.preventDefault(); navigate(v.review); }} className="ml-auto underline">
                  {v.status === "review" ? t("Review and publish") : t("See the conversion")}
                </a>
              ) : null}
              {v.error ? <p className="w-full text-xs text-text-destructive">{v.error.slice(0, 300)}</p> : null}
            </li>
          ))}
        </ul>
      </Section>
      <Section title={t("Data of the document")}>
        <Form fields={data.form} submit={t("Save")} saved={t("Changes saved. They apply at once.")}
              onSubmit={async (values) => { await client.saveDocument(api, doc, values); await load(); onChanged(); }} />
      </Section>
      <Section title={t("Replace it with a new version")}>
        <p className="mb-2 text-sm text-text-secondary">{t("The address stays the same. The published version stays available until you publish the new one.")}</p>
        <div className="flex flex-wrap items-center gap-2">
          <Button onClick={() => file.current?.click()} disabled={progress !== null}>{t("Choose a file")}</Button>
          <input ref={file} type="file" className="sr-only" aria-label={t("New version")}
                 onChange={(e) => { const f = e.target.files?.[0]; if (f) { const form = new FormData(); form.append("file", f); void replace(form); } e.target.value = ""; }} />
          <span className="text-sm text-text-secondary">{t("or import it again from")}</span>
          <input type="url" value={reimport} onChange={(e) => setReimport(e.target.value)} placeholder="https://…" aria-label={t("Import again from")}
                 className="min-w-60 flex-1 rounded-lg border border-border-medium bg-surface-primary px-2 py-1.5 text-sm" />
          <Button onClick={() => { const form = new FormData(); form.append("url", reimport); void replace(form); }} disabled={!reimport || progress !== null}>{t("Import")}</Button>
        </div>
        {progress !== null ? <p className="mt-2 text-sm" role="status">{t("Uploading… {0}%", Math.round(progress * 100))}</p> : null}
        {message ? <div className="mt-2"><Notice tone={message.tone === "ok" ? "ok" : "error"}>{message.text}</Notice></div> : null}
      </Section>
      <Section title={t("Remove")}>
        <p className="mb-2 text-sm text-text-secondary">{t("The original, the conversion and the passages are deleted, and its address stops working.")}</p>
        <Button kind="danger" onClick={() => setRemoving(true)}>{t("Remove «{0}»", document.title)}</Button>
      </Section>
      <Confirm open={removing} title={t("Remove «{0}»?", document.title)} action={t("Remove")} kind="danger" onCancel={() => setRemoving(false)}
               onConfirm={async () => { await client.removeDocument(api, doc); setRemoving(false); onChanged(); navigate(`${base}manage/`); }}>
        {t("This cannot be undone.")}
      </Confirm>
    </div>
  );
}
