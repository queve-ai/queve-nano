// «Experts» of the administration (/admin/experts/; docs/design/documents.md, 3.2), a page of the administration that
// the documents declare in their manifest ([[page]] with scope = "admin"): the experts of every project, with who uses
// each one, its published documents and whether it is public, and those whose public documents wait for the approval,
// with «Approve» and «Reject». Everybody else finds the experts in the page of each project. With the API of the
// experts: GET admin/experts (by pages, with the token of context of its page: the administration without a project)
// and, to decide, POST experts/{e}/public with the token of context of the administration in the project of the expert.
import { useMemo, useState } from "react";
import { useLoad } from "@queve/ui-kit/load";
import type { QueveContext } from "@queve/ui-kit/context";
import { sessionTokens } from "@queve/ui-kit/context-token";
import { errorText, Messages, type Message } from "@queve/ui-kit/portal";
import { client } from "@queve/ui-kit/client";
import type { Schemas } from "../schemas";
import { language, t } from "./texts";

/** An expert in the list of the administration (GET admin/experts, services/documents/api/admin.py). */
export type AdminExpert = Schemas["AdminExpert"];

interface AdminExperts {
  data: AdminExpert[];
  /** Those whose public documents wait for the approval. */
  pending: AdminExpert[];
  has_more: boolean;
  next_cursor: string | null;
}

const byProject = (a: AdminExpert, b: AdminExpert) =>
  a.project.name.localeCompare(b.project.name, language()) || a.name.localeCompare(b.name, language());

export function AdminExpertsPage({ context }: { context: QueveContext }) {
  const api = useMemo(() => client(context), [context]);
  const page = (cursor = "") => api.get<AdminExperts>(`admin/experts?${new URLSearchParams(cursor ? { cursor } : {})}`);
  const { data, failed: error, fail, setData, refresh: load } = useLoad(() => page());
  const { data: rows = null, pending = [] } = data ?? {};
  const next = data?.has_more ? data.next_cursor : null;
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState("");

  async function decide(expert: AdminExpert, decision: "approve" | "reject") {
    setBusy(expert.id);
    try {
      // With the token of context of the administration in the project of the expert, not that of the page.
      const api = client({ ...context, getToken: sessionTokens(expert.project.id, context.csrf ?? "") });
      await api.send(`experts/${encodeURIComponent(expert.id)}/public`, "POST", { decision });
      setMessages([{ kind: "success", text: `«${expert.name}»: ${decision === "approve"
        ? t("what is public can be read without an account.") : t("what is public is now only for the members of the project.")}` }]);
      await load();
    } catch (e) {
      setMessages([{ kind: "error", text: errorText(e) }]);
    } finally {
      setBusy("");
    }
  }

  if (error) return <p className="error" role="alert">{error}</p>;
  if (!rows) return <p className="muted">{t("Loading…")}</p>;
  const sorted = [...rows].sort(byProject);
  return (
    <>
      <Messages messages={messages} />
      <h1>{t("Experts")}</h1>
      <p>{t("The experts of all the projects. Their owners create and manage them in the page of each project, in «Experts».")} <a href="/help/experts">{t("Guide of the experts")}</a>.</p>
      {pending.length > 0 && <>
        <h2>{t("Waiting for approval: public documents")}</h2>
        <p className="help">{t("What is public can be read and asked from the Internet without an account, and the quota of its project pays for it: check that its content can be published.")}</p>
        <div className="table-scroll"><table>
          <thead><tr><th scope="col">{t("Expert")}</th><th scope="col">{t("Project")}</th><th scope="col">{t("Decision")}</th></tr></thead>
          <tbody>{pending.map((c) => (
            <tr key={c.id}>
              <td><a href={c.manage}>{c.name}</a></td>
              <td>{c.project.name}</td>
              <td className="inline">
                <button type="button" disabled={busy === c.id} onClick={() => decide(c, "approve")}>{t("Approve")}</button>{" "}
                <button type="button" className="secondary" disabled={busy === c.id} onClick={() => decide(c, "reject")}>{t("Reject")}</button>
              </td>
            </tr>
          ))}</tbody>
        </table></div>
      </>}
      <h2>{t("All the experts")}</h2>
      <p className="help">{t("Nobody uses an expert without published documents, and the members of its project do not see it: «No published documents» marks it. Its owners add documents to it, or turn its instructions into a skill of the project.")}</p>
      {sorted.length ? <>
        <div className="table-scroll"><table>
          <thead><tr><th scope="col">{t("Expert")}</th><th scope="col">{t("Project")}</th><th scope="col">{t("Who uses it")}</th><th scope="col">{t("Published documents")}</th><th scope="col">{t("Public access")}</th></tr></thead>
          <tbody>{sorted.map((c) => (
            <tr key={c.id}>
              <td><a href={c.manage}>{c.name}</a> · <a href={c.url}>{c.url}</a></td>
              <td><a href={`${c.project.url}experts/`}>{c.project.name}</a></td>
              <td>{c.personal ? `${t("Personal")}${c.author ? ` (${c.author})` : ""}` : t("Of the project")}</td>
              <td>{c.published ? <>{c.published}{c.documents !== c.published && <> <span className="muted">{t("of {0}", c.documents)}</span></>}</>
                : <><span className="badge warn">{t("No published documents")}</span>{c.documents > 0 && <> <span className="muted">{t("({0} not published)", c.documents)}</span></>}</>}</td>
              <td>{!c.personal && c.public.wanted ? (c.public.approved ? t("Yes") : t("Waiting")) : <span className="muted">{t("No")}</span>}</td>
            </tr>
          ))}</tbody>
        </table></div>
        {next && <p><button type="button" className="secondary" onClick={() => page(next).then((more) => setData((now) => ({ ...more, data: [...(now?.data ?? []), ...more.data] }))).catch(fail)}>{t("See more")}</button></p>}
      </> : <p>{t("Nothing here yet.")}</p>}
    </>
  );
}
