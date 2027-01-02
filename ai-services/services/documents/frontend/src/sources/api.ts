// The client of the public API for the documents of a collection, of any kind (docs/design/documents.md,
// 3.5 and 11): each function receives the base of the routes of its collection (`api`; the expert's,
// experts/{e}) and gives the answers in the shapes that the screens use (types.ts). The links of the API
// are absolute; the app keeps their path, so that they work wherever it is served. Documents are named by
// their number in the API, and by their address in the pages of the app: the lists give both. Managing them,
// in manage.ts, which only the screens of the management load.
import { API, ApiError, getJSON, pathOf, withParam } from "@queve/ui-kit/api";
import type { DocumentDetail, DocumentSummary } from "./types";
import type { Schemas } from "../schemas";
import { t } from "../texts";

// -- What the API answers (only what the app reads) --------------------------------------------------

export type RawVersion = Schemas["Version"];

export type RawDocument = Schemas["Document"];

export type RawDocuments = Schemas["DocumentList"];

export type RawReview = Schemas["VersionReview"];

// -- Reading them ---------------------------------------------------------------------------------------

/** A document as the lists and the viewer show it; `page`, the address of its collection. */
export function summary(d: RawDocument, page: string): DocumentSummary {
  return {
    id: d.id, slug: d.slug, title: d.title, folder: d.folder, url: pathOf(d.url) || `${page}docs/${d.slug}`, api: d.api,
    kind: d.kind ?? "", pages: d.pages ?? 0, inForce: d.in_force, public: d.public, version: d.version ?? 0,
    publishedAt: d.published_at, downloadable: d.downloadable, pdf: d.pdf,
  };
}

/** The documents of the collection that who looks can read (who manages it gets all of them from the API:
 *  only the published ones are read). */
export async function documentsOf(api: string, page: string): Promise<DocumentSummary[]> {
  const found = await getJSON<RawDocuments>(`${api}/documents`);
  return found.data.filter((d) => d.published).map((d) => summary(d, page));
}

// The base of the routes of each collection, by the address of its pages: the root of each kind registers
// its own. Without one, the address of an expert, /p/<project>/experts/<id>/, which is also the route
// of its documents in the API (the documents of the other experts of the project open in the viewer too).
const bases = new Map<string, string>();

export function registerCollection(page: string, api: string): void {
  bases.set(page, api);
}

function apiOf(page: string): string {
  return bases.get(page) ?? `${API}/experts/${page.replace(/\/$/, "").split("/").pop() ?? ""}`;
}

// The documents of each collection, to find a document by its address (the pages of the app use it).
const known = new Map<string, Promise<DocumentSummary[]>>();

/** Forget them (the tests; a document published meanwhile is found by asking again). */
export function forgetDocuments(): void {
  known.clear();
}

function listOf(page: string, fresh: boolean): Promise<DocumentSummary[]> {
  let list = known.get(page);
  if (!list || fresh) {
    list = documentsOf(apiOf(page), page);
    known.set(page, list);
    list.catch(() => known.delete(page));
  }
  return list;
}

/** A document, by the address of its collection and its own: what the viewer shows. */
export async function documentAt(page: string, slug: string): Promise<DocumentDetail> {
  const find = async (fresh: boolean) => (await listOf(page, fresh)).find((d) => d.slug === slug);
  const found = (await find(false)) ?? (await find(true));
  if (!found) throw new ApiError(t("Not found."), 404);
  const d = await getJSON<RawDocument>(found.api);
  return {
    ...summary(d, page), html: d.html ?? "", outline: d.outline ?? [], official: Boolean(d.official),
    source: d.source ? { url: d.source.url, fetchedAt: d.source.fetched_at } : null,
    norm: d.norm ? { rank: d.norm.rank, body: d.norm.body, approvedOn: d.norm.approved_on, publishedIn: d.norm.published_in,
                     modifies: d.norm.modifies, repeals: d.norm.repeals } : null,
    original: d.original ? withParam(d.original, "download=1") : "", originalName: `${d.slug}.${d.kind ?? ""}`,
  };
}

/** A cited fragment: its text, its page and where it is in the PDF. */
export function chunkOf<T>(doc: { api: string }, chunk: number): Promise<T> {
  return getJSON<T>(`${doc.api}/chunks/${chunk}`);
}

/** What a citation points to in a document, with the same answer: an indexed fragment (hl) or, without the
 *  index, an element of its conversion (el; docs/design/documents.md, 4.6). Null: neither. */
export function citedOf<T>(doc: { api: string }, cited: { chunk: number | null; element?: string | null }): Promise<T> | null {
  if (cited.chunk) return chunkOf<T>(doc, cited.chunk);
  return cited.element ? getJSON<T>(`${doc.api}/elements/${cited.element}`) : null;
}
