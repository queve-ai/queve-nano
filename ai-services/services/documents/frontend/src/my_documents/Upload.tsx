// «Upload documents» (docs/design/documents-service.md, 3.2): the files dragged or chosen (or a ZIP), the analysis of
// each one before ordering (pages, what it is, the reading it needs, whether it was already converted), the options of
// the batch, its cost and its room; and «Process when possible». Everything is decided here: nothing waits later.
import { Upload as UploadIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { credits, shareOfRemaining } from "@queve/ui-kit/credits";
import { useApp } from "../app/context";
import { Button, Notice, Section } from "../forms/ui";
import { estimate, order, type Batch, type Estimate, type EstimateRow, type Options } from "./api";
import { plural } from "./BatchView";
import { t } from "../texts";

const DEFAULTS: Options = { reading: "auto", figures: "extract", summary: true, card: false, references: false, doi: "none",
  formats: [], originals: true, keep: true };

function what(row: EstimateRow): string {
  if (row.problem) return row.problem;
  const parts = [row.article ? t("article") : "", row.math ? t("formulas") : "", row.scanned ? t("scanned") : ""].filter(Boolean);
  return parts.join(", ") || t("text");
}

const STATUS: Record<string, string> = { new: t("new"), reused: t("already converted"), duplicate: t("duplicate"), skipped: t("it will be left out") };
const READING: Record<string, string> = { full: t("full"), fast: t("quick"), direct: t("as it is") };

/** `team`: what is uploaded is of the team, and it is said before choosing the files. */
export function Upload({ team = false, onOrdered }: { team?: boolean; onOrdered: (batch: Batch) => void }) {
  const priced = useApp().boot.priced !== false;
  const [files, setFiles] = useState<File[]>([]);
  const [options, setOptions] = useState<Options>(DEFAULTS);
  const [touched, setTouched] = useState<Set<keyof Options>>(new Set());
  const [found, setFound] = useState<Estimate | null>(null);
  const [error, setError] = useState("");
  const [progress, setProgress] = useState<number | null>(null);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  // The analysis again when the files or the options change; the card is marked by itself until it is touched.
  useEffect(() => {
    if (!files.length) {
      setFound(null);
      return;
    }
    let live = true;
    const sent: Partial<Options> = Object.fromEntries([...touched].map((name) => [name, options[name]]));
    const timer = setTimeout(() => {
      setError("");
      estimate(files, { ...sent, reading: options.reading, figures: options.figures })
        .then((result) => {
          if (!live) return;
          setFound(result);
          setOptions((current) => ({ ...current, card: touched.has("card") ? current.card : result.options.card,
            references: touched.has("references") ? current.references : result.options.references }));
        })
        .catch((e: unknown) => live && setError(e instanceof ApiError ? e.message : t("It could not be analysed.")));
    }, 300);
    return () => {
      live = false;
      clearTimeout(timer);
    };
    // The options that change the analysis: the reading and the figures (the rest change only the cost a little).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [files, options.reading, options.figures, options.summary, options.card, options.keep]);

  const set = <K extends keyof Options>(name: K, value: Options[K]) => {
    setOptions((current) => ({ ...current, [name]: value }));
    setTouched((current) => new Set(current).add(name));
  };
  const add = (more: File[]) => setFiles((current) => [...current, ...more]);
  const send = async (now = false) => {
    setError("");
    setProgress(0);
    try {
      onOrdered(await order(files, now ? { ...options, now } : options, setProgress));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("It could not be ordered."));
    } finally {
      setProgress(null);
    }
  };
  const radio = <K extends "reading" | "figures" | "doi">(name: K, value: Options[K], label: string) => (
    <label className="flex items-center gap-1.5">
      <input type="radio" name={name} checked={options[name] === value} onChange={() => set(name, value)} className="accent-[var(--accent)]" />
      {label}
    </label>
  );
  const box = (name: "summary" | "card" | "references" | "originals" | "keep", label: string) => (
    <label className="flex items-center gap-1.5">
      <input type="checkbox" checked={options[name]} onChange={(e) => set(name, e.target.checked)} className="accent-[var(--accent)]" />
      {label}
    </label>
  );
  const articles = found?.documents.filter((d) => d.article && !d.problem).length ?? 0;
  const blocked = !found || progress !== null || (!found.new && !found.documents.some((d) => d.status === "reused"))
    || (options.keep && !found.space.fits);
  const pdfs = found?.documents.filter((d) => d.kind === "pdf" && !d.problem).length ?? 0;

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t("Upload documents")}</h1>
      {team ? (
        <Notice tone="info">{t("What you upload here is of the team: every owner and editor of the project can see it, correct it and delete it. The consumers do not see it.")}</Notice>
      ) : null}
      <div
        onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => { event.preventDefault(); setDragging(false); add([...event.dataTransfer.files]); }}
        data-testid="batch-dropzone"
        className={`flex flex-col items-center gap-2 rounded-xl border-2 border-dashed p-6 text-center text-sm ${dragging ? "border-[var(--accent)] bg-surface-hover" : "border-border-medium"}`}
      >
        <UploadIcon size={22} aria-hidden className="text-text-secondary" />
        <p>{t("Drag here the PDF or Word files, or a ZIP, or")}</p>
        <Button kind="primary" onClick={() => input.current?.click()}>{t("Choose files")}</Button>
        <input ref={input} type="file" multiple className="sr-only" aria-label={t("Files of the batch")}
               onChange={(event) => { add([...(event.target.files ?? [])]); event.target.value = ""; }} />
        <p className="text-xs text-text-secondary">{t("PDF (scanned ones too), Word, PowerPoint, Excel, HTML, Markdown or text.")}</p>
      </div>
      {error ? <Notice tone="error">{error}</Notice> : null}
      {files.length && !found && !error ? <p className="text-sm text-text-secondary" role="status">{t("Analysing…")}</p> : null}
      {found ? (
        <>
          <Section title={plural(found.files, t("file"), t("files"))}>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-text-secondary">
                  <tr><th className="py-1">{t("File")}</th><th className="py-1">{t("Pages")}</th><th className="py-1">{t("What it is")}</th><th className="py-1">{t("Reading")}</th><th className="py-1">{t("State")}</th></tr>
                </thead>
                <tbody>
                  {found.documents.map((row) => (
                    <tr key={row.n} className="border-t border-border-light">
                      <td className="py-1.5">{row.name}</td>
                      <td className="py-1.5">{row.problem ? "" : row.pages}</td>
                      <td className={`py-1.5 ${row.problem ? "text-text-destructive" : ""}`}>{what(row)}</td>
                      <td className="py-1.5">{row.status === "new" ? READING[row.reading] ?? row.reading : ""}</td>
                      <td className="py-1.5">{STATUS[row.status] ?? row.status}{row.same_as ? t(" (no. {0})", row.same_as) : ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Section>
          <Section title={t("Options")}>
            <div className="flex flex-col gap-3 text-sm">
              <fieldset className="flex flex-wrap gap-x-4 gap-y-1"><legend className="mb-1 w-full font-medium">{t("Reading")}</legend>
                {radio("reading", "auto", t("Automatic (the one that each needs)"))}{radio("reading", "full", t("Full for all"))}{radio("reading", "fast", t("Quick for all"))}
              </fieldset>
              <fieldset className="flex flex-wrap gap-x-4 gap-y-1"><legend className="mb-1 w-full font-medium">{t("Figures")}</legend>
                {radio("figures", "none", t("No"))}{radio("figures", "extract", t("Extract"))}{radio("figures", "describe", t("Extract and describe"))}
              </fieldset>
              <fieldset className="flex flex-col gap-1"><legend className="mb-1 font-medium">{t("With AI")}</legend>
                {box("summary", t("A summary of each document"))}
                {box("card", t("Reading card{0}", articles ? t(" ({0} of {1} look like articles)", articles, found.files) : ""))}
              </fieldset>
              {pdfs && found.references_available !== false ? (
                <fieldset className="flex flex-col gap-1"><legend className="mb-1 font-medium">{t("References")}</legend>
                  {box("references", t("Extract the header and the references of the PDF files (BibTeX and RIS)"))}
                  {options.references ? (
                    <div className="ml-5 flex flex-col gap-1">
                      {radio("doi", "none", t("Do not look for their DOIs"))}
                      {radio("doi", "documents", t("Complete the data of each document from its DOI"))}
                      {radio("doi", "all", t("Look also for the DOIs of all their references (slow)"))}
                      {options.doi !== "none" ? (
                        <p className="text-xs text-text-secondary">{t("Looking for the DOIs sends their titles to Crossref and OpenAlex: they are public, but they say what you are reading.")}</p>
                      ) : null}
                    </div>
                  ) : null}
                </fieldset>
              ) : null}
              <fieldset className="flex flex-wrap gap-x-4 gap-y-1"><legend className="mb-1 w-full font-medium">{t("Formats")}</legend>
                <span className="w-full text-xs text-text-secondary">{t("Markdown and JSON, always. Also:")}</span>
                {(["docx", "tex"] as const).map((fmt) => (
                  <label key={fmt} className="flex items-center gap-1.5">
                    <input type="checkbox" checked={options.formats.includes(fmt)} className="accent-[var(--accent)]"
                           onChange={(e) => set("formats", e.target.checked ? [...options.formats, fmt] : options.formats.filter((f) => f !== fmt))} />
                    {fmt === "docx" ? t("Word, with the doubts as comments") : "LaTeX"}
                  </label>
                ))}
              </fieldset>
              <fieldset className="flex flex-col gap-1"><legend className="mb-1 font-medium">{t("Result")}</legend>
                {box("originals", t("Include the originals in the ZIP"))}
                {box("keep", team ? t("Keep in the documents of the team for 30 days (about {0} MB of their {1} MB)", found.space.needed_mb, found.space.limit_mb)
                  : t("Keep in «My documents» for 30 days (about {0} MB of your {1} MB)", found.space.needed_mb, found.space.limit_mb))}
              </fieldset>
            </div>
          </Section>
          <p className="text-sm">
            {t("{0} to read", plural(found.new, t("document"), t("documents")))} · {plural(found.pages, t("page"), t("pages"))}{found.pages_full ? t(" ({0} with full reading)", found.pages_full) : ""}
            {priced ? <><br />{t("Estimated cost: {0}", credits(found.estimated_cost))}</> : null}
            {priced && shareOfRemaining(found.estimated_cost, found.remaining) ? `, ${shareOfRemaining(found.estimated_cost, found.remaining)}` : ""}
          </p>
          {options.keep && !found.space.fits ? (
            <Notice tone="warn">{team
              ? t("It does not fit in the documents of the team ({0} of {1} MB used). Delete old documents, or clear «Keep».", found.space.used_mb, found.space.limit_mb)
              : t("It does not fit in «My documents» ({0} of {1} MB used). Delete old documents, or clear «Keep».", found.space.used_mb, found.space.limit_mb)}</Notice>
          ) : null}
          {found.documents.some((d) => d.reading === "fast" && d.status === "new") ? (
            <Notice tone="info">{t("The reading can be wrong in formulas and tables: what is doubtful will be marked in the result, for you to check it.")}</Notice>
          ) : null}
          <div className="flex flex-wrap items-center gap-2">
            <Button kind="primary" onClick={() => void send()} disabled={blocked}>
              {progress !== null ? t("Uploading… {0}%", Math.round(progress * 100)) : t("Process when possible{0}", priced ? ` (${credits(found.estimated_cost)})` : "")}
            </Button>
            {found.estimated_cost_now !== null && progress === null ? (
              <Button onClick={() => void send(true)} disabled={blocked}>{priced ? t("Process now ({0})", credits(found.estimated_cost_now)) : t("Process now")}</Button>
            ) : null}
          </div>
          {found.estimated_cost_now !== null ? (
            <p className="text-xs text-text-secondary">{priced ? t("«Now» goes before the queue, but costs double; in the queue it is half the price. Only for one document.")
              : t("«Now» goes before the queue. Only for one document.")}</p>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
