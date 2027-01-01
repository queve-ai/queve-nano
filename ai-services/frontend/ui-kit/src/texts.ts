// The texts of the interfaces: the code has them in English, and a catalogue has each one in another language. `{0}` is
// the first value. A text without translation is shown in English.
import es from "./locale/es.json"; // those of these components; each page adds its own

const catalogues: Record<string, Record<string, string>> = { es };

export function addTexts(language: string, texts: Record<string, string>): void {
  catalogues[language] = { ...catalogues[language], ...texts };
}

/** The language of the page, which the server writes in it. */
export const language = (): string => (document.documentElement.lang || "en").slice(0, 2);

export function t(text: string, ...values: (string | number)[]): string {
  return (catalogues[language()]?.[text] ?? text).replace(/\{(\d+)\}/g, (_, place: string) => String(values[Number(place)] ?? ""));
}
