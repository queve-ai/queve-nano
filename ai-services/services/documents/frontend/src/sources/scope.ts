// The scope of the questions: what is done with each document of the collection (docs/design/documents.md,
// 2.3 and 3.2). null: every document is searched, the default. An expert and a notebook use only "search" and
// "off", their boxes (a notebook sends its marked sources whole when they fit: docs/design/notebooks.md, 6);
// "summary" and "full" are for the precomputed summaries, when they come.

export type Mode = "search" | "summary" | "full" | "off";

export interface ScopeEntry {
  document: number;
  mode: Mode;
}

/** Every document of the list, each with its mode; null, all of them searched. */
export type Scope = ScopeEntry[] | null;

export function modeOf(scope: Scope, document: number): Mode {
  return scope === null ? "search" : (scope.find((e) => e.document === document)?.mode ?? "off");
}

/** The documents searched, in their order: null for all of them (`documents` in ask and search). */
export function searched(scope: Scope): number[] | null {
  return scope === null ? null : scope.filter((e) => e.mode === "search").map((e) => e.document);
}

/** The scope with some documents in a mode, over all the documents of the list (`all`): null again
 *  when all of them are searched. */
export function withMode(scope: Scope, all: number[], documents: number[], mode: Mode): Scope {
  const next = new Map(all.map((document) => [document, modeOf(scope, document)]));
  documents.forEach((document) => next.set(document, mode));
  return all.every((document) => next.get(document) === "search")
    ? null
    : all.map((document) => ({ document, mode: next.get(document) ?? "off" }));
}

/** Only these documents searched, the others of the list left out. */
export function only(all: number[], documents: number[]): Scope {
  return all.map((document) => ({ document, mode: documents.includes(document) ? "search" : "off" }));
}
