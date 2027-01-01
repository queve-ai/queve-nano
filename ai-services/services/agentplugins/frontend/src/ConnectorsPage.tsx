// The MCP servers of a project, under «AI services» (docs/design/connectors.md), in the shell of queve: its members see
// what each one is and where it sends what the chat gives it; who manages the project adds, changes and deletes them
// (ConnectorForm), and each change is copied to the chat. From the API of management of the MCP servers
// (services/agentplugins/mcp_api.py) with the token of context of the person. The same HTML and classes as the pages of Django
// that it replaces.
import { useMemo } from "react";
import { useLoad } from "@queve/ui-kit/load";
import { GUIDES, offers, type QueveContext } from "@queve/ui-kit/context";
import { Messages } from "@queve/ui-kit/portal";
import { client } from "@queve/ui-kit/client";
import { ItemForm } from "./edit";
import { useMessages } from "./messages";
import { t } from "./texts";
import type { AnswerOf } from "@queve/ui-kit/answers";
import type { paths } from "./openapi";

export type ConnectorList = AnswerOf<paths, "/projects/{project}/connectors", "get">;

const page = (context: QueveContext, rest = "") => `/p/${context.project.address ?? context.project.id}/connectors/${rest}`;

export function ConnectorsPage({ context }: { context: QueveContext }) {
  const api = useMemo(() => client(context), [context]);
  const { data: list, failed } = useLoad(() => api.get<ConnectorList>(`projects/${encodeURIComponent(context.project.id)}/connectors`), context.project.id);
  const [messages] = useMessages();
  if (failed) return <p className="error" role="alert">{failed}</p>;
  if (!list) return <p className="muted">{t("Loading…")}</p>;
  return (
    <>
      <h2>{t("MCP servers")}</h2>
      <Messages messages={messages} />
      <p>{t("An MCP server joins the chat of the project with an external service (a catalogue, a database, an application of the university): the chat can ask it when it needs to. It is turned on in the chat, in the button «MCP Servers», next to the clip.")}
        {offers(context, GUIDES) && <> {t("The details are in the")} <a href="/help/user/chat.html">{t("user guide")}</a>.</>}</p>
      <p className="warning-note"><strong>{t("What you write in a conversation with an MCP server may reach that service:")}</strong>{" "}
        {t("the chat sends it what is needed for the query. Each MCP server says where it sends the data.")}</p>
      {!list.offered && (
        <ul className="messages"><li className="warning">{list.not_offered} {t("The members do not see the MCP servers. It is chosen in")} <a href={`/p/${context.project.address ?? context.project.id}/manage/#servicios`}>{t("Management")}</a>.</li></ul>
      )}
      <ul className="skill-list">
        {list.connectors.map((c) => (
          <li className="skill" id={`connector-${c.id}`} key={c.id}>
            <h3>{c.name}</h3>
            <p>{c.description}</p>
            <p className="help">{t("It sends the data to")} <strong>{c.domain}</strong>{c.auth === "key" && t(", with a shared key of the project")}.</p>
            {list.manage && list.open && (
              <p><a href={page(context, `${c.id}/`)}>{t("Change")}<span className="visually-hidden">{` ${c.name}`}</span></a></p>
            )}
          </li>
        ))}
        {list.connectors.length === 0 && <li>{t("This project does not have any MCP server.")}</li>}
      </ul>
      {list.manage && (
        <>
          <h3>{t("Add an MCP server")}</h3>
          <p>{t("The owners of the project add them, up to {0}, and only of the domains that the administration allows: {1}. An MCP server", list.max_connectors,
              list.domains.length ? list.domains.join(", ") : t("none for now"))}{" "}
            (<em>Model Context Protocol</em>) {t("is the usual way to give a model access to an external service; here, by HTTP.")}</p>
          {list.open && list.domains.length > 0 && (list.connectors.length < list.max_connectors
            ? <p><a className="button" href={page(context, "new")}>{t("New MCP server")}</a></p>
            : <p className="help">{t("It already has the {0} MCP servers that a project can have.", list.max_connectors)}</p>)}
        </>
      )}
    </>
  );
}

/** An MCP server of the project, new (`id` empty) or to change. Its key is never read back: empty, it keeps the one it
 * had. */
export function ConnectorForm({ context, id }: { context: QueveContext; id: string }) {
  const api = useMemo(() => client(context), [context]);
  const base = `projects/${encodeURIComponent(context.project.id)}/connectors`;
  const { data } = useLoad(() => api.get<ConnectorList>(base), base);
  return (
    <ItemForm api={api} context={context} list={!id} path={id ? `${base}/${encodeURIComponent(id)}` : base}
      back={page(context)} backText={t("MCP servers")} autoComplete="off"
      title={(c) => (c ? t("MCP server «{0}»", String(c.name)) : t("New MCP server"))}
      help={t("An MCP server by HTTP of one of these domains: {0}. The chat sends it what it needs of the conversation to ask it, and what it gives back reaches the model: add only services that you trust. The members will see it in the button «MCP Servers» of the chat.",
        (data?.domains ?? []).join(", "))}
      saved={(c) => t("MCP server «{0}» saved.", String(c.name))}
      deleted={(c) => t("MCP server «{0}» deleted.", String(c.name))}
      deleteHeading={t("Delete the MCP server")} deleteText={(c) => t("Delete «{0}»", String(c.name))}
      body={(values) => ({ name: values.name, slug: values.slug, description: values.description, url: values.url,
                           auth: values.auth, key: values.key ?? "" })} />
  );
}
