// A form of Django, painted from its description (services/documents/forms_json.py): the server
// decides the fields, their choices and what is wrong; the app keeps the values while one types
// and shows the errors next to each field. With `validate`, the server says what is wrong while
// one types (without saving), for the fields already touched.
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { ApiError } from "@queve/ui-kit/api";
import type { Field } from "./types";
import { Button, Notice } from "./ui";
import { t } from "../texts";

export type Values = Record<string, string | number | boolean>;

export function initialValues(fields: Field[]): Values {
  return Object.fromEntries(fields.filter((f) => f.type !== "file").map((f) => [f.name, f.value]));
}

interface Props {
  fields: Field[];
  /** Only these fields, in this order (the others keep their value). */
  only?: string[];
  submit: string;
  onSubmit: (values: Values) => Promise<unknown>;
  footer?: ReactNode;
  saved?: string;
  /** Asks the server what is wrong with these values, without saving. */
  validate?: (values: Values) => Promise<Record<string, { message: string }[]>>;
}

const VALIDATE_MS = 500;

export function FieldInput({ field, value, error, onChange }: { field: Field; value: Values[string]; error?: string; onChange: (value: Values[string]) => void }) {
  const id = `${useId()}-${field.name}`;
  const described = [field.help ? `${id}-help` : "", error ? `${id}-error` : ""].filter(Boolean).join(" ") || undefined;
  const common = { id, name: field.name, disabled: field.disabled, "aria-describedby": described, "aria-invalid": error ? true : undefined };
  const box = "w-full rounded-lg border border-border-medium bg-surface-primary px-3 py-2 text-sm text-text-primary disabled:opacity-60";
  let input: ReactNode;
  if (field.type === "checkbox") {
    return (
      <div className="flex items-start gap-2 py-1">
        <input type="checkbox" {...common} checked={Boolean(value)} onChange={(e) => onChange(e.target.checked)} className="mt-1 h-4 w-4 accent-[var(--accent)]" />
        <div>
          <label htmlFor={id} className="text-sm font-medium">{field.label}</label>
          {field.help ? <p id={`${id}-help`} className="text-xs text-text-secondary">{field.help}</p> : null}
          {error ? <p id={`${id}-error`} className="text-xs text-text-destructive">{error}</p> : null}
        </div>
      </div>
    );
  }
  if (field.type === "select") {
    input = (
      <select {...common} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} className={box}>
        {(field.choices ?? []).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
      </select>
    );
  } else if (field.type === "textarea") {
    input = <textarea {...common} rows={field.name === "instructions" ? 8 : 3} value={String(value ?? "")} maxLength={field.maxLength ?? undefined}
                      onChange={(e) => onChange(e.target.value)} className={box} />;
  } else {
    const type = { datetime: "datetime-local", date: "date", url: "url", number: "number" }[field.type as string] ?? "text";
    input = <input {...common} type={type} value={String(value ?? "")} maxLength={field.maxLength ?? undefined}
                   onChange={(e) => onChange(type === "number" ? Number(e.target.value) : e.target.value)} className={box} />;
  }
  return (
    <div className="flex flex-col gap-1 py-1">
      <label htmlFor={id} className="text-sm font-medium">{field.label}{field.required ? <span aria-hidden> *</span> : null}</label>
      {input}
      {field.help ? <p id={`${id}-help`} className="text-xs text-text-secondary">{field.help}</p> : null}
      {error ? <p id={`${id}-error`} className="text-xs text-text-destructive">{error}</p> : null}
    </div>
  );
}

export function Form({ fields, only, submit, onSubmit, footer, saved, validate }: Props) {
  const [values, setValues] = useState<Values>(() => initialValues(fields));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [touched, setTouched] = useState<Set<string>>(new Set());
  const round = useRef(0);
  useEffect(() => {
    if (!validate || !touched.size) return;
    const mine = ++round.current;
    const timer = setTimeout(() => {
      validate(values)
        .then((found) => {
          if (mine !== round.current) return;   // an older answer
          setErrors(Object.fromEntries(Object.entries(found).filter(([name]) => touched.has(name))
            .map(([name, list]) => [name, list.map((e) => e.message).join(" ")])));
        })
        .catch(() => undefined);
    }, VALIDATE_MS);
    return () => clearTimeout(timer);
  }, [values, touched, validate]);
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  // The values of the server are put back only when the form of the server changes (after saving, for example), not
  // when the same form comes again: a screen that asks for its data every few seconds would lose what is being written.
  const painted = useRef(JSON.stringify(fields));
  useEffect(() => {
    const now = JSON.stringify(fields);
    if (now === painted.current) return;
    painted.current = now;
    setValues(initialValues(fields));
  }, [fields]);
  const shown = only ? only.map((name) => fields.find((f) => f.name === name)).filter((f): f is Field => Boolean(f)) : fields.filter((f) => f.type !== "file");

  const send = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      round.current++;   // what was being checked no longer counts
      await onSubmit(values);
      setErrors({});
      setTouched(new Set());
      setMessage(saved ? { tone: "ok", text: saved } : null);
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(Object.fromEntries(Object.entries(error.fields).map(([name, list]) => [name, list.map((e) => e.message).join(" ")])));
        setMessage({ tone: "error", text: error.message });
      } else {
        setMessage({ tone: "error", text: t("It could not be saved.") });
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={send} noValidate className="flex flex-col gap-1">
      {shown.map((field) => (
        <FieldInput key={field.name} field={field} value={values[field.name]} error={errors[field.name]}
                    onChange={(value) => {
                      setValues((current) => ({ ...current, [field.name]: value }));
                      setTouched((current) => (current.has(field.name) ? current : new Set(current).add(field.name)));
                    }} />
      ))}
      {errors.__all__ ? <Notice tone="error">{errors.__all__}</Notice> : null}
      {message ? <Notice tone={message.tone === "ok" ? "ok" : "error"}>{message.text}</Notice> : null}
      {footer}
      <div className="pt-2">
        <Button kind="primary" type="submit" disabled={busy}>{submit}</Button>
      </div>
    </form>
  );
}
