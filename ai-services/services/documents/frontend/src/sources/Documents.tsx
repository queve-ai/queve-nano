// The documents of a collection: upload several at once by dragging them, with the progress of
// each upload and, live, the state of their conversion, their PDF and their indexing; import from
// a web; order, filter and act on several at once (docs/design/documents.md, 3.6).
import { ArrowDown, ArrowUp, FileText, Folder, Link2, Upload } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import * as client from "./manage";
import { navigate } from "../app/router";
import { FieldInput, Form, initialValues, type Values } from "../forms/Form";
import type { DocumentRow, DocumentsData } from "./types";
import { Badge, Button, Confirm, Notice, Section } from "../forms/ui";
import { t } from "../texts";

interface Uploading {
  key: string;
  name: string;
  progress: number;
  error: string;
  done: boolean;
}

/** One document with all its data: title, address, visibility and, for a PDF, its source to index. */
function UploadOne({ api, fields, onDone }: { api: string; fields: DocumentsData["upload"]; onDone: () => Promise<void> }) {
  const [values, setValues] = useState<Values>(() => initialValues(fields));
  const [files, setFiles] = useState<Record<string, File | null>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [progress, setProgress] = useState<number | null>(null);
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const send = async (event: React.FormEvent) => {
    event.preventDefault();
    const form = new FormData();
    Object.entries(values).forEach(([name, value]) => form.append(name, String(value ?? "")));
    Object.entries(files).forEach(([name, file]) => file && form.append(name, file));
    setMessage(null);
    try {
      await client.upload(api, form, setProgress);
      setErrors({});
      setMessage({ tone: "ok", text: t("Uploaded. When the conversion ends, review it and publish the document.") });
      await onDone();
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(Object.fromEntries(Object.entries(error.fields).map(([name, list]) => [name, list.map((e) => e.message).join(" ")])));
        setMessage({ tone: "error", text: error.message });
      }
    } finally {
      setProgress(null);
    }
  };
  return (
    <form onSubmit={send} noValidate className="flex flex-col gap-1" aria-label={t("Upload a document with its data")}>
      {fields.map((field) =>
        field.type === "file" ? (
          <div key={field.name} className="flex flex-col gap-1 py-1">
            <label htmlFor={`one-${field.name}`} className="text-sm font-medium">{field.label}</label>
            <input id={`one-${field.name}`} type="file" onChange={(e) => setFiles((current) => ({ ...current, [field.name]: e.target.files?.[0] ?? null }))}
                   aria-describedby={field.help ? `one-${field.name}-help` : undefined} className="text-sm" />
            {field.help ? <p id={`one-${field.name}-help`} className="text-xs text-text-secondary">{field.help}</p> : null}
            {errors[field.name] ? <p className="text-xs text-text-destructive">{errors[field.name]}</p> : null}
          </div>
        ) : (
          <FieldInput key={field.name} field={field} value={values[field.name]} error={errors[field.name]}
                      onChange={(value) => setValues((current) => ({ ...current, [field.name]: value }))} />
        ),
      )}
      {message ? <Notice tone={message.tone === "ok" ? "ok" : "error"}>{message.text}</Notice> : null}
      <div className="pt-2">
        <Button kind="primary" type="submit" disabled={progress !== null}>{progress !== null ? t("Uploading… {0}%", Math.round(progress * 100)) : t("Upload")}</Button>
      </div>
    </form>
  );
}

const STATUS_TONE: Record<string, "neutral" | "ok" | "warn" | "error"> = {
  converting: "neutral", review: "warn", indexing: "neutral", published: "ok", failed: "error", superseded: "neutral",
};
type Action = "publish" | "folder" | "public" | "restricted" | "remove";
const ACTIONS: Record<Action, string> = { publish: t("Publish"), folder: t("Move to a folder"), public: t("Make public"), restricted: t("Make restricted"), remove: t("Remove") };

/** `api`: the base of the routes of the collection; `onRefresh`: its data asked again, after a change. */
export function Documents({ api, data, onRefresh }: { api: string; data: DocumentsData; onRefresh: () => Promise<void> }) {
  const [uploads, setUploads] = useState<Uploading[]>([]);
  const [dragging, setDragging] = useState(false);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [filter, setFilter] = useState("");
  const [status, setStatus] = useState("");
  const [asking, setAsking] = useState<Action | null>(null);
  const [folder, setFolder] = useState("");
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [oneOpen, setOneOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const rows = useMemo(
    () => data.documents.filter((d) => d.title.toLowerCase().includes(filter.toLowerCase()) && (!status || d.last?.status === status)),
    [data.documents, filter, status],
  );

  const refresh = onRefresh;

  const send = async (files: File[]) => {
    const items = files.map((file, i) => ({ key: `${Date.now()}-${i}-${file.name}`, name: file.name, progress: 0, error: "", done: false }));
    setUploads((current) => [...current, ...items]);
    for (const [i, file] of files.entries()) {
      const form = new FormData();
      form.append("file", file);
      const key = items[i].key;
      try {
        await client.upload(api, form, (progress) =>
          setUploads((current) => current.map((u) => (u.key === key ? { ...u, progress } : u))));
        setUploads((current) => current.map((u) => (u.key === key ? { ...u, progress: 1, done: true } : u)));
      } catch (error) {
        const text = error instanceof ApiError ? error.message : t("It could not be uploaded.");
        setUploads((current) => current.map((u) => (u.key === key ? { ...u, error: text } : u)));
      }
      await refresh();
    }
  };

  const act = async (action: Action) => {
    setAsking(null);
    try {
      const result = await client.batch(api, { action, documents: [...picked], ...(action === "folder" ? { folder } : {}) });
      await refresh();
      const failed = result.results.filter((r) => !r.ok);
      const title = (id: number) => data.documents.find((d) => d.id === id)?.title ?? String(id);
      setMessage(failed.length
        ? { tone: "error", text: failed.map((r) => `«${title(r.id)}»: ${r.error}`).join(" ") }
        : { tone: "ok", text: t("Done with {0} document(s).", result.results.length) });
      setPicked(new Set());
    } catch (error) {
      setMessage({ tone: "error", text: error instanceof ApiError ? error.message : t("It could not be done.") });
    }
  };

  const move = async (row: DocumentRow, step: number) => {
    const ids = data.documents.map((d) => d.id);
    const from = ids.indexOf(row.id);
    const to = from + step;
    if (to < 0 || to >= ids.length) return;
    [ids[from], ids[to]] = [ids[to], ids[from]];
    await client.order(api, ids);
    await refresh();
  };

  // Where nothing can be public, every document is restricted: nothing to say, unless one is public from before.
  const visibility = data.canMakePublic || data.documents.some((r) => r.effective === "public");
  const allPicked = rows.length > 0 && rows.every((r) => picked.has(r.id));

  return (
    <div className="flex flex-col gap-4">
      {data.searchNotes?.length ? (
        <Notice tone="warn">
          <span data-testid="search-notes" className="flex flex-col gap-1">{data.searchNotes.map((note) => <span key={note}>{note}</span>)}</span>
        </Notice>
      ) : null}
      {data.canAdd ? (
        <Section title={t("Upload documents")}
                 actions={
                   <span className="flex flex-wrap gap-1">
                     <Button kind="ghost" onClick={() => setOneOpen(!oneOpen)} aria-expanded={oneOpen}><FileText size={15} aria-hidden /> {t("One with its data")}</Button>
                     <Button kind="ghost" onClick={() => setImportOpen(!importOpen)} aria-expanded={importOpen}><Link2 size={15} aria-hidden /> {t("Import from a website")}</Button>
                   </span>
                 }>
          <div
            onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => { event.preventDefault(); setDragging(false); void send([...event.dataTransfer.files]); }}
            data-testid="dropzone"
            className={`flex flex-col items-center gap-2 rounded-xl border-2 border-dashed p-6 text-center text-sm ${dragging ? "border-[var(--accent)] bg-surface-hover" : "border-border-medium"}`}
          >
            <Upload size={22} aria-hidden className="text-text-secondary" />
            <p>{t("Drag the files here, or")}</p>
            <Button kind="primary" onClick={() => input.current?.click()}>{t("Choose files")}</Button>
            <input ref={input} type="file" multiple className="sr-only" aria-label={t("Files to upload")}
                   onChange={(event) => { void send([...(event.target.files ?? [])]); event.target.value = ""; }} />
            <p className="text-xs text-text-secondary">
              {t("Markdown (or a ZIP with images), HTML, DOCX, PDF, PPTX or text; up to {0} MB each. A file with structure (headings) is better than a scanned PDF.", data.space.maxFile)}
            </p>
          </div>
          {uploads.length ? (
            <ul className="mt-3 flex flex-col gap-2" aria-label={t("Uploads")}>
              {uploads.map((u) => (
                <li key={u.key} className="text-sm">
                  <div className="flex justify-between gap-2"><span className="truncate">{u.name}</span>
                    <span className={u.error ? "text-text-destructive" : "text-text-secondary"}>{u.error || (u.done ? t("Uploaded") : `${Math.round(u.progress * 100)} %`)}</span></div>
                  <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-tertiary" role="progressbar" aria-label={t("Upload of {0}", u.name)}
                       aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(u.progress * 100)}>
                    <div className={`h-full ${u.error ? "bg-surface-destructive" : "bg-[var(--accent)]"}`} style={{ width: `${u.progress * 100}%` }} />
                  </div>
                </li>
              ))}
            </ul>
          ) : null}
          {oneOpen ? (
            <div className="mt-4 border-t border-border-light pt-3">
              <UploadOne api={api} fields={data.upload} onDone={refresh} />
            </div>
          ) : null}
          {importOpen ? (
            <div className="mt-4 border-t border-border-light pt-3">
              <Form fields={data.import} submit={t("Import")} saved={t("Imported: it will be converted in some minutes.")}
                    onSubmit={async (values) => { await client.importWeb(api, values); await refresh(); }} />
            </div>
          ) : null}
        </Section>
      ) : (
        <Notice tone="warn">{t("This project does not offer the service «Create experts», or is closed: no documents can be added.")}</Notice>
      )}

      <Section title={t("Documents ({0})", data.documents.length)}>
        <div className="mb-3 flex flex-wrap items-end gap-2">
          <label className="flex flex-col text-xs text-text-secondary">{t("Filter")}
            <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder={t("Title")} className="mt-0.5 rounded-lg border border-border-medium bg-surface-primary px-2 py-1 text-sm text-text-primary" />
          </label>
          <label className="flex flex-col text-xs text-text-secondary">{t("State")}
            <select value={status} onChange={(e) => setStatus(e.target.value)} className="mt-0.5 rounded-lg border border-border-medium bg-surface-primary px-2 py-1 text-sm text-text-primary">
              <option value="">{t("All")}</option><option value="converting">{t("Converting")}</option><option value="review">{t("Waiting for review")}</option>
              <option value="indexing">{t("Indexing")}</option><option value="published">{t("Published")}</option><option value="failed">{t("Error")}</option>
            </select>
          </label>
          {picked.size ? (
            <div className="ml-auto flex flex-wrap gap-1" role="group" aria-label={t("Actions with the selected ones")}>
              {(Object.keys(ACTIONS) as Action[])
                .filter((a) => a !== "public" || data.canMakePublic).filter((a) => a !== "restricted" || visibility)
                .map((a) => <Button key={a} kind={a === "remove" ? "danger" : "secondary"} onClick={() => (a === "remove" || a === "publish" || a === "folder" ? setAsking(a) : void act(a))}>{ACTIONS[a]} ({picked.size})</Button>)}
            </div>
          ) : null}
        </div>
        {message ? <div className="mb-3"><Notice tone={message.tone === "ok" ? "ok" : "error"}>{message.text}</Notice></div> : null}
        {data.documents.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-text-secondary">
                <tr>
                  <th className="w-8 py-1"><input type="checkbox" aria-label={t("Select all")} checked={allPicked}
                                                  onChange={(e) => setPicked(e.target.checked ? new Set(rows.map((r) => r.id)) : new Set())} className="accent-[var(--accent)]" /></th>
                  <th className="py-1">{t("Document")}</th>{visibility ? <th className="py-1">{t("Visibility")}</th> : null}<th className="py-1">{t("State")}</th><th className="py-1">PDF</th><th className="py-1"><span className="sr-only">{t("Order")}</span></th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id} className="border-t border-border-light align-top">
                    <td className="py-2"><input type="checkbox" aria-label={t("Select {0}", row.title)} checked={picked.has(row.id)}
                                                onChange={(e) => setPicked((current) => { const next = new Set(current); if (e.target.checked) next.add(row.id); else next.delete(row.id); return next; })}
                                                className="accent-[var(--accent)]" /></td>
                    <td className="py-2">
                      <a href={row.manage} onClick={(e) => { e.preventDefault(); navigate(row.manage); }} className="flex items-center gap-1.5 font-medium hover:underline">
                        <FileText size={14} aria-hidden /> {row.title}
                      </a>
                      <span className="text-xs text-text-tertiary">
                        {row.folder ? <span className="mr-1 inline-flex items-center gap-0.5"><Folder size={12} aria-hidden /> {row.folder} ·</span> : null}
                        docs/{row.slug}{row.current ? t(" · published v{0}", row.current) : ""}
                      </span>
                      {row.last?.error ? <p className="text-xs text-text-destructive">{row.last.error.slice(0, 200)}</p> : null}
                    </td>
                    {visibility ? <td className="py-2">{row.effective === "public" ? (row.public ? t("Public") : t("Public, waiting for approval")) : t("Restricted")}</td> : null}
                    <td className="py-2">
                      {row.last ? <Badge tone={STATUS_TONE[row.last.status]}>v{row.last.number}: {row.last.statusLabel}</Badge> : null}
                      {row.last?.status === "review" ? (
                        <a href={row.last.review} onClick={(e) => { e.preventDefault(); navigate(row.last!.review); }} className="ml-2 text-xs underline">{t("Review and publish")}</a>
                      ) : null}
                    </td>
                    <td className="py-2 text-xs text-text-secondary">
                      {{ "": "—", pending: t("Being made…"), ready: t("Ready"), failed: t("No PDF: the text will be seen") }[row.last?.viewPdf ?? ""]}
                    </td>
                    <td className="py-2 whitespace-nowrap">
                      <button type="button" aria-label={t("Move «{0}» up", row.title)} onClick={() => void move(row, -1)} className="rounded p-1 hover:bg-surface-hover"><ArrowUp size={14} aria-hidden /></button>
                      <button type="button" aria-label={t("Move «{0}» down", row.title)} onClick={() => void move(row, 1)} className="rounded p-1 hover:bg-surface-hover"><ArrowDown size={14} aria-hidden /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm text-text-secondary">{t("It has no documents yet. Upload the first one, and it will answer about them and cite them. To answer only with its instructions, turn it on in its settings.")}</p>
        )}
        <p className="mt-3 text-xs text-text-secondary">
          {t("Space: {0} MB in this expert; {1} MB{2} in the whole project.", data.space.used, data.space.project, data.space.limit ? t(" of {0}", data.space.limit) : "")}
        </p>
      </Section>
      <Confirm open={asking === "remove"} title={t("Remove {0} document(s)?", picked.size)} action={t("Remove")} kind="danger"
               onConfirm={() => void act("remove")} onCancel={() => setAsking(null)}>
        {t("Their originals, their conversions and their passages are deleted, and their addresses stop working.")}
      </Confirm>
      <Confirm open={asking === "folder"} title={t("Move {0} document(s) to a folder", picked.size)} action={t("Move")}
               onConfirm={() => void act("folder")} onCancel={() => setAsking(null)}>
        <label className="flex flex-col gap-1 text-text-primary">
          <span className="text-sm font-medium">{t("Folder")}</span>
          <input value={folder} onChange={(e) => setFolder(e.target.value)} list="folders" maxLength={120} autoFocus
                 placeholder={t("For example, Theory")} className="rounded-lg border border-border-medium bg-surface-primary px-2 py-1 text-sm" />
          <datalist id="folders">{data.folders.map((f) => <option key={f} value={f} />)}</datalist>
        </label>
        <p className="mt-2">{t("When asking, the documents of a folder go together, and are selected or cleared at once. Empty: outside the folders.")}</p>
      </Confirm>
      <Confirm open={asking === "publish"} title={t("Publish {0} document(s)?", picked.size)} action={t("Publish")}
               onConfirm={() => void act("publish")} onCancel={() => setAsking(null)}>
        {t("The version of each one that waits for review is published as it is: it is better to review the conversion first. The ones already published that are searched only by words are prepared again, to search also by meaning.")}
      </Confirm>
    </div>
  );
}
