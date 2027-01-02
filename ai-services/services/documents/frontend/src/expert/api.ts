// The client of the public API for what is only of an expert (docs/design/documents.md, 11): its settings,
// what is public, the default expert of the project, all the experts of the project at once, creating and
// deleting it. The documents of an expert go through the common client (sources/api.ts), with the base of
// its routes, experts/{e}. Managing it and creating one, in manage.ts, which only the screens of the
// management load.
import { API, getJSON, pathOf } from "@queve/ui-kit/api";
import { summary, type RawDocument, type RawDocuments } from "../sources/api";
import type { CollectionDocuments } from "../sources/types";
import type { Schemas } from "../schemas";

/** The base of the routes of an expert in the API. */
export const expertApi = (expert: string): string => `${API}/experts/${expert}`;

// -- What the API answers (only what the app reads) --------------------------------------------------

export type RawExpert = Schemas["Expert"];

// -- Using an expert ----------------------------------------------------------------------------------

/** The experts of the project that can be asked with this one, each with what who looks can read. */
export async function projectTree(expert: string): Promise<CollectionDocuments[]> {
  const found = await getJSON<RawDocuments & { experts?: (RawExpert & { documents: RawDocument[] })[] }>(
    `${expertApi(expert)}/documents?experts=all`);
  return (found.experts ?? []).map((e) => {
    const page = pathOf(e.url);
    return { id: e.id, name: e.name, url: page, chatOpen: e.chat_open, norms: e.norms,
             documents: e.documents.map((d) => summary(d, page)) };
  });
}
