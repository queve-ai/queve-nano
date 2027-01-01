// «Share» a notebook with the members of its project, as the sharing of Gemini Notebook
// (docs/design/notebooks.md, 11): only you, or all the members, who see the whole notebook or only its chat, may
// download the originals of its sources and may generate their own materials. Each member keeps their own
// conversations, notes and materials, private; they do not add sources. No longer sharing it deletes what the others
// kept in it: it asks first.
import * as Dialog from "@radix-ui/react-dialog";
import { Lock, Users, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { Button, Notice } from "../forms/ui";
import type { NotebookData, SharedView } from "./api";
import { t } from "../texts";

interface Values {
  scope: "personal" | "project";
  view: SharedView;
  download: boolean;
  materials: boolean;
}

export function ShareDialog({ notebook, project, onClose, onSave }: {
  notebook: NotebookData; project: string; onClose: () => void;
  onSave: (values: Values, confirm: boolean) => Promise<unknown>;
}) {
  const [values, setValues] = useState<Values>({
    scope: notebook.scope, view: notebook.sharing?.view ?? "notebook", download: notebook.sharing?.download ?? true,
    materials: notebook.sharing?.materials ?? true,
  });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const unsharing = notebook.scope === "project" && values.scope === "personal";
  const set = <K extends keyof Values>(name: K, value: Values[K]) => setValues((v) => ({ ...v, [name]: value }));

  const save = async () => {
    setBusy(true);
    setProblem("");
    try {
      await onSave(values, unsharing);
      onClose();
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : t("It could not be saved."));
    } finally {
      setBusy(false);
    }
  };

  const option = (scope: Values["scope"], icon: ReactNode, label: string, note: string) => (
    <label className={`flex cursor-pointer items-start gap-3 rounded-xl border px-3 py-2.5 text-sm ${values.scope === scope ? "border-[var(--accent)] bg-surface-secondary" : "border-border-medium"}`}>
      <input type="radio" name="scope" checked={values.scope === scope} onChange={() => set("scope", scope)} className="mt-1 accent-[var(--accent)]" />
      <span className="mt-0.5 text-text-secondary">{icon}</span>
      <span><span className="font-medium">{label}</span><span className="block text-xs text-text-secondary">{note}</span></span>
    </label>
  );

  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 flex max-h-[92vh] w-[min(560px,94vw)] -translate-x-1/2 -translate-y-1/2 flex-col gap-4 overflow-y-auto rounded-2xl bg-surface-dialog p-5 text-text-primary shadow-xl">
          <div className="flex items-start justify-between gap-2">
            <div>
              <Dialog.Title className="text-lg font-semibold">{t("Share «{0}»", notebook.name)}</Dialog.Title>
              <Dialog.Description className="text-sm text-text-secondary">
                {t("With the members of the project «{0}».", project)}
              </Dialog.Description>
            </div>
            <Dialog.Close className="rounded-lg p-1 hover:bg-surface-hover" aria-label={t("Close")}><X size={18} aria-hidden /></Dialog.Close>
          </div>
          {problem ? <Notice tone="error">{problem}</Notice> : null}
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-semibold">{t("Who uses it")}</legend>
            {option("personal", <Lock size={16} aria-hidden />, t("Only who created it"), t("Nobody else sees it"))}
            {option("project", <Users size={16} aria-hidden />, t("All the members of the project"),
                    t("They use it with their own conversations and notes, which only they see; they do not add sources"))}
          </fieldset>
          {values.scope === "project" ? (
            <>
              <fieldset className="flex flex-col gap-2">
                <legend className="mb-1 text-sm font-semibold">{t("What the members see")}</legend>
                <div className="grid grid-cols-2 gap-2">
                  {([["notebook", t("The whole notebook"), t("The sources, the chat, the materials of «Studio» and the notes of the notebook")],
                     ["chat", t("Only the chat"), t("They ask and read the citations, without the list of sources or «Studio»")]] as [SharedView, string, string][])
                    .map(([key, label, note]) => (
                      <label key={key} className={`flex cursor-pointer flex-col rounded-xl border px-3 py-2 text-sm ${values.view === key ? "border-[var(--accent)] bg-surface-secondary" : "border-border-medium"}`}>
                        <span className="flex items-center gap-2">
                          <input type="radio" name="view" checked={values.view === key} onChange={() => set("view", key)} className="accent-[var(--accent)]" />
                          <span className="font-medium">{label}</span>
                        </span>
                        <span className="mt-0.5 text-xs text-text-secondary">{note}</span>
                      </label>
                    ))}
                </div>
              </fieldset>
              {values.view === "notebook" ? (
                <label className="flex items-start gap-2 text-sm">
                  <input type="checkbox" checked={values.materials} onChange={(e) => set("materials", e.target.checked)} className="mt-1 accent-[var(--accent)]" />
                  <span>
                    {t("They can make their own materials")}
                    <span className="block text-xs text-text-secondary">{t("Overviews, flashcards, quizzes…: only for each of them, who pays for them. Everybody sees yours.")}</span>
                  </span>
                </label>
              ) : null}
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={values.download} onChange={(e) => set("download", e.target.checked)} className="accent-[var(--accent)]" />
                {t("They can download the originals of the sources")}
              </label>
              {notebook.scope === "personal" ? (
                <Notice>{t("The members will also see the notes that the notebook already has. Your conversations are still only yours, and the other owners of the project will also be able to manage it.")}</Notice>
              ) : null}
            </>
          ) : null}
          {unsharing ? (
            <Notice tone="warn">{t("It is again only of who created it, and the conversations, the notes and the materials of the members in it are deleted. This cannot be undone.")}</Notice>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button onClick={onClose}>{t("Cancel")}</Button>
            <Button kind={unsharing ? "danger" : "primary"} onClick={() => void save()} disabled={busy}>
              {busy ? t("Saving…") : unsharing ? t("Stop sharing") : t("Save")}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
