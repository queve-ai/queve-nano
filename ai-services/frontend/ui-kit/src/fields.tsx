// A field of a form of Django that the API describes (config/apitools.form_schema): the server decides the fields,
// their labels, their choices and what is wrong, and the component paints them as _fields.html did, with the classes
// of the portal.
import type { ReactNode } from "react";
import type { Schemas } from "./answers";
import { Field } from "./portal";

export type Described = Schemas["FormField"];

export type Values = Record<string, string | boolean>;

export function initial(fields: Described[]): Values {
  return Object.fromEntries(fields.filter((f) => f.type !== "file")
    .map((f) => [f.name, f.type === "checkbox" ? Boolean(f.value) : String(f.value ?? "")]));
}

/** The control of a field, with its label, its help and its errors; `before` goes before the control (the buttons of
 * the language), and `around` wraps it (the zone to drop a file). */
export function DescribedField({ field, value, errors, onChange, onFile, around, before, hidden }: {
  field: Described; value: string | boolean | undefined; errors?: string[];
  onChange: (value: string | boolean) => void; onFile?: (file: File | null) => void;
  around?: (control: ReactNode) => ReactNode; before?: ReactNode;
  /** The control, hidden (the language, chosen with its buttons). */
  hidden?: boolean;
}) {
  const id = `id_${field.name}`;
  const common = { id, name: field.name, disabled: field.disabled, required: field.required, hidden,
                   "aria-describedby": field.help ? `${id}_helptext` : undefined, "aria-invalid": errors?.length ? true : undefined };
  let control: ReactNode;
  if (field.type === "checkbox") {
    control = <input type="checkbox" {...common} checked={Boolean(value)} onChange={(e) => onChange(e.target.checked)} />;
  } else if (field.type === "select") {
    control = (
      <select {...common} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}>
        {(field.choices ?? []).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
      </select>
    );
  } else if (field.type === "radio") {
    // As Django paints a RadioSelect: a label for each option, in a block with the id of the field.
    control = (
      <div id={id} role="radiogroup" aria-label={field.label} aria-describedby={common["aria-describedby"]}>
        {(field.choices ?? []).map(([v, label], i) => (
          <div key={v}><label htmlFor={`${id}_${i}`}>
            <input type="radio" id={`${id}_${i}`} name={field.name} value={v} checked={String(value ?? "") === v}
              disabled={field.disabled} onChange={() => onChange(v)} />{" "}{label}</label></div>
        ))}
      </div>
    );
  } else if (field.type === "textarea") {
    control = <textarea {...common} rows={field.attrs?.rows ?? 4} value={String(value ?? "")} maxLength={field.maxLength ?? undefined}
                        onChange={(e) => onChange(e.target.value)} />;
  } else if (field.type === "file") {
    control = <input type="file" {...common} accept={field.attrs?.accept} onChange={(e) => onFile?.(e.target.files?.[0] ?? null)} />;
  } else {
    const type = { number: "number", url: "url", date: "date", datetime: "datetime-local", password: "password" }[field.type as string] ?? "text";
    control = <input type={type} {...common} autoComplete={type === "password" ? "new-password" : undefined} value={String(value ?? "")} maxLength={field.maxLength ?? undefined}
                     min={field.attrs?.min} max={field.attrs?.max} onChange={(e) => onChange(e.target.value)} />;
  }
  return (
    <Field id={id} label={field.label} help={field.help} errors={errors}>
      {before}
      {around ? around(control) : control}
    </Field>
  );
}
