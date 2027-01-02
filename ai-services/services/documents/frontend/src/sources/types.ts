// What the app shows of the documents of a collection, to read them and to manage them: the answers of
// the public API (services/documents/api/), as sources/api.ts gives them.
import type { Field } from "../forms/types";

export interface DocumentSummary {
  id: number;
  slug: string;
  title: string;
  /** Its folder in the expert, or empty: the side bar groups them, to mark a whole folder. */
  folder: string;
  url: string;
  kind: string;
  pages: number;
  inForce: boolean;
  public: boolean;
  version: number;
  publishedAt: string | null;
  downloadable: boolean;
  /** The PDF of the viewer, if it has one. */
  pdf: string | null;
  /** Its route in the API (its fragments are below it). */
  api: string;
}

/** A collection with the documents that the person can read: this one alone or, in an expert, all the
 *  experts of the project, to ask all of them at once (the API, documents?experts=all). */
export interface CollectionDocuments {
  id: string;
  name: string;
  /** Its address: the base of its documents in the viewer. */
  url: string;
  chatOpen: boolean;
  norms: boolean;
  documents: DocumentSummary[];
}

export interface OutlineEntry {
  level: number;
  title: string;
  anchor: string;
}

export interface DocumentDetail extends DocumentSummary {
  html: string;
  outline: OutlineEntry[];
  official: boolean;
  source: { url: string; fetchedAt: string | null } | null;
  norm: {
    rank: string;
    body: string;
    approvedOn: string | null;
    publishedIn: string;
    modifies: string;
    repeals: string;
  } | null;
  original: string;
  originalName: string;
}

export interface VersionRow {
  number: number;
  status: "converting" | "review" | "indexing" | "published" | "superseded" | "failed";
  statusLabel: string;
  error: string;
  warnings: { text: string; pages: number[] }[];
  file: string;
  source: string;
  converter: string;
  pages: number;
  createdAt: string;
  corrected: boolean;
  viewPdf: "" | "pending" | "ready" | "failed";
  viewPdfError: string;
  published: boolean;
  review: string;
  pdf: string | null;
}

export interface DocumentRow {
  id: number;
  slug: string;
  title: string;
  position: number;
  /** Its folder, or empty. */
  folder: string;
  visibility: string;
  effective: string;
  public: boolean;
  url: string;
  manage: string;
  current: number | null;
  last: VersionRow | null;
}

/** What the list of the documents of a collection needs, to manage them (the management of an expert
 *  gives it, with more). */
export interface DocumentsData {
  documents: DocumentRow[];
  /** What its search lacks in this installation (without a model of embeddings, documents of another one, no reranker). */
  searchNotes?: string[];
  /** The folders that its documents have, by name. */
  folders: string[];
  /** The forms to add one with its data and to import one from a web. */
  upload: Field[];
  import: Field[];
  space: { used: number; project: number; limit: number | null; maxFile: number };
  canAdd: boolean;
  /** Whether its documents can be made public (an expert of the project, with the public experts on). */
  canMakePublic: boolean;
}

export interface DocumentData {
  document: DocumentRow;
  form: Field[];
  replace: Field[];
  versions: VersionRow[];
}

export interface ReviewData {
  version: VersionRow;
  markdown: string;
  converted: string;
  html: string;
  outline: { level: number; title: string; anchor: string }[];
  editable: boolean;
  original: string;
  document: { title: string; slug: string; url: string };
}

/** Still being converted, indexed or printed to PDF: the screen asks again in a moment. */
export function busy(row: DocumentRow | { last: VersionRow | null }): boolean {
  const last = row.last;
  return Boolean(last && (last.status === "converting" || last.status === "indexing" || last.viewPdf === "pending"));
}
