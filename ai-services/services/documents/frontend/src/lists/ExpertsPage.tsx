// The experts of a project, /p/<project>/experts/, under «AI services» (docs/design/documents.md, 3.2), in the shell of
// queve: a card for each expert that the person can use and, for whoever manages the project or creates their own,
// those they manage, with «New expert» and the room of the documents. Each card opens the expert in the app. From the
// API of the experts (GET projects/{project}/experts, services/documents/api/manage.py) with the token of context of the
// person. As the page of Django it replaces, the address takes to the expert by default of the project, unless who
// manages the project or ?list (services/documents/views_project.py does it too when the page is loaded).
import { useMemo } from "react";
import { useLoad } from "@queve/ui-kit/load";
import type { QueveContext } from "@queve/ui-kit/context";
import { client } from "@queve/ui-kit/client";
import type { Schemas } from "../schemas";
import { language, t } from "./texts";

export type Expert = ExpertList["data"][number];

export type ExpertList = Schemas["ProjectExperts"];

/** A size in MB as Django's floatformat:"-1" writes it: at most one decimal. */
export const mb = (value: number) => value.toLocaleString(language(), { maximumFractionDigits: 1 });

function Card({ expert, manage, isDefault }: { expert: Expert; manage: boolean; isDefault: boolean }) {
  const n = expert.documents;
  const pub = expert.public;
  return (
    <li className="expert-card">
      <a className="card-title" href={expert.url}>{expert.name}</a>
      {expert.description && <p className="card-summary">{expert.description}</p>}
      <p className="marks">
        {n > 0 && <span className="badge">{n === 1 ? t("{0} document", n) : t("{0} documents", n)}</span>}
        {expert.personal && <span className="badge">{t("Personal")}</span>}
        {manage && !expert.has_documents && <span className="badge warn">{n ? t("Draft") : t("No documents")}</span>}
        {manage && pub?.wanted && <span className={pub.approved ? "badge" : "badge warn"}>{pub.approved ? t("Public access") : t("Public access, waiting for approval")}</span>}
        {isDefault && <span className="badge">{t("By default")}</span>}
      </p>
      {manage && <a className="manage" href={`${expert.url}manage/`}>{t("Manage")}<span className="visually-hidden"> {expert.name}</span></a>}
    </li>
  );
}

/** The expert to which the address of the list takes, if it does (docs/design/documents.md, 3.2). */
const byDefault = (found: ExpertList) => (found.default && !found.manage && !new URLSearchParams(window.location.search).has("list")
  ? found.data.find((e) => e.id === found.default && e.usable) : undefined);

export function ExpertsPage({ context }: { context: QueveContext }) {
  const api = useMemo(() => client(context), [context]);
  const { data, failed } = useLoad(() => api.get<ExpertList>(`projects/${encodeURIComponent(context.project.id)}/experts`), context.project.id, {
    done: (found) => {
      const fallback = byDefault(found);
      if (fallback) context.navigate(fallback.url);
    },
  });
  const list = data && !byDefault(data) ? data : null;
  if (failed) return <p className="error" role="alert">{failed}</p>;
  if (!list) return <p className="muted">{t("Loading…")}</p>;
  const usable = list.data.filter((e) => e.usable);
  const managed = list.data.filter((e) => e.manage);
  const { project } = list;
  const address = project.address ?? project.id;
  return (
    <>
      <h2>{t("Experts")}</h2>
      <p>{t("An expert answers about its documents, with the instructions of who created it, and cites the exact place where each answer comes from.")}</p>
      {usable.length ? (
        <ul className="expert-cards">
          {usable.map((e) => <Card key={e.id} expert={e} manage={false} isDefault={e.id === list.default} />)}
        </ul>
      ) : <p className="muted">{t("None for now.")}</p>}
      {(list.manage || list.can_create || managed.length > 0) && (
        <section className="experts-managed" aria-labelledby="managed-title">
          <div className="section-head">
            <h3 id="managed-title">{list.manage ? t("The ones you manage") : t("Yours")}</h3>
            {list.can_create && <a className="button" href={`/p/${address}/experts/new`}>{t("New expert")}</a>}
          </div>
          {managed.length ? (
            <ul className="expert-cards">
              {managed.map((e) => <Card key={e.id} expert={e} manage isDefault={e.id === list.default} />)}
            </ul>
          ) : <p className="muted">{t("Nothing here yet.")}</p>}
          {list.manage ? (
            <p className="help">{t("Space of the documents: {0} MB{1}, among all the experts of the project.", mb(project.used_mb ?? 0), project.limit_mb ? t(" of {0} MB", project.limit_mb) : "")}</p>
          ) : (
            <p className="help">{t("Yours are personal: only you use them. You can have up to {0}, with {1} MB for their documents{2}.", project.member_max ?? "", project.member_limit_mb ?? "", project.member_used_mb !== null && managed.length > 0 ? t(" (you use {0} MB)", mb(project.member_used_mb)) : "")}{!list.members_create && t(" This project does not let members create more: you can go on using yours.")}</p>
          )}
          {!project.offered && <ul className="messages"><li className="warning">{t("This project does not offer the service «Experts»: no experts can be created, and no documents added to them.")}</li></ul>}
        </section>
      )}
    </>
  );
}
