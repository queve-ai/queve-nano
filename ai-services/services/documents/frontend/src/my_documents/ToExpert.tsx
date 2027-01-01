// «Add to an expert» and «Add to a notebook» (docs/design/documents-service.md, 6): some documents of «My
// documents» copied to an expert that the person manages or to one of their notebooks, or to a new one, with their
// conversion as it is: not converted nor charged again. In an expert they wait for the review of the owner and are
// indexed when published; in a notebook, they are published by themselves.
import { useState } from "react";
import { useLoad } from "@queve/ui-kit/load";
import { ApiError } from "@queve/ui-kit/api";
import { Confirm, Notice } from "../forms/ui";
import { copyToExpert, copyToNotebook, expertsToFill, newExpert, newNotebook, notebooksToFill, type ExpertChoice } from "./api";
import { leave } from "../app/router";
import { t } from "../texts";

const KINDS = {
  expert: { fill: expertsToFill, create: newExpert, copy: copyToExpert, one: t("expert"), the: t("the expert"), title: t("Add to an expert"),
            go: t("Go to the expert"), none: t("You do not manage any expert in this project, and you cannot create one.") },
  notebook: { fill: notebooksToFill, create: newNotebook, copy: copyToNotebook, one: t("notebook"), the: t("the notebook"),
              title: t("Add to a notebook"), go: t("Go to the notebook"), none: t("You have no notebook in this project, and you cannot create one.") },
};

export function ToExpert({ project, from, documents, onClose, kind = "expert" }: {
  project: string; from: string; documents: number[]; onClose: () => void; kind?: "expert" | "notebook";
}) {
  const k = KINDS[kind];
  const { data: choices, failed } = useLoad(() => k.fill(project), `${kind}/${project}`, {
    done: (found) => setChosen(found.experts[0]?.id ?? (found.canCreate ? "new" : "")),
  });
  const [chosen, setChosen] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [done, setDone] = useState<ExpertChoice | null>(null);
  const add = async () => {
    setBusy(true);
    setProblem("");
    try {
      const expert = chosen === "new" ? await k.create(project, name.trim()) : choices!.experts.find((e) => e.id === chosen)!;
      await k.copy(expert.id, from, documents);
      setDone(expert);
    } catch (e) {
      setProblem(e instanceof ApiError ? e.message : t("It could not be added."));
    } finally {
      setBusy(false);
    }
  };
  if (done) {
    return (
      <Confirm open title={t("Added")} action={k.go} onCancel={onClose} onConfirm={() => leave(done.manage)}>
        {documents.length === 1 ? t("The document is in «{0}»", done.name) : t("The {0} documents are in «{1}»", documents.length, done.name)}
        {kind === "notebook" ? t(": they are published by themselves as soon as they are indexed, in some seconds.")
          : t(", waiting for review: they are reviewed and published there, and indexed when they are published.")}
      </Confirm>
    );
  }
  const when = kind === "notebook" ? "" : t(", when publishing");
  return (
    <Confirm open title={k.title} action={t("Add")} onCancel={onClose} onConfirm={() => void add()}
             busy={busy || !choices || !chosen || (chosen === "new" && !name.trim())}>
      <p>{documents.length === 1
        ? t("The document is copied with its conversion, without converting it or charging it again. Only the indexing is charged{0}.", when)
        : t("The {0} documents are copied with their conversion, without converting them or charging them again. Only the indexing is charged{1}.", documents.length, when)}</p>
      {problem || failed ? <div className="mt-2"><Notice tone="error">{problem || failed}</Notice></div> : null}
      {!choices && !failed && !problem ? <p className="mt-2">{t("Loading…")}</p> : null}
      {choices ? (
        <fieldset className="mt-3 flex flex-col gap-1 text-text-primary"><legend className="sr-only">{k.the}</legend>
          {choices.experts.map((e) => (
            <label key={e.id} className="flex items-center gap-1.5">
              <input type="radio" name="to-expert" checked={chosen === e.id} onChange={() => setChosen(e.id)} className="accent-[var(--accent)]" />
              {e.name}
            </label>
          ))}
          {choices.canCreate ? (
            <label className="flex flex-wrap items-center gap-1.5">
              <input type="radio" name="to-expert" checked={chosen === "new"} onChange={() => setChosen("new")} className="accent-[var(--accent)]" />
              {t("A new one:")}
              <input type="text" value={name} onChange={(e) => { setName(e.target.value); setChosen("new"); }} aria-label={t("Name of the new {0}", k.one)}
                     placeholder={t("Its name")} className="min-w-0 flex-1 rounded-lg border border-border-medium bg-transparent px-2 py-1" />
            </label>
          ) : null}
          {!choices.experts.length && !choices.canCreate ? <p>{k.none}</p> : null}
        </fieldset>
      ) : null}
    </Confirm>
  );
}
