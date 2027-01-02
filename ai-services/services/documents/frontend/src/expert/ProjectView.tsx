// A new expert (assistant in the code) of a project, /p/<project>/experts/new (docs/design/documents.md,
// «The experts»). The list of the experts of the project is a page of the shell (src/lists/); this page
// goes back to it by the reduced header.
import { useLoad } from "@queve/ui-kit/load";
import { useApp, useTitle } from "../app/context";
import * as experts from "./manage";
import { Form } from "../forms/Form";
import { Notice } from "../forms/ui";
import { leave } from "../app/router";
import { t } from "../texts";

export default function ProjectView() {
  const { boot } = useApp();
  const project = boot.project.address;
  const { data, failed: error } = useLoad(() => experts.projectData(project), project);
  useTitle(t("New expert · {0}", boot.project.name));

  return (
    <main id="main" className="h-full overflow-y-auto bg-presentation text-text-primary">
      <div className="mx-auto flex max-w-5xl flex-col gap-4 px-4 py-6">
        <h1 className="text-2xl font-semibold">{t("New expert")}</h1>
        {error ? <Notice tone="error">{error}</Notice> : null}
        {!data && !error ? <p className="text-text-secondary">{t("Loading…")}</p> : null}
        {data ? (
          data.canCreate ? (
            <section className="rounded-2xl border border-border-light bg-surface-primary p-4">
              {data.member ? (
                <p className="mb-3 text-sm text-text-secondary">
                  {t("Project: {0}. Your expert will be personal: only you will use it, and what it costs is taken from your part of the quota of this project. Its documents have {1} MB among all your experts of the project. Then add its documents: until you publish one, you cannot ask it.",
                     data.project.name, data.project.memberLimit ?? "")}
                </p>
              ) : (
                <p className="mb-3 text-sm text-text-secondary">
                  {t("Project: {0}. All that the expert costs is taken from the quota of this project. A new expert is personal: for all the members to use it, change «Who uses it». Then add its documents: until you publish one, nobody can ask it.",
                     data.project.name)}
                </p>
              )}
              <Form fields={data.form} submit={t("Create the expert")}
                    validate={(values) => experts.checkNew(project, values)}
                    onSubmit={async (values) => leave(await experts.createExpert(project, values))} />
            </section>
          ) : <Notice tone="warn">{data.membersCreate ? t("You already have the most experts that a member can have in this project.") : t("You cannot create experts in this project: its owners and its editors create them.")}</Notice>
        ) : null}
      </div>
    </main>
  );
}
