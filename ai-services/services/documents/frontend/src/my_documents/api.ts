// The client of «My documents» (docs/design/documents-service.md, 3.1): its documents through the routes of any
// collection in the public API (collections/{c}), and the batches of the AI service «Documents» through the API of
// the jobs (jobs?type=documents, jobs/{id}, batches/{id}/documents…), all with the token of context of the person that
// its page gives (app/page.ts).
import { API, getJSON, pathOf, postJSON, uploadForm, withParam } from "@queve/ui-kit/api";
import type { RawDocument } from "../sources/api";
import { managedDocuments } from "../sources/manage";
import type { Schemas } from "../schemas";

export const collectionApi = (id: string): string => `${API}/collections/${id}`;

export interface MyDocument {
  id: number;
  slug: string;
  title: string;
  /** The batch it came in («Batch of …»), or empty. */
  folder: string;
  url: string;
  status: string;
  statusLabel: string;
  /** The collection where it is: «My documents», or that of the team. */
  collection: string;
  /** Of the team: who uploaded it; empty, if it is not known. */
  by: string;
}

export async function myDocuments(api: string, page: string): Promise<MyDocument[]> {
  const found = await managedDocuments(api);
  return found.data.map((d) => ({
    id: d.id, slug: d.slug, title: d.title, folder: d.folder, url: pathOf(d.url) || `${page}docs/${d.slug}`,
    status: d.last?.status ?? "", statusLabel: d.last?.status_label ?? "", collection: api.split("/").pop()!, by: d.uploaded_by ?? "",
  }));
}

export type Doubt = NonNullable<RawDocument["doubts"]>[number];

export type CardValue = NonNullable<NonNullable<RawDocument["ai"]>["card"]>[string];

/** A work as GROBID reads it (and completed by DOI): a reference, or the header of a document. */
export type Reference = Schemas["Work"];

export interface DocumentInfo {
  id: number;
  slug: string;
  title: string;
  url: string;
  original: string;
  kind: string;
  pages: number;
  doubts: Doubt[];
  summary: string;
  card: Record<string, CardValue> | null;
  batch: string;
  /** Its header and its references, if they were extracted. */
  header: Reference | null;
  references: Reference[];
  /** The review of its published version. */
  review: string;
  /** Of the team: who uploaded it; empty, if it is not known. */
  by: string;
  /** And who corrected its conversion the last, or empty. */
  correctedBy: string;
}

export async function documentInfo(api: string, page: string, id: number): Promise<DocumentInfo> {
  const d = await getJSON<RawDocument>(`${api}/documents/${id}`);
  const url = pathOf(d.url) || `${page}docs/${d.slug}`;
  return {
    id: d.id, slug: d.slug, title: d.title, url, original: d.original ? withParam(d.original, "download=1") : "",
    kind: d.kind ?? "", pages: d.pages ?? 0, doubts: d.doubts ?? [], summary: d.ai?.summary ?? "",
    card: d.ai?.card ?? null, batch: d.batch ?? "",
    header: d.bibliography?.header && Object.keys(d.bibliography.header).length ? d.bibliography.header : null,
    references: d.bibliography?.references ?? [],
    review: d.version ? `${page}manage/docs/${d.slug}/v/${d.version}/review` : "", by: d.uploaded_by ?? "", correctedBy: d.corrected_by ?? "",
  };
}

export const removeDocument = (api: string, id: number): Promise<unknown> => postJSON(`${api}/documents/${id}`, undefined, "DELETE");

// -- The batches -------------------------------------------------------------------------------------------------

export interface BatchCounts {
  total: number;
  done: number;
  doubtful: number;
  failed: number;
}

export interface Batch {
  id: string;
  title: string;
  status: string;
  status_label: string;
  created_at: string;
  estimated_end: string | null;
  expires_at: string | null;
  percent: number;
  estimated_cost: number;
  cost: number;
  folder: string;
  documents: BatchCounts;
  zip: boolean;
  active: boolean;
  page: string;
  /** Its ZIP, signed for the person (links.result of the job), to add format=zip or partial=true. */
  result: string;
  /** The batch of the DOI of the references of another one, or the one that follows this one. */
  followup_of?: string | null;
  followup?: string | null;
  /** What it converts is of the team. */
  team?: boolean;
}

export type BatchRow = Schemas["JobDocumentList"]["data"][number];

export interface BatchDetail extends Batch {
  options: Partial<Options>;
  table: BatchRow[];
}

/** A batch as the API of the jobs gives it (jobs/api/jobs.py, job_json, with the summary of the type «documents»). */
interface Job {
  id: string;
  title: string;
  status: string;
  status_label: string;
  url: string;
  created_at: number;
  estimated_end: number | null;
  expires_at: number | null;
  progress: { percent: number };
  estimated_cost: string;
  cost: string;
  params: { options?: Partial<Options> };
  results: string[];
  links?: { result: string };
  // What the type says of a batch (its summary): in `details`, the generic field of every job.
  details: { documents: BatchCounts; folder: string; followup?: string | null; followup_of?: string | null; team?: boolean };
}

const ACTIVE = ["splitting", "queued", "running", "merging"];
const when = (seconds: number | null): string | null => (seconds === null ? null : new Date(seconds * 1000).toISOString());

function batchOf(job: Job): Batch {
  return {
    id: job.id, title: job.title, status: job.status, status_label: job.status_label, created_at: when(job.created_at)!,
    estimated_end: when(job.estimated_end), expires_at: when(job.expires_at), percent: job.progress.percent,
    estimated_cost: Number(job.estimated_cost), cost: Number(job.cost), folder: job.details.folder, documents: job.details.documents,
    zip: job.status === "completed" && job.results.includes("zip"), active: ACTIVE.includes(job.status), page: job.url,
    result: job.links?.result ?? `${API}/jobs/${job.id}/result`, followup_of: job.details.followup_of ?? null,
    followup: job.details.followup ?? null, team: job.details.team ?? false,
  };
}

export const batches = async (): Promise<Batch[]> =>
  (await getJSON<{ data: Job[] }>(`${API}/jobs?type=documents&limit=50`)).data.map(batchOf);

export async function batchDetail(id: string): Promise<BatchDetail> {
  const [job, rows] = await Promise.all([getJSON<Job>(`${API}/jobs/${id}`), getJSON<{ data: BatchRow[] }>(`${API}/batches/${id}/documents`)]);
  return { ...batchOf(job), options: job.params.options ?? {}, table: rows.data };
}

/** Its ZIP: the whole one once it has ended, or what has ended while it goes on. */
export const zipUrl = (batch: Batch): string => withParam(batch.result, batch.active ? "partial=true" : "format=zip");

export const cancelBatch = async (id: string): Promise<Batch> => batchOf(await postJSON<Job>(`${API}/jobs/${id}/cancel`, undefined));

export interface Options {
  reading: "auto" | "full" | "fast";
  figures: "none" | "extract" | "describe";
  summary: boolean;
  card: boolean;
  references: boolean;
  doi: "none" | "documents" | "all";
  /** Besides the Markdown and the JSON, always. */
  formats: ("docx" | "tex")[];
  originals: boolean;
  keep: boolean;
}

export interface EstimateRow {
  n: number;
  name: string;
  kind: string;
  pages: number;
  scanned: number;
  math: boolean;
  article: boolean;
  problem: string;
  reading: string;
  status: string;
  same_as?: number;
}

export interface Estimate {
  files: number;
  new: number;
  pages: number;
  pages_full: number;
  options: Options;
  /** false: nothing reads the references of the articles here, and they are not offered. */
  references_available?: boolean;
  estimated_cost: number;
  /** Only for one new document: its cost «now», at the interactive price. */
  estimated_cost_now: number | null;
  /** What is left to the person this week (only in the web; null: no limit), for the part the batch would take. */
  remaining?: number | null;
  space: { used_mb: number; needed_mb: number; limit_mb: number; fits: boolean };
  documents: EstimateRow[];
}

function form(fields: Record<string, string>, estimateOnly: boolean, files: File[] = []): FormData {
  const data = new FormData();
  data.append("type", "documents");
  files.forEach((file) => data.append("file", file));
  Object.entries(fields).forEach(([name, value]) => data.append(name, value));
  if (estimateOnly) data.append("estimate_only", "true");
  return data;
}

const strings = (options: object): Record<string, string> =>
  Object.fromEntries(Object.entries(options).map(([name, value]) => [name, String(value)]));

/** The estimate as the web shows it: its credits as numbers (the API gives them as strings). */
function estimateOf(found: Omit<Estimate, "estimated_cost" | "estimated_cost_now"> & { estimated_cost: string; estimated_cost_now: string | null }): Estimate {
  return { ...found, estimated_cost: Number(found.estimated_cost),
           estimated_cost_now: found.estimated_cost_now === null ? null : Number(found.estimated_cost_now) };
}

/** What the batch would be, without ordering it: the analysis of each file, the cost and the room. */
export const estimate = async (files: File[], options: Partial<Options>, onProgress?: (fraction: number) => void) =>
  estimateOf(await uploadForm(`${API}/batches/estimate`, form(strings(options), true, files), onProgress));

export const order = async (files: File[], options: Options & { now?: boolean }, onProgress?: (fraction: number) => void) =>
  batchOf(await uploadForm<Job>(`${API}/jobs`, form(strings(options), false, files), onProgress));

/** A batch again from documents of «My documents» (rebuild: with the corrections; repeat: converted again with
 * other options; ai: what the AI does, again), or only its estimate. With `batch`, those of a batch still there, with
 * its options. */
export type AgainMode = "rebuild" | "repeat" | "ai";

export async function again(mode: AgainMode, fields: Record<string, string>): Promise<Batch> {
  return batchOf(await uploadForm<Job>(`${API}/jobs`, form({ mode, ...fields }, false)));
}

export async function againEstimate(mode: AgainMode, fields: Record<string, string>): Promise<Estimate> {
  return estimateOf(await uploadForm(`${API}/batches/estimate`, form({ mode, ...fields }, true)));
}

// -- To an expert ------------------------------------------------------------------------------------------------

export interface ExpertChoice {
  id: string;
  name: string;
  /** Its management, where the copies wait for their review. */
  manage: string;
}

/** The experts of the project that the person manages, and whether they can create one. */
export async function expertsToFill(project: string): Promise<{ experts: ExpertChoice[]; canCreate: boolean }> {
  const found = await getJSON<{ data: { id: string; name: string; url: string; manage: boolean }[]; can_create: boolean }>(
    `${API}/projects/${project}/experts`);
  return { experts: found.data.filter((e) => e.manage).map((e) => ({ id: e.id, name: e.name, manage: `${pathOf(e.url)}manage/` })),
           canCreate: found.can_create };
}

export async function newExpert(project: string, name: string): Promise<ExpertChoice> {
  const made = await postJSON<{ id: string; name: string; url: string }>(`${API}/projects/${project}/experts`, { name, accept_terms: true });
  return { id: made.id, name: made.name, manage: `${pathOf(made.url)}manage/` };
}

/** Documents of «My documents» copied to an expert with their conversion, without converting them again. */
export const copyToExpert = (expert: string, from: string, documents: number[]): Promise<unknown> =>
  postJSON(`${API}/experts/${expert}/documents/copy`, { from, documents });

/** The notebooks of the person in the project that they can still fill, and whether they can create one
 *  (docs/design/notebooks.md, 4). */
export async function notebooksToFill(project: string): Promise<{ experts: ExpertChoice[]; canCreate: boolean }> {
  const found = await getJSON<{ data: { id: string; name: string; url: string; manage: boolean }[]; can_create: boolean }>(
    `${API}/projects/${project}/notebooks`);
  return { experts: found.data.filter((n) => n.manage).map((n) => ({ id: n.id, name: n.name, manage: pathOf(n.url) })),
           canCreate: found.can_create };
}

export async function newNotebook(project: string, name: string): Promise<ExpertChoice> {
  const made = await postJSON<{ id: string; name: string; url: string }>(`${API}/projects/${project}/notebooks`, { name });
  return { id: made.id, name: made.name, manage: pathOf(made.url) };
}

/** The same copy to a notebook, through the routes of any collection: there they are published by themselves. */
export const copyToNotebook = (notebook: string, from: string, documents: number[]): Promise<unknown> =>
  postJSON(`${API}/collections/${notebook}/documents/copy`, { from, documents });

