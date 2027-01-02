// What queve says where LibreChat puts its notices (under the box): that an AI answers, that the
// official text prevails in the norms, the scope when some documents are left out, and, without
// an account, what is seen (docs/design/documents.md, 1, requirement 7).
import { X } from "lucide-react";
import { collectionOf } from "../app/boot";
import { useApp } from "../app/context";
import { t } from "../texts";

export function aiNotice(norms: boolean, notebook = false, yours = true, alone = false): string {
  if (alone) return t("An AI answers, as who made this expert has told it to, and without documents to cite. It can be wrong.");
  if (notebook) return t("An AI answers, using only {0}, and cites where each answer comes from. It can be wrong: check the citations.", yours ? t("your sources") : t("the sources of the notebook"));
  const base = t("An AI answers, using only these documents, and cites where each answer comes from. It can be wrong: check the citations.");
  return norms ? t("{0} The official text of the regulation always prevails.", base) : base;
}

interface Props {
  scopeLabel: string | null;
  onClearScope: () => void;
}

export function Notices({ scopeLabel, onClearScope }: Props) {
  const { boot } = useApp();
  const collection = collectionOf(boot)!;
  const { viewer } = boot;
  return (
    <div className="flex flex-col items-center gap-1 px-2 pt-1 pb-2 text-center text-xs text-text-tertiary">
      {scopeLabel ? (
        <p className="flex items-center gap-1 rounded-full bg-surface-tertiary px-2.5 py-0.5 text-text-secondary">
          {t("You ask")} {scopeLabel}
          <button type="button" onClick={onClearScope}
                  aria-label={collection.kind === "notebook" ? t("Ask all the sources") : t("Ask all the documents")}
                  className="rounded-full p-0.5 hover:bg-surface-hover">
            <X size={12} aria-hidden />
          </button>
        </p>
      ) : null}
      <p>{aiNotice(collection.norms, collection.kind === "notebook", !collection.notebook?.shared || viewer.manage, !collection.hasDocuments && collection.answers)}</p>
      {viewer.anonymous ? <p>{t("Without an account: only the public documents, with a limit of questions.")}</p> : null}
    </div>
  );
}
