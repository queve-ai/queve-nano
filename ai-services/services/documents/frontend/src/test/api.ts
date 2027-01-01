// What the public API answers (services/documents/api/), from the fixtures of the tests in the shapes of the
// app: the tests describe what the screens show, and the fake server answers as the API.
export const API = "/api/queve/v1/experts/";

interface AppDocument {
  id: number;
  slug: string;
  title: string;
  folder?: string;
  url: string;
  kind: string;
  pages: number;
  inForce: boolean;
  public: boolean;
  version: number;
  publishedAt: string | null;
  downloadable: boolean;
  pdf?: string | null;
  html?: string;
  outline?: unknown[];
  official?: boolean;
  source?: { url: string; fetchedAt: string | null } | null;
  norm?: null;
}

/** The expert of a link of the viewer (/p/<project>/experts/<id>/docs/<doc>). */
export const expertOf = (url: string): string => url.split("/experts/")[1].split("/")[0];

/** The route of a document in the API. */
export const documentApi = (d: { id: number; url: string }): string => `${API}${expertOf(d.url)}/documents/${d.id}`;

export function rawDocument(d: AppDocument): Record<string, unknown> {
  const api = documentApi(d);
  return {
    id: d.id, slug: d.slug, title: d.title, folder: d.folder ?? "", url: `http://localhost${d.url}`, api, kind: d.kind,
    pages: d.pages, in_force: d.inForce, public: d.public, version: d.version, published_at: d.publishedAt, published: true,
    downloadable: d.downloadable, pdf: d.pdf ?? null, original: d.downloadable ? `${api}/original` : null,
    ...(d.html !== undefined ? {
      html: d.html, outline: d.outline ?? [], official: Boolean(d.official),
      source: d.source ? { url: d.source.url, fetched_at: d.source.fetchedAt } : null, norm: d.norm ?? null,
    } : {}),
  };
}

/** The list of the documents of an expert (documents of the API). */
export const rawList = (docs: AppDocument[], extra: Record<string, unknown> = {}) =>
  ({ object: "list", data: docs.map(rawDocument), folders: [], ...extra });
