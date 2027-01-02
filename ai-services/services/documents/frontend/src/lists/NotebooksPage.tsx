// The notebooks that the person uses in a project, /p/<project>/notebooks/, under «AI services» (docs/design/
// notebooks.md, 5), in the shell of queve, as the grid of notebooks of Gemini Notebook: first those of the project,
// which an owner shares with all the members (section 11); then «Create a notebook» and those of the person, newest
// first, which nobody else sees (section 3). Each card opens the notebook in the app. From the API of the notebooks
// (GET projects/{project}/notebooks, services/documents/api/notebooks.py) with the token of context of the person;
// «Create a notebook» creates one untitled with POST, and opens it with the dialog to add its sources (?fuentes).
import { useMemo, useState } from "react";
import { useLoad } from "@queve/ui-kit/load";
import type { QueveContext } from "@queve/ui-kit/context";
import { errorText, Messages, type Message } from "@queve/ui-kit/portal";
import { client } from "@queve/ui-kit/client";
import { mb } from "./ExpertsPage";
import type { Schemas } from "../schemas";
import { language, t } from "./texts";

export type Notebook = NotebookList["data"][number];

export type NotebookList = Schemas["NotebookList"];

/** As Django's truncatechars:160: the text, cut with "…" to 160 characters in all. */
const truncate = (text: string, n = 160) => (text.length > n ? `${text.slice(0, n - 1)}…` : text);
const day = (value: string) => new Date(value).toLocaleDateString(language(), { day: "numeric", month: "short", year: "numeric" });
const sources = (n: number) => (n === 1 ? t("{0} source", n) : t("{0} sources", n));

export function NotebooksPage({ context }: { context: QueveContext }) {
  const api = useMemo(() => client(context), [context]);
  const base = `projects/${encodeURIComponent(context.project.id)}/notebooks`;
  const { data: list, failed } = useLoad(() => api.get<NotebookList>(base), base);
  const [messages, setMessages] = useState<Message[]>([]);
  const [creating, setCreating] = useState(false);
  if (failed) return <p className="error" role="alert">{failed}</p>;
  if (!list) return <p className="muted">{t("Loading…")}</p>;

  async function create() {
    setCreating(true);
    try {
      const made = await api.send<{ url: string }>(base, "POST", {});
      context.navigate(`${made.url}?fuentes`);
    } catch (error) {
      setMessages([{ kind: "error", text: errorText(error) || t("You cannot create notebooks in this project.") }]);
      setCreating(false);
    }
  }

  const { project } = list;
  const shared = list.data.filter((c) => c.scope !== "personal");
  const cards = list.data.filter((c) => c.scope === "personal");
  const owner = !list.member && !project.personal;
  return (
    <>
      <Messages messages={messages} />
      <h2>{t("Notebooks")}</h2>
      <p>{t("A notebook puts your sources together (class notes, articles, websites, texts) to ask them, with citations, take notes and make materials to study: guides, flashcards, quizzes, mind maps{0}. Only you see yours.", project.audio ? t(" and audio overviews") : "")}{owner && project.offered && t(" To prepare one for all the members of the project, create it and press «Share» inside it.")}</p>
      {shared.length > 0 && <>
        <h3>{t("Of the project")}</h3>
        <p className="help">{t("The owners and the editors of the project prepare them for all its members. Each person has their own conversations and notes, which only they see.")}</p>
        <ul className="expert-cards notebook-cards" aria-label={t("Notebooks of the project")}>
          {shared.map((c) => (
            <li key={c.id} className="expert-card">
              <a className="card-title" href={c.url}>{c.name}</a>
              {c.summary && <p className="card-summary">{truncate(c.summary)}</p>}
              <p className="marks">
                <span className="badge">{t("Of the project")}</span>
                <span className="badge">{sources(c.sources)}</span>
                {c.sharing?.view === "chat" && <span className="badge">{t("Only the chat")}</span>}
                {c.manage && <span className="badge">{t("You manage it")}</span>}
              </p>
            </li>
          ))}
        </ul>
        <h3>{t("Your own")}</h3>
      </>}
      <ul className="expert-cards notebook-cards" aria-label={shared.length ? t("Your notebooks") : undefined}>
        {list.can_create && (
          <li className="expert-card notebook-new">
            <button type="button" className="card-title notebook-create" onClick={create} disabled={creating}>{t("+ Create a notebook")}</button>
            <p className="card-summary help">{t("Upload only material that you can use: yours, of the course, or with a licence that allows it.")}</p>
          </li>
        )}
        {cards.map((c) => (
          <li key={c.id} className="expert-card">
            <a className="card-title" href={c.url}>{c.name}</a>
            {c.summary && <p className="card-summary">{truncate(c.summary)}</p>}
            <p className="marks">
              <span className="badge">{sources(c.sources)}</span>
              <span className="badge">{day(c.created_at)}</span>
              {!c.manage && <span className="badge warn">{t("Read only")}</span>}
            </p>
          </li>
        ))}
      </ul>
      {!cards.length && !list.can_create && <p className="muted">{t("You have none yet.")}</p>}
      {list.member && (list.can_create || cards.length > 0) && (
        <p className="help">{t("Your notebooks are personal: only you use them. You can have up to {0} in this project, and their sources take your space of {1} MB (the same as your experts){2}.", project.member_limit ?? "", project.member_limit_mb ?? "", project.member_used_mb !== null ? t(": you use {0} MB", mb(project.member_used_mb)) : "")}{!list.members_create && cards.length > 0 && t(" This project does not let members create notebooks any more: you can go on using yours.")}</p>
      )}
      {!project.offered && <ul className="messages"><li className="warning">{t("This project does not offer the service «Notebooks»: no notebooks can be created, and no sources added to them.")}</li></ul>}
      {list.refusal && <ul className="messages"><li className="warning">{list.refusal}</li></ul>}
    </>
  );
}
