// The management of an expert, in the centre of the app (docs/design/documents.md, 3.6): its
// documents, its settings and what is public; a document and the review of each version. While
// something is being converted, printed or indexed, the screen asks the server again every few
// seconds.
import { ArrowLeft } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { collectionOf } from "../app/boot";
import { useApp, useTitle } from "../app/context";
import { leave, navigate } from "../app/router";
import { DocumentPage } from "../sources/DocumentPage";
import { Documents } from "../sources/Documents";
import { Form } from "../forms/Form";
import { Review } from "../sources/Review";
import { expertApi } from "./api";
import { Repeals } from "./Repeals";
import * as experts from "./manage";
import { Public } from "./Public";
import type { ManageData } from "./types";
import { busy } from "../sources/types";
import { Button, Confirm, Notice, Section } from "../forms/ui";
import { t } from "../texts";

const POLL_MS = 3000;
const TABS = [
  { path: "", label: t("Documents") },
  { path: "settings", label: t("Settings") },
  { path: "public", label: t("What is public") },
];

export default function ManageView({ path }: { path: string[] }) {
  const { boot } = useApp();
  const base = boot.base;
  const api = expertApi(collectionOf(boot)!.id);
  const [data, setData] = useState<ManageData | null>(null);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [defaultError, setDefaultError] = useState("");
  const load = useCallback(() => experts.manageData(boot).then(setData).catch((e: Error) => setError(e.message)), [boot]);
  useEffect(() => void load(), [load]);
  useEffect(() => {
    if (!data?.documents.some(busy)) return;
    const timer = setTimeout(() => void load(), POLL_MS);
    return () => clearTimeout(timer);
  }, [data, load]);

  const [first, second, , fourth] = path;
  const tab = first === "settings" ? "settings" : first === "public" ? "public" : first === "docs" ? "docs" : "";
  useTitle(t("{0} · Manage {1}", { "": t("Documents"), settings: t("Settings"), public: t("What is public"), docs: t("Document") }[tab], collectionOf(boot)?.name ?? ""));

  if (error) return <div className="p-6"><Notice tone="error">{error}</Notice></div>;
  if (!data) return <p className="p-6 text-text-secondary">{t("Loading…")}</p>;

  const go = (sub: string) => navigate(`${base}manage/${sub ? `${sub}` : ""}`);
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-4 px-4 py-4">
        <div className="flex flex-wrap items-center gap-2">
          <a href={base} onClick={(e) => { e.preventDefault(); navigate(base); }} className="flex items-center gap-1 rounded-lg px-2 py-1 text-sm hover:bg-surface-hover">
            <ArrowLeft size={16} aria-hidden /> {t("Back to the expert")}
          </a>
          <span className="text-sm text-text-secondary">
            {data.assistant.personal ? t("Personal: only {0} uses it", data.assistant.author || t("who created it")) : t("Of the project «{0}»", data.project.name)}
            {" · "}{data.assistant.chatOpen ? t("Chat open") : t("Chat closed")}
          </span>
        </div>
        {tab !== "docs" ? (
          <nav aria-label={t("Management of the expert")} className="flex gap-1 border-b border-border-light">
            {TABS.filter((t) => t.path !== "public" || (!data.assistant.personal && data.publicFeature)).map((t) => (
              <a key={t.path} href={`${base}manage/${t.path}`} aria-current={tab === t.path ? "page" : undefined}
                 onClick={(e) => { e.preventDefault(); go(t.path); }}
                 className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === t.path ? "border-[var(--accent)] font-semibold" : "border-transparent text-text-secondary hover:text-text-primary"}`}>
                {t.label}
              </a>
            ))}
          </nav>
        ) : null}
        {tab === "" && boot.assistant?.norms ? (
          <Repeals api={api} version={data.documents.map((d) => `${d.id}:${d.last?.status ?? ""}`).join()}
                   changed={async () => setData(await experts.manageData(boot))} />
        ) : null}
        {tab === "" ? <Documents api={api} data={data} onRefresh={async () => setData(await experts.manageData(boot))} /> : null}
        {tab === "settings" ? (
          <section aria-label={t("Settings")} className="rounded-2xl border border-border-light bg-surface-primary p-4">
            {!data.assistant.personal ? (
              <label className="mb-3 flex items-start gap-2 text-sm">
                <input type="checkbox" checked={data.assistant.isDefault} className="mt-1 h-4 w-4 accent-[var(--accent)]"
                       onChange={async (e) => {
                         setDefaultError("");
                         try {
                           await experts.setDefault(data.project.id, e.target.checked ? data.assistant.id : null);
                           await load();
                         } catch (failure) {
                           setDefaultError(failure instanceof ApiError ? failure.message : t("The default expert could not be changed."));
                         }
                       }} />
                <span>{t("It is the default expert of the project: the address {0} leads here.", data.project.assistants)}</span>
              </label>
            ) : null}
            {defaultError ? <div className="mb-3"><Notice tone="error">{defaultError}</Notice></div> : null}
            <Form fields={data.form} submit={t("Save")} saved={t("Changes saved. They apply at once to the pages and the searches.")}
                  validate={(values) => experts.checkSettings(data.assistant.id, values)}
                  onSubmit={async (values) => { await experts.saveSettings(data.assistant.id, values); await load(); }} />
          </section>
        ) : null}
        {tab === "settings" ? (
          <Section title={t("Delete the expert")}>
            <p className="mb-2 text-sm text-text-secondary">
              {t("The expert, its documents with all their versions, its addresses and the conversations of the people who use it are deleted.")}
            </p>
            <Button kind="danger" onClick={() => setDeleting(true)}>{t("Delete «{0}»", data.assistant.name)}</Button>
            {deleteError ? <div className="mt-2"><Notice tone="error">{deleteError}</Notice></div> : null}
            <Confirm open={deleting} title={t("Delete «{0}»?", data.assistant.name)} action={t("Delete")} kind="danger" onCancel={() => setDeleting(false)}
                     onConfirm={async () => {
                       try {
                         await experts.deleteExpert(data.assistant.id);
                         leave(data.project.assistants);
                       } catch (e) {
                         setDeleting(false);
                         setDeleteError(e instanceof ApiError ? e.message : t("It could not be deleted."));
                       }
                     }}>
              {t("Its {0} document(s) are deleted too. This cannot be undone.", data.documents.length)}
            </Confirm>
          </Section>
        ) : null}
        {tab === "public" ? <Public data={data} onChange={setData} /> : null}
        {tab === "docs" && second ? (() => {
          const row = data.documents.find((d) => d.slug === second);
          if (!row) return <Notice tone="error">{t("That document does not exist.")}</Notice>;
          return fourth
            ? <Review api={api} base={base} slug={second} doc={row.id} number={Number(fourth)} onChanged={load} />
            : <DocumentPage api={api} base={base} doc={row.id} onChanged={load} />;
        })() : null}
      </div>
    </div>
  );
}
