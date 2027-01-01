// The review of a version: the PDF of the viewer and the converted Markdown side by side, the
// editor and its preview, the warnings that lead to their page, and the publication
// (docs/design/documents.md, 4.3). The answers depend above all on this conversion.
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { useLoad } from "@queve/ui-kit/load";
import * as client from "./manage";
import { navigate } from "../app/router";
import { Editor, type EditorHandle } from "./Editor";
import { Badge, Button, Confirm, Notice } from "../forms/ui";
import { t } from "../texts";

const PdfView = lazy(() => import("../viewer/PdfView"));

/** `api`: the base of the routes of its collection; `base`: the address of its pages. */
export function Review({ api, base, slug, doc, number, onChanged }: { api: string; base: string; slug: string; doc: number; number: number; onChanged: () => void }) {
  const { data, failed: error, setData } = useLoad(() => client.reviewData(api, base, doc, number), `${api}/${doc}/${number}`, {
    done: (found) => setText(found.markdown),
  });
  const [text, setText] = useState("");
  const [tab, setTab] = useState<"markdown" | "preview">("markdown");
  const [preview, setPreview] = useState("");
  const [page, setPage] = useState<{ n: number; key: number } | null>(null);
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [publishing, setPublishing] = useState(false);
  const editor = useRef<EditorHandle>(null);


  useEffect(() => {
    if (tab !== "preview" || !data) return;
    const timer = setTimeout(() => {
      client.preview(api, doc, number, text).then((r) => setPreview(r.html)).catch(() => undefined);
    }, 400);
    return () => clearTimeout(timer);
  }, [tab, text, api, doc, number, data]);

  const showPage = useCallback((n: number) => setPage({ n, key: Date.now() }), []);

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!data) return <p className="text-text-secondary">{t("Loading…")}</p>;
  const { version } = data;
  const changed = text !== data.markdown;

  const save = async () => {
    try {
      const saved = await client.correct(api, base, doc, number, text);
      setData(saved);
      setMessage({ tone: "ok", text: t("Correction saved. It is kept when indexing again, as long as you do not replace the original.")
        + (saved.version.status === "published" ? t(" Publish again to apply it.") : "") });
    } catch (e) {
      setMessage({ tone: "error", text: e instanceof ApiError ? e.message : t("It could not be saved.") });
    }
  };
  const publish = async () => {
    try {
      if (changed) await client.correct(api, base, doc, number, text);
      await client.publish(api, doc, number);
      onChanged();
      navigate(`${base}manage/docs/${slug}/`);
    } catch (e) {
      setPublishing(false);
      setMessage({ tone: "error", text: e instanceof ApiError ? e.message : t("It could not be published.") });
    }
  };

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <a href={`${base}manage/docs/${slug}/`} onClick={(e) => { e.preventDefault(); navigate(`${base}manage/docs/${slug}/`); }} className="text-sm underline">{data.document.title}</a>
        <span aria-hidden>›</span>
        <h1 className="text-lg font-semibold">{t("Review the conversion (v{0})", version.number)}</h1>
        <Badge tone={version.status === "review" ? "warn" : "neutral"}>{version.statusLabel}</Badge>
        {data.editable ? (
          <span className="ml-auto flex gap-2">
            <Button onClick={save} disabled={!changed}>{t("Save the correction")}</Button>
            <Button kind="primary" onClick={() => setPublishing(true)}>{version.status === "published" ? t("Publish again") : t("Publish")}</Button>
          </span>
        ) : null}
      </div>
      <p className="text-sm text-text-secondary">
        {t("It is what is split, what the model reads and what the viewer shows. Headings with #, ##…; each heading gives an anchor for the citations. Leave the marks <!-- page N -->: they say the pages of the original. In regulations, each article has to be a heading.")}
      </p>
      {version.warnings.length ? (
        <Notice tone="warn">
          <ul className="list-disc pl-4">
            {version.warnings.map((w) => (
              <li key={w.text}>{w.text}{" "}
                {w.pages.map((p) => (
                  <button key={p} type="button" className="mr-1 underline" onClick={() => { showPage(p); editor.current?.goToPage(p); }}>{t("page {0}", p)}</button>
                ))}
              </li>
            ))}
          </ul>
        </Notice>
      ) : null}
      {version.viewPdf === "failed" ? <Notice tone="warn">{t("The PDF to show could not be made: the viewer will show the text.")} {version.viewPdfError}</Notice> : null}
      {message ? <Notice tone={message.tone === "ok" ? "ok" : "error"}>{message.text}</Notice> : null}
      <div className="grid min-h-[70vh] gap-3 lg:grid-cols-2">
        <section aria-label={t("Original")} className="flex min-h-[60vh] flex-col overflow-hidden rounded-xl border border-border-light">
          {version.pdf ? (
            <Suspense fallback={<p className="p-4 text-text-secondary">{t("Loading the PDF…")}</p>}>
              <PdfView url={version.pdf} page={page?.n ?? null} boxes={[]} fragment="" focusKey={String(page?.key ?? "")} />
            </Suspense>
          ) : (
            <p className="p-4 text-sm text-text-secondary">
              {version.viewPdf === "pending" ? t("The PDF is being made…") : t("No PDF.")}{" "}
              <a href={data.original} className="underline">{t("Download the original ({0})", version.file)}</a>
            </p>
          )}
        </section>
        <section aria-label={t("Conversion")} className="flex min-h-[60vh] flex-col gap-2">
          <div role="tablist" aria-label={t("Conversion")} className="flex w-fit rounded-lg bg-surface-tertiary p-0.5 text-sm">
            {(["markdown", "preview"] as const).map((value) => (
              <button key={value} type="button" role="tab" aria-selected={tab === value} onClick={() => setTab(value)}
                      className={`rounded-md px-3 py-1 ${tab === value ? "bg-surface-primary font-medium shadow-sm" : "text-text-secondary"}`}>
                {value === "markdown" ? "Markdown" : t("Preview")}
              </button>
            ))}
          </div>
          <div className={tab === "markdown" ? "min-h-0 flex-1" : "hidden"}>
            <Editor ref={editor} value={data.markdown} editable={data.editable} label={t("Conversion in Markdown")} onChange={setText} onPage={showPage} />
          </div>
          {tab === "preview" ? (
            <div className="prose-chat min-h-0 flex-1 overflow-y-auto rounded-xl border border-border-light p-4" data-testid="review-preview"
                 dangerouslySetInnerHTML={{ __html: preview || data.html }} />
          ) : null}
        </section>
      </div>
      <Confirm open={publishing} title={version.status === "published" ? t("Publish again?") : t("Publish this version?")} action={t("Publish")}
               onConfirm={() => void publish()} onCancel={() => setPublishing(false)}>
        {t("It is split by its structure, and the new passages are worked out (the ones that do not change are used again). In some minutes it will be at its address")}
        {data.document.url ? ` (${data.document.url})` : ""}{version.published ? "" : t(", instead of the current version, if there is one")}.
        {changed ? t(" Your correction is saved first.") : ""}
      </Confirm>
    </div>
  );
}
