// The form of an item of a service that the API describes (?describe=true; config/apitools.form_schema): a skill or an
// MCP server of a project. It paints its fields, saves it (POST to create it, PATCH to change it), deletes it, and goes
// back to the list with the message of how it went, as the views of Django did with their redirection.
import { useEffect, useState, type ReactNode } from "react";
import { ApiError } from "@queve/ui-kit/api";
import type { QueveContext } from "@queve/ui-kit/context";
import { errorText, fieldsOf, FormErrors, Messages, type Message } from "@queve/ui-kit/portal";
import type { Client } from "@queve/ui-kit/client";
import { DescribedField, initial, type Described, type Values } from "@queve/ui-kit/fields";
import { flash, toChat } from "./messages";
import { t } from "./texts";

export interface Editable {
  form?: Described[];
  [key: string]: unknown;
}

export function ItemForm({ api, context, path, list, back, backText, title, help, saved, deleted, deleteHeading, deleteText, body,
  autoComplete }: {
  api: Client; context: QueveContext;
  /** The route of the item (to read and change it) or of the list (to create one), under the base of the API. */
  path: string;
  /** Whether it is a new one (POST to `path`). */
  list: boolean;
  /** The address of the list, to go back. */
  back: string;
  /** The text of the link back («Skills»). */
  backText: string;
  title: (item: Editable | null) => string;
  help: ReactNode;
  saved: (item: Record<string, unknown>) => string;
  deleted: (item: Editable) => string;
  /** The title of the part to delete it («Delete it»). */
  deleteHeading: string;
  deleteText: (item: Editable) => string;
  /** What is sent, from the values of the form. */
  body: (values: Values) => Record<string, unknown>;
  autoComplete?: string;
}) {
  const [item, setItem] = useState<Editable | null>(null);
  const [values, setValues] = useState<Values>({});
  const [errors, setErrors] = useState<Record<string, string[]>>({});
  const [general, setGeneral] = useState<string[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [failed, setFailed] = useState("");
  const [sending, setSending] = useState(false);
  useEffect(() => {
    let gone = false;
    api.get<Editable>(`${path}?describe=true`).then((found) => {
      if (gone) return;
      if (!found.form) {           // who does not manage the project: nothing to change
        setFailed(t("Only the owners and the editors of the project change it."));
        return;
      }
      if (list && found.open === false) {
        setFailed(t("The project is closed: it is not changed."));
        return;
      }
      setItem(found);
      setValues(initial(found.form));
    }).catch((error: unknown) => !gone && setFailed(errorText(error)));
    return () => {
      gone = true;
    };
  }, [api, path, list]);
  if (failed) return <><p className="back"><a href={back}>← {backText}</a></p><p className="error" role="alert">{failed}</p></>;
  if (!item) return <p className="muted">{t("Loading…")}</p>;
  const current = list ? null : item;

  async function save() {
    setSending(true);
    setErrors({});
    setGeneral([]);
    setMessages([]);
    try {
      const sent = body(values);
      const made = list ? await api.send<Record<string, unknown>>(path, "POST", sent)
        : await api.send<Record<string, unknown>>(path, "PATCH", sent);
      flash([toChat(saved(made))]);
      context.navigate(back);
    } catch (error) {
      if (error instanceof ApiError && error.code === "invalid_fields") {
        const found = fieldsOf(error);
        setErrors(found);
        const known = new Set((item!.form ?? []).map((f) => f.name));
        const rest = Object.entries(found).filter(([n]) => !known.has(n)).flatMap(([, e]) => e);
        setGeneral(rest);
      } else setMessages([{ kind: "error", text: errorText(error) }]);
    } finally {
      setSending(false);
    }
  }

  async function remove() {
    setSending(true);
    try {
      await api.send(path, "DELETE");
      flash([{ kind: "success", text: deleted(item!) }]);
      context.navigate(back);
    } catch (error) {
      setMessages([{ kind: "error", text: errorText(error) }]);
      setSending(false);
    }
  }

  return (
    <>
      <p className="back"><a href={back}>← {backText}</a></p>
      <h2>{title(current)}</h2>
      <Messages messages={messages} />
      <p className="help">{help}</p>
      <form noValidate autoComplete={autoComplete} onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}>
        <FormErrors errors={general} />
        {(item.form ?? []).map((field) => (
          <DescribedField key={field.name} field={field} value={values[field.name]} errors={errors[field.name]}
            onChange={(value) => setValues((v) => ({ ...v, [field.name]: value }))} />
        ))}
        <p><button type="submit" disabled={sending}>{t("Save")}</button>{" "}
          <a className="button secondary" href={back}>{t("Cancel")}</a></p>
      </form>
      {current && (
        <>
          <h3>{deleteHeading}</h3>
          <form onSubmit={(e) => {
            e.preventDefault();
            void remove();
          }}>
            <p>{t("It will no longer be in the chat of the project. The conversations where it was used do not change.")}</p>
            <button type="submit" className="danger" disabled={sending}>{deleteText(current)}</button>
          </form>
        </>
      )}
    </>
  );
}
