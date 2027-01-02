// What the pages of queve paint with the classes of the portal (site.css and portal.css), as the templates of Django did
// (portal/templates/projects/_fields.html and the messages of base.html): the messages of what a page has just done, a
// field of a form with its help and its errors, and the errors of the whole form. The shell and the components of the
// services that live in the pages of queve share them (docs/design/software-architecture.md, 2.9).
import type { ReactNode } from "react";
import { ApiError } from "./api";

export type Message = { kind: "success" | "info" | "warning" | "error"; text: string };

/** The messages of the page, as Django gave them after a change (ul.messages at the top of the content). */
export function Messages({ messages }: { messages: Message[] }) {
  if (!messages.length) return null;
  return <ul className="messages" role="status">{messages.map((m, i) => <li key={i} className={m.kind}>{m.text}</li>)}</ul>;
}

/** The text of an error of the API (or of anything else) for the page. */
export function errorText(error: unknown): string {
  return error instanceof ApiError || error instanceof Error ? error.message : String(error);
}

/** The errors of each field that the API gave (ApiError.fields), by name. */
export function fieldsOf(error: unknown): Record<string, string[]> {
  if (!(error instanceof ApiError)) return {};
  return Object.fromEntries(Object.entries(error.fields).map(([name, list]) => [name, list.map((e) => e.message)]));
}

/** A field as _fields.html paints it: its label, the control, its help and its errors. */
export function Field({ id, label, help, errors, children }: {
  id: string; label: string; help?: string; errors?: string[]; children: ReactNode;
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}:</label> {children}
      {help && <p className="help" id={`${id}_helptext`}>{help}</p>}
      {errors && errors.length > 0 && <div role="alert"><ul className="errorlist">{errors.map((e) => <li key={e}>{e}</li>)}</ul></div>}
    </div>
  );
}

/** The errors of the whole form (non_field_errors). */
export function FormErrors({ errors }: { errors?: string[] }) {
  if (!errors || !errors.length) return null;
  return <div role="alert" className="errorlist"><ul className="errorlist nonfield">{errors.map((e) => <li key={e}>{e}</li>)}</ul></div>;
}
