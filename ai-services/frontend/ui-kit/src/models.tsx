// The chooser of the model of a service, on any platform: what its API gives of ctx.models.options() of the SDK
// (queve_service.model_details) is what it shows. With only one model there is nothing to choose, and it paints nothing.
// What the platform does not say of a model, it says that it is not known: it never guesses it.
import { language, t } from "./texts";


/** What a model costs: `credits` for each `per` units of what it reads (`input`), makes (`output`) or had already read. */
export interface ModelPrice {
  of: "input" | "output" | "cached_input";
  credits: number;
  per: number;
  unit: "token" | "character" | "second" | "image";
}

/** A model, as the SDK gives it (Option); null, what the platform does not say. */
export interface ModelOption {
  name: string;
  type: string | null;
  description: string;
  exact: string | null;
  context: number | null;
  vision: boolean | null;
  reasoning: boolean | null;
  tools: boolean | null;
  prices: ModelPrice[] | null;
}

/** A text that is said after the module is loaded, with t(). */
const later = (text: string) => text;
const UNITS = { token: [later("token"), later("tokens")], character: [later("character"), later("characters")],
                second: [later("second"), later("seconds")], image: [later("image"), later("images")] };
const OF = { input: later("of input"), output: later("of output"), cached_input: later("of repeated input") };

const number = (n: number, decimals = 0) =>
  n.toLocaleString(language(), { maximumFractionDigits: decimals, useGrouping: "always" } as Intl.NumberFormatOptions);

function price({ of, credits, per, unit }: ModelPrice): string {
  const [one, many] = UNITS[unit];
  // As in the list of prices: up to four decimals, which a small price needs.
  const quantity = per === 1 ? t(one) : `${number(per)}${per % 1_000_000 || language() !== "es" ? "" : " de"} ${t(many)}`;
  return credits === 1 ? t("{0} credit per {1} {2}", number(credits, 4), quantity, t(OF[of]))
    : t("{0} credits per {1} {2}", number(credits, 4), quantity, t(OF[of]));
}

/** What a model is, in a line for each thing: what it does, what it costs and what is not known of it. */
export function about(model: ModelOption): string[] {
  const does = [model.context !== null && t("{0} tokens of context", number(model.context)), model.vision && t("sees images"),
                model.reasoning && t("reasons"), model.tools && t("uses tools")].filter(Boolean);
  const unknown = [model.type === null && t("what type it is"), model.context === null && t("its context"), model.vision === null && t("whether it sees images"),
                   model.reasoning === null && t("whether it reasons"), model.tools === null && t("whether it uses tools"),
                   model.prices === null && t("its price")].filter(Boolean);
  const free = model.prices?.every((p) => p.credits === 0);
  return [model.description, does.join(", "), model.prices === null ? "" : free ? t("Free") : model.prices.map(price).join(t(" and ")),
          unknown.length ? t("It is not known {0}", unknown.join(", ")) : ""]
    .filter(Boolean).map((line) => `${line[0].toUpperCase()}${line.slice(1).replace(/\.$/, "")}.`);
}

/** The select of the model, with what the chosen one is under it. */
export function ModelChooser({ id, models, value, onChange, label = t("Model"), disabled }: {
  id: string; models: ModelOption[]; value: string; onChange: (name: string) => void; label?: string; disabled?: boolean;
}) {
  if (models.length < 2) return null;
  const chosen = models.find((m) => m.name === value) ?? models[0];
  return (
    <p>
      <label htmlFor={id}>{label}</label>
      <select id={id} value={chosen.name} disabled={disabled} aria-describedby={`${id}_about`} onChange={(e) => onChange(e.target.value)}>
        {models.map((m) => <option key={m.name} value={m.name}>{m.type === null ? t("{0} (its type is not known)", m.name) : m.name}</option>)}
      </select>
      <span className="help" style={{ display: "block" }} id={`${id}_about`}>{about(chosen).join(" ")}</span>
    </p>
  );
}
