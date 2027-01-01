// «Set up the chat» of a notebook, as in Gemini Notebook (docs/design/notebooks.md, 4): what the chat is for (by
// default, a learning guide or with one's own instructions) and how long its answers are; and, apart, the model and
// whether it may complete with general knowledge or solve exercises. The server validates (NotebookForm).
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { Button, Notice } from "../forms/ui";
import type { Field } from "../forms/types";
import type { Goal, Length, NotebookData, NotebookSettings } from "./api";
import { t } from "../texts";

const GOALS: [Goal, string, string][] = [
  ["default", t("Default"), t("To research, and for general ideas")],
  ["learning", t("Learning guide"), t("It helps you understand step by step, with questions that make you think")],
  ["custom", t("Custom"), t("With your instructions: its role, its tone or what it has to do")],
];
const LENGTHS: [Length, string][] = [["default", t("Usual")], ["longer", t("Longer")], ["shorter", t("Shorter")]];

export function ChatSettings({ notebook, onClose, onSave }: {
  notebook: NotebookData; onClose: () => void; onSave: (values: Partial<NotebookSettings>) => Promise<unknown>;
}) {
  const initial = notebook.settings!;
  const [values, setValues] = useState<NotebookSettings>(initial);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const models = (notebook.form.find((f: Field) => f.name === "model")?.choices ?? []) as [string, string][];
  const set = <K extends keyof NotebookSettings>(name: K, value: NotebookSettings[K]) => setValues((v) => ({ ...v, [name]: value }));

  const save = async () => {
    setBusy(true);
    setProblem("");
    setFields({});
    try {
      await onSave(values);
      onClose();
    } catch (error) {
      if (error instanceof ApiError) {
        setProblem(error.message);
        setFields(Object.fromEntries(Object.entries(error.fields).map(([k, v]) => [k, v.map((m) => m.message).join(" ")])));
      } else setProblem(t("It could not be saved."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 flex max-h-[92vh] w-[min(600px,94vw)] -translate-x-1/2 -translate-y-1/2 flex-col gap-4 overflow-y-auto rounded-2xl bg-surface-dialog p-5 text-text-primary shadow-xl">
          <div className="flex items-start justify-between gap-2">
            <div>
              <Dialog.Title className="text-lg font-semibold">{t("Set up the chat")}</Dialog.Title>
              <Dialog.Description className="text-sm text-text-secondary">
                {t("It always answers with your sources, and cites them; here you choose how.")}
              </Dialog.Description>
            </div>
            <Dialog.Close className="rounded-lg p-1 hover:bg-surface-hover" aria-label={t("Close")}><X size={18} aria-hidden /></Dialog.Close>
          </div>
          {problem ? <Notice tone="error">{problem}</Notice> : null}
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-semibold">{t("Goal of the conversation")}</legend>
            {GOALS.map(([key, label, note]) => (
              <label key={key} className={`flex cursor-pointer items-start gap-2 rounded-xl border px-3 py-2 text-sm ${values.chat_goal === key ? "border-[var(--accent)] bg-surface-secondary" : "border-border-medium"}`}>
                <input type="radio" name="goal" checked={values.chat_goal === key} onChange={() => set("chat_goal", key)} className="mt-1 accent-[var(--accent)]" />
                <span><span className="font-medium">{label}</span><span className="block text-xs text-text-secondary">{note}</span></span>
              </label>
            ))}
            {values.chat_goal === "custom" ? (
              <label className="flex flex-col gap-1 text-sm">
                <span className="sr-only">{t("Your instructions")}</span>
                <textarea rows={5} maxLength={8000} value={values.instructions} onChange={(e) => set("instructions", e.target.value)}
                          placeholder={t("For example: «You are my Physics tutor: explain with examples, and check that I have understood»")}
                          className="rounded-xl border border-border-medium bg-surface-primary px-3 py-2" aria-label={t("Your instructions")} />
                {fields.instructions ? <span className="text-xs text-text-destructive">{fields.instructions}</span> : null}
              </label>
            ) : null}
          </fieldset>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-semibold">{t("Length of the answers")}</legend>
            <div className="grid grid-cols-3 gap-2">
              {LENGTHS.map(([key, label]) => (
                <label key={key} className={`flex cursor-pointer items-center gap-2 rounded-xl border px-3 py-2 text-sm ${values.answer_length === key ? "border-[var(--accent)] bg-surface-secondary" : "border-border-medium"}`}>
                  <input type="radio" name="length" checked={values.answer_length === key} onChange={() => set("answer_length", key)} className="accent-[var(--accent)]" />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
          <details>
            <summary className="cursor-pointer text-sm font-semibold">{t("More settings")}</summary>
            <div className="mt-2 flex flex-col gap-2 text-sm">
              {models.length > 1 ? (
                <label className="flex items-center gap-2">
                  {t("Model")}
                  <select value={values.model} onChange={(e) => set("model", e.target.value)}
                          className="rounded-lg border border-border-medium bg-surface-primary px-2 py-1">
                    {models.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                  </select>
                </label>
              ) : null}
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={values.allow_general_knowledge} onChange={(e) => set("allow_general_knowledge", e.target.checked)} className="accent-[var(--accent)]" />
                {t("It can add general knowledge (apart from what your sources say)")}
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={values.allow_exercises} onChange={(e) => set("allow_exercises", e.target.checked)} className="accent-[var(--accent)]" />
                {t("It can solve exercises")}
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={values.describe_figures} onChange={(e) => set("describe_figures", e.target.checked)} className="accent-[var(--accent)]" />
                {t("Describe the figures of the new sources when converting them (it takes longer)")}
              </label>
            </div>
          </details>
          <div className="flex justify-end gap-2">
            <Button onClick={onClose}>{t("Cancel")}</Button>
            <Button kind="primary" onClick={() => void save()} disabled={busy}>{busy ? t("Saving…") : t("Save")}</Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
