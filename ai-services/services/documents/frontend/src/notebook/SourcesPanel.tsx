// «Sources», in the side bar of a notebook, as in Gemini Notebook (docs/design/notebooks.md, 5): «Add» opens the
// dialog of the sources; «Select all the sources» and the box of each one choose what the chat and the
// materials use; the name opens it in the viewer; while it is converted, its state, in place. Its menu renames it or
// removes it. And the dialog to add them: files (several at once, dragged), a web or a pasted text.
import * as Dialog from "@radix-ui/react-dialog";
import * as Dropdown from "@radix-ui/react-dropdown-menu";
import { ClipboardPaste, FileText, FileUp, Globe, Loader2, MoreVertical, Plus, TriangleAlert, X } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { Button, Notice } from "../forms/ui";
import { upload } from "../sources/manage";
import { modeOf, withMode, type Scope } from "../sources/scope";
import { importWeb, pasteText, type SourceRow } from "./api";
import { t } from "../texts";

const ACCEPT = ".pdf,.docx,.pptx,.xlsx,.md,.markdown,.txt,.html,.htm,.zip,.tex";

interface Props {
  rows: SourceRow[] | null;
  scope: Scope;
  onScope: (scope: Scope) => void;
  onOpen: (row: SourceRow) => void;
  onAdd: () => void;
  onRename: (row: SourceRow, title: string) => void;
  onRemove: (row: SourceRow) => void;
  onReview: (row: SourceRow) => void;
  canAdd: boolean;
  max: number;
  /** Why they are searched only by words, or some of them. */
  wordsOnly?: string;
}

function Box({ checked, mixed, label, onChange }: { checked: boolean; mixed?: boolean; label: string; onChange: (on: boolean) => void }) {
  const box = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (box.current) box.current.indeterminate = Boolean(mixed);
  }, [mixed]);
  return <input ref={box} type="checkbox" checked={checked} aria-label={label} onChange={(e) => onChange(e.target.checked)}
                aria-checked={mixed ? "mixed" : checked}
                className="h-4 w-4 shrink-0 accent-[var(--accent)]" />;
}

export function SourcesPanel({ rows, scope, onScope, onOpen, onAdd, onRename, onRemove, onReview, canAdd, max, wordsOnly }: Props) {
  const [renaming, setRenaming] = useState<number | null>(null);
  const [name, setName] = useState("");
  if (rows === null) return <p className="px-3 text-xs text-text-tertiary">{t("Loading…")}</p>;
  const ready = rows.filter((r) => r.ready).map((r) => r.id);
  const marked = ready.filter((id) => modeOf(scope, id) === "search");
  return (
    <div className="flex flex-col gap-1">
      {canAdd ? (
        <Button onClick={onAdd} className="mx-2 mb-1 justify-center" disabled={rows.length >= max}>
          <Plus size={16} aria-hidden /> {t("Add sources")}
        </Button>
      ) : null}
      {rows.length ? (
        <>
          {wordsOnly ? <p className="px-3 text-xs text-text-secondary">{wordsOnly}</p> : null}
          {ready.length ? (
            <label className="flex items-center justify-between gap-2 rounded-lg px-3 py-1.5 text-xs text-text-secondary">
              {t("Select all the sources")}
              <Box checked={marked.length === ready.length} mixed={marked.length > 0 && marked.length < ready.length}
                   label={t("Select all the sources")}
                   onChange={(on) => onScope(withMode(scope, ready, ready, on ? "search" : "off"))} />
            </label>
          ) : null}
          <ul className="flex flex-col" aria-label={t("Sources")}>
            {rows.map((row) => (
              <li key={row.id} className="group flex items-center gap-1 rounded-lg px-2 hover:bg-surface-hover">
                <span className="text-text-secondary">
                  {row.ready ? <FileText size={16} aria-hidden />
                    : row.status === "failed" ? <TriangleAlert size={16} className="text-text-destructive" aria-label={t("Error")} />
                      : <Loader2 size={16} className="animate-spin" aria-label={t("Converting")} />}
                </span>
                {renaming === row.id ? (
                  <form className="flex-1 py-1" onSubmit={(e) => { e.preventDefault(); onRename(row, name); setRenaming(null); }}>
                    <input autoFocus value={name} onChange={(e) => setName(e.target.value)} onBlur={() => setRenaming(null)}
                           aria-label={t("Name of the source")} maxLength={300}
                           className="w-full rounded-md border border-border-medium bg-surface-primary px-2 py-0.5 text-sm" />
                  </form>
                ) : (
                  <button type="button" onClick={() => row.ready && onOpen(row)} disabled={!row.ready}
                          title={row.ready ? t("Open «{0}»", row.title) : row.status === "failed" ? row.error || t("It could not be converted") : row.statusLabel}
                          className="flex min-w-0 flex-1 flex-col py-1.5 text-left text-sm disabled:cursor-default">
                    <span className="truncate">{row.title}</span>
                    {!row.ready ? (
                      <span className={`truncate text-xs ${row.status === "failed" ? "text-text-destructive" : "text-text-tertiary"}`}>
                        {row.status === "failed" ? t("It could not be converted") : `${row.statusLabel || t("Converting")}…`}
                      </span>
                    ) : null}
                  </button>
                )}
                {canAdd ? (
                  <Dropdown.Root>
                    <Dropdown.Trigger asChild>
                      <button type="button" aria-label={t("More actions: {0}", row.title)}
                              className="rounded-md p-1 text-text-secondary opacity-60 hover:bg-surface-active group-hover:opacity-100">
                        <MoreVertical size={14} aria-hidden />
                      </button>
                    </Dropdown.Trigger>
                    <Dropdown.Portal>
                      <Dropdown.Content align="end" sideOffset={4} className="z-50 min-w-[180px] rounded-xl border border-border-light bg-surface-dialog p-1 text-sm text-text-primary shadow-lg">
                        <Dropdown.Item onSelect={() => { setName(row.title); setRenaming(row.id); }}
                                       className="cursor-pointer rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-surface-hover">{t("Change the name")}</Dropdown.Item>
                        {row.ready && row.version ? (
                          <Dropdown.Item onSelect={() => onReview(row)}
                                         className="cursor-pointer rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-surface-hover">{t("Review the conversion")}</Dropdown.Item>
                        ) : null}
                        <Dropdown.Item onSelect={() => onRemove(row)}
                                       className="cursor-pointer rounded-lg px-3 py-2 text-text-destructive outline-none data-[highlighted]:bg-surface-hover">{t("Remove the source")}</Dropdown.Item>
                      </Dropdown.Content>
                    </Dropdown.Portal>
                  </Dropdown.Root>
                ) : null}
                {row.ready ? (
                  <Box checked={modeOf(scope, row.id) === "search"} label={t("Use «{0}»", row.title)}
                       onChange={(on) => onScope(withMode(scope, ready, [row.id], on ? "search" : "off"))} />
                ) : <span className="w-4" />}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <div className="flex flex-col items-center gap-1 px-3 py-6 text-center text-xs text-text-tertiary">
          <FileText size={28} aria-hidden />
          <p>{t("The sources that you add will appear here.")}</p>
          <p>{t("Class notes in PDF, documents, slides, websites or copied text.")}</p>
        </div>
      )}
    </div>
  );
}

// -- Adding sources ----------------------------------------------------------------------------------------------

type Step = "choose" | "web" | "text";

export function AddSources({ api, count, max, maxFileMb, onClose, onAdded }: {
  api: string; count: number; max: number; maxFileMb: number; onClose: () => void; onAdded: () => void;
}) {
  const [step, setStep] = useState<Step>("choose");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [problem, setProblem] = useState("");
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [over, setOver] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const left = max - count;

  const run = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setProblem("");
    try {
      await work();
      onAdded();
      onClose();
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : t("It could not be added."));
    } finally {
      setBusy(false);
      setProgress(null);
    }
  };
  const send = (files: FileList | File[]) => {
    const list = [...files];
    if (!list.length) return;
    if (list.length > left) {
      setProblem(t("There is only room for {0} more sources in this notebook (at most {1}).", left, max));
      return;
    }
    const big = list.find((f) => f.size > maxFileMb * 1024 * 1024);
    if (big) {
      setProblem(t("«{0}» is over the maximum of {1} MB.", big.name, maxFileMb));
      return;
    }
    const form = new FormData();
    list.forEach((f) => form.append("file", f));
    void run(() => upload(api, form, setProgress));
  };
  const drop = (event: DragEvent) => {
    event.preventDefault();
    setOver(false);
    send(event.dataTransfer.files);
  };

  return (
    <Dialog.Root open onOpenChange={(open) => !open && !busy && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 flex max-h-[92vh] w-[min(640px,94vw)] -translate-x-1/2 -translate-y-1/2 flex-col gap-4 overflow-y-auto rounded-2xl bg-surface-dialog p-5 text-text-primary shadow-xl">
          <div className="flex items-start justify-between gap-2">
            <div>
              <Dialog.Title className="text-lg font-semibold">{t("Add sources")}</Dialog.Title>
              <Dialog.Description className="text-sm text-text-secondary">
                {t("The notebook answers and makes materials only with your sources, and cites them. Upload only material that you can use: yours, of the course, or with a licence that allows it.")}
              </Dialog.Description>
            </div>
            <Dialog.Close className="rounded-lg p-1 hover:bg-surface-hover" aria-label={t("Close")} disabled={busy}><X size={18} aria-hidden /></Dialog.Close>
          </div>
          {problem ? <Notice tone="error">{problem}</Notice> : null}
          {step === "choose" ? (
            <>
              <div onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}
                   className={`flex flex-col items-center gap-2 rounded-2xl border-2 border-dashed px-4 py-8 text-center ${over ? "border-[var(--accent)] bg-surface-secondary" : "border-border-medium"}`}>
                <FileUp size={32} className="text-text-secondary" aria-hidden />
                <p className="font-medium">{t("Drag your files here")}</p>
                <p className="text-xs text-text-secondary">{t("PDF, Word, PowerPoint, Excel, Markdown, HTML or text; up to {0} MB each.", maxFileMb)}</p>
                <input ref={file} type="file" multiple accept={ACCEPT} className="sr-only" aria-label={t("Choose your files")}
                       onChange={(e) => e.target.files && send(e.target.files)} />
                <Button kind="primary" onClick={() => file.current?.click()} disabled={busy || left <= 0}>{t("Choose your files")}</Button>
                {progress !== null ? (
                  <div className="h-1.5 w-full max-w-xs overflow-hidden rounded-full bg-surface-tertiary" role="progressbar"
                       aria-valuenow={Math.round(progress * 100)} aria-valuemin={0} aria-valuemax={100}>
                    <div className="h-full bg-[var(--accent)]" style={{ width: `${Math.round(progress * 100)}%` }} />
                  </div>
                ) : null}
              </div>
              <div className="grid grid-cols-2 gap-2">
                <Button onClick={() => setStep("web")} disabled={busy || left <= 0} className="justify-center py-3">
                  <Globe size={16} aria-hidden /> {t("Website")}
                </Button>
                <Button onClick={() => setStep("text")} disabled={busy || left <= 0} className="justify-center py-3">
                  <ClipboardPaste size={16} aria-hidden /> {t("Copied text")}
                </Button>
              </div>
            </>
          ) : step === "web" ? (
            <form className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); void run(() => importWeb(api, url.trim())); }}>
              <label className="flex flex-col gap-1 text-sm">
                <span className="font-semibold">{t("Address of the page or the document")}</span>
                <input type="url" required value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://"
                       className="rounded-xl border border-border-medium bg-surface-primary px-3 py-2" />
                <span className="text-xs text-text-secondary">{t("The text of the page is kept, without menus or footers; only public addresses.")}</span>
              </label>
              <div className="flex justify-end gap-2">
                <Button onClick={() => setStep("choose")} disabled={busy}>{t("Back")}</Button>
                <Button kind="primary" type="submit" disabled={busy || !url.trim()}>{busy ? t("Adding…") : t("Add")}</Button>
              </div>
            </form>
          ) : (
            <form className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); void run(() => pasteText(api, title.trim(), text)); }}>
              <label className="flex flex-col gap-1 text-sm">
                <span className="font-semibold">{t("Title")}</span>
                <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} placeholder={t("Pasted text")}
                       className="rounded-xl border border-border-medium bg-surface-primary px-3 py-2" />
              </label>
              <label className="flex flex-col gap-1 text-sm">
                <span className="font-semibold">{t("Text")}</span>
                <textarea required rows={10} value={text} onChange={(e) => setText(e.target.value)} placeholder={t("Paste the text here")}
                          className="rounded-xl border border-border-medium bg-surface-primary px-3 py-2" />
              </label>
              <div className="flex justify-end gap-2">
                <Button onClick={() => setStep("choose")} disabled={busy}>{t("Back")}</Button>
                <Button kind="primary" type="submit" disabled={busy || !text.trim()}>{busy ? t("Adding…") : t("Add")}</Button>
              </div>
            </form>
          )}
          <p className="text-xs text-text-tertiary">{t("Sources: {0} of {1}", count, max)}</p>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
