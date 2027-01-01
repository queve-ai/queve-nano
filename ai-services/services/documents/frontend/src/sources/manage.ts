// The client of the public API to manage the documents of a collection, of any kind: uploading them, acting
// on several, their versions and the review, each with the base of the routes of its collection (`api`).
// Only the screens of the management load it, in their own chunk (api.ts reads them).
import { getJSON, pathOf, postJSON, uploadForm } from "@queve/ui-kit/api";
import type { RawDocument, RawDocuments, RawReview, RawVersion } from "./api";
import type { DocumentData, DocumentRow, ReviewData, VersionRow } from "./types";

// -- The list ----------------------------------------------------------------------------------------

function versionRow(page: string, slug: string, v: RawVersion): VersionRow {
  return {
    number: v.number, status: v.status, statusLabel: v.status_label, error: v.error, warnings: v.warnings, file: v.file,
    source: v.source, converter: v.converter, pages: v.pages, createdAt: v.created_at, corrected: v.corrected,
    viewPdf: v.view_pdf ?? "", viewPdfError: v.view_pdf_error, published: v.published,
    review: `${page}manage/docs/${slug}/v/${v.number}/review`, pdf: v.pdf,
  };
}

export function documentRow(page: string, d: RawDocument): DocumentRow {
  return {
    id: d.id, slug: d.slug, title: d.title, position: d.position ?? 0, folder: d.folder, visibility: d.visibility ?? "",
    effective: d.effective_visibility ?? "", public: d.public, url: pathOf(d.url) || `${page}docs/${d.slug}`,
    manage: `${page}manage/docs/${d.slug}/`, current: d.version, last: d.last ? versionRow(page, d.slug, d.last) : null,
  };
}

/** All its documents, with the state of their last version and the forms to add them (who manages it). */
export const managedDocuments = (api: string): Promise<RawDocuments> => getJSON<RawDocuments>(`${api}/documents?describe=true`);

type Values = Record<string, unknown>;

export const upload = (api: string, form: FormData, onProgress?: (fraction: number) => void): Promise<unknown> =>
  uploadForm(`${api}/documents`, form, onProgress);

export const importWeb = (api: string, values: Values): Promise<unknown> => postJSON(`${api}/documents`, values);

export const batch = (api: string, body: { action: string; documents: number[]; folder?: string }) =>
  postJSON<{ results: { id: number; ok: boolean; error?: string }[] }>(`${api}/documents/batch`, body);

export const order = (api: string, documents: number[]): Promise<unknown> =>
  postJSON(`${api}/documents/order`, { documents }, "PUT");

// -- A document and the review of its versions ----------------------------------------------------------

const documentApi = (api: string, doc: number): string => `${api}/documents/${doc}`;

/** A document with its versions and its forms; `page`, the address of its collection. */
export async function documentData(api: string, page: string, doc: number): Promise<DocumentData> {
  const d = await getJSON<RawDocument>(`${documentApi(api, doc)}?describe=true`);
  return {
    document: documentRow(page, d),
    form: d.forms?.document ?? [], replace: d.forms?.version ?? [],
    versions: (d.versions ?? []).map((v) => versionRow(page, d.slug, v)),
  };
}

export const saveDocument = (api: string, doc: number, values: Values): Promise<unknown> =>
  postJSON(documentApi(api, doc), values, "PATCH");

export const newVersion = (api: string, doc: number, form: FormData, onProgress?: (fraction: number) => void): Promise<unknown> =>
  uploadForm(`${documentApi(api, doc)}/versions`, form, onProgress);

export const removeDocument = (api: string, doc: number): Promise<unknown> =>
  postJSON(documentApi(api, doc), undefined, "DELETE");

function review(page: string, r: RawReview): ReviewData {
  return {
    version: versionRow(page, r.document.slug, r), markdown: r.markdown, converted: r.converted, html: r.html,
    outline: r.outline, editable: r.editable, original: r.original ?? "",
    document: { title: r.document.title, slug: r.document.slug, url: pathOf(r.document.url) },
  };
}

const versionApi = (api: string, doc: number, n: number): string => `${documentApi(api, doc)}/versions/${n}`;

export const reviewData = async (api: string, page: string, doc: number, n: number): Promise<ReviewData> =>
  review(page, await getJSON<RawReview>(versionApi(api, doc, n)));

export const correct = async (api: string, page: string, doc: number, n: number, markdown: string): Promise<ReviewData> =>
  review(page, await postJSON<RawReview>(versionApi(api, doc, n), { markdown }, "PATCH"));

export const preview = (api: string, doc: number, n: number, markdown: string) =>
  postJSON<{ html: string }>(`${versionApi(api, doc, n)}/preview`, { markdown });

export const publish = (api: string, doc: number, n: number): Promise<unknown> =>
  postJSON(`${versionApi(api, doc, n)}/publish`, undefined);
