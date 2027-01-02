// The skills of a project, under «AI services» (docs/design/skills.md, 2), in the shell of queve: its members see
// those they can use in its chat, how to ask for each one and a button that opens the chat with it marked; who manages
// the project chooses those of the platform and creates and changes its own (SkillForm). All of it, from the API of
// management of the skills (services/agentplugins/api.py) with the token of context of the person. The same HTML and classes
// as the pages of Django that it replaces.
import { useMemo, useState } from "react";
import { useLoad } from "@queve/ui-kit/load";
import { GUIDES, offers, type QueveContext } from "@queve/ui-kit/context";
import { errorText, Messages } from "@queve/ui-kit/portal";
import { client } from "@queve/ui-kit/client";
import { ItemForm } from "./edit";
import { toChat, useMessages } from "./messages";
import { language, t } from "./texts";
import type { AnswerOf } from "@queve/ui-kit/answers";
import type { paths } from "./openapi";

export type SkillList = AnswerOf<paths, "/projects/{project}/skills", "get">;

const date = (value?: string) => (value ? new Date(value).toLocaleDateString(language(), { day: "2-digit", month: "2-digit", year: "numeric" }) : "");

/** The address of a page of the skills of the project. */
const page = (context: QueveContext, rest = "") => `/p/${context.project.address ?? context.project.id}/skills/${rest}`;

/** The chat of the project with the entry «Chat» and the skill marked, as if chosen with $ (docs/design/skills.md,
 * 2.1; services/chat/frontend/src/chat_frame/element.ts marks it in the frame). */
export const chatLink = (context: QueveContext, name: string) =>
  `/p/${context.project.address ?? context.project.id}/chat/?${new URLSearchParams({ spec: "chat", skill: name })}`;

export function SkillsPage({ context }: { context: QueveContext }) {
  const api = useMemo(() => client(context), [context]);
  const base = `projects/${encodeURIComponent(context.project.id)}/skills`;
  const { data: list, failed, setData: setList } = useLoad(() => api.get<SkillList>(base), base, {
    done: (found) => setOn(found.platform.filter((s) => s.on).map((s) => s.name)),
  });
  const [messages, setMessages] = useMessages();
  const [on, setOn] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  if (failed) return <p className="error" role="alert">{failed}</p>;
  if (!list) return <p className="muted">{t("Loading…")}</p>;

  async function choose() {
    setSaving(true);
    try {
      const saved = await api.send<{ platform: SkillList["platform"] }>(`${base}/platform`, "PUT", { on });
      const again = await api.get<SkillList>(base);
      setList(again);
      setOn(saved.platform.filter((s) => s.on).map((s) => s.name));
      setMessages([toChat(t("Skills of the platform saved."))]);
    } catch (error) {
      setMessages([{ kind: "error", text: errorText(error) }]);
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <h2>{t("Skills")}</h2>
      <Messages messages={messages} />
      <p>{t("A skill is a procedure for a task (its steps, its criteria and the format of the answer) that the chat of the project applies to what you bring. In the chat,")} <strong>{t("write")} <kbd>$</kbd></strong>{" "}
        {t("at the start of the box and choose the skill from the list: it stays marked in your message. «Use in the chat» marks it for you. The chat also uses by itself those that fit what you ask, except those that are only used when they are asked for.")}
        {offers(context, GUIDES) && <> {t("The details are in the")} <a href="/help/user/skills.html">{t("user guide")}</a>.</>}</p>
      {!list.offered && (
        <ul className="messages"><li className="warning">{list.not_offered} {t("The members do not see the skills. It is chosen in")} <a href={`/p/${context.project.address ?? context.project.id}/manage/#servicios`}>{t("Management")}</a>.</li></ul>
      )}
      <ul className="skill-list">
        {list.available.map((s) => (
          <li className="skill" id={`skill-${s.name}`} key={s.name}>
            <h3>{s.title} <code>{s.name}</code>{s.platform && <> <span className="badge">{t("Of the platform")}</span></>}</h3>
            <p>{s.description}</p>
            <p className="help">{t("To ask for it:")} <kbd>$</kbd> {t("and «{0}»", s.title)}{s.only_when_asked && `. ${t("The chat only uses it when it is asked for")}`}.</p>
            {list.offered && (
              <p><a className="button secondary" href={chatLink(context, s.name)}>{t("Use in the chat")}<span className="visually-hidden">{` ${t("the skill {0}", s.name)}`}</span></a></p>
            )}
          </li>
        ))}
        {list.available.length === 0 && <li>{t("This project does not offer any skill.")}</li>}
      </ul>
      {list.manage && (
        <>
          <h3>{t("Those of the platform")}</h3>
          <p>{t("They are the same in every project. Choose which ones this one offers.")}</p>
          <form onSubmit={(e) => {
            e.preventDefault();
            void choose();
          }}>
            <fieldset><legend className="visually-hidden">{t("Skills of the platform that the project offers")}</legend>
              <div id="id_on">
                {list.platform.map((s, i) => (
                  <div key={s.name}><label htmlFor={`id_on_${i}`}>
                    <input type="checkbox" name="on" value={s.name} id={`id_on_${i}`} checked={on.includes(s.name)}
                      disabled={!list.open}
                      onChange={(e) => setOn((old) => (e.target.checked ? [...old, s.name] : old.filter((n) => n !== s.name)))} />
                    {" "}{s.title} ({s.name})</label></div>
                ))}
              </div>
            </fieldset>
            <p><button type="submit" className="secondary" disabled={saving || !list.open}>{t("Save")}</button></p>
          </form>
          <h3>{t("Those of the project")}</h3>
          <p>{t("The owners and the editors create them, and they only exist in this project: they are not shared with others nor copied to them. At most, {0}.", list.max_skills)}
            {list.members_create && ` ${t("The members also create their own in the chat itself, only for themselves: this project allows it.")}`}</p>
          {list.skills.length > 0 ? (
            <div className="table-scroll"><table>
              <thead><tr><th scope="col">{t("Name")}</th><th scope="col">{t("Title")}</th><th scope="col">{t("Changed")}</th>
                <th scope="col"><span className="visually-hidden">{t("Actions")}</span></th></tr></thead>
              <tbody>
                {list.skills.map((s) => (
                  <tr key={s.name}>
                    <td><code>{s.name}</code></td><td>{s.title}</td><td>{date(s.updated_at)}</td>
                    <td><a href={page(context, `${encodeURIComponent(s.name)}/`)}>{t("Edit")}<span className="visually-hidden">{` ${s.name}`}</span></a></td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          ) : <p>{t("There are none yet.")}</p>}
          {list.open && (list.skills.length < list.max_skills
            ? <p><a className="button" href={page(context, "new")}>{t("New skill")}</a></p>
            : <p className="help">{t("It already has the {0} skills of its own that a project can have.", list.max_skills)}</p>)}
        </>
      )}
    </>
  );
}

/** A skill of the project, new (`name` empty) or to change. */
export function SkillForm({ context, name }: { context: QueveContext; name: string }) {
  const api = useMemo(() => client(context), [context]);
  const base = `projects/${encodeURIComponent(context.project.id)}/skills`;
  return (
    <ItemForm api={api} context={context} list={!name} path={name ? `${base}/${encodeURIComponent(name)}` : base}
      back={page(context)} backText={t("Skills")}
      title={(skill) => (skill ? t("Skill «{0}»", String(skill.name)) : t("New skill"))}
      help={t("The instructions are a procedure: which steps to follow, with which criteria and in which format to answer. The description says what it is for and when to use it, and also when not: the model reads it to decide whether to apply it even if nobody names it.")}
      saved={(skill) => t("Skill «{0}» saved.", String(skill.name))}
      deleted={(skill) => t("Skill «{0}» deleted.", String(skill.name))}
      deleteHeading={t("Delete the skill")} deleteText={(skill) => t("Delete «{0}»", String(skill.name))}
      body={(values) => ({ name: values.name, title: values.title, description: values.description,
                           instructions: values.instructions, only_when_asked: Boolean(values.only_when_asked) })} />
  );
}
