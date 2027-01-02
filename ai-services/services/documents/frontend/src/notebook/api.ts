// The client of a notebook (docs/design/notebooks.md, 7): its own routes in the public API (notebooks/{n}: its
// settings, its notes and its materials; its conversations, in history/server.ts) and those of its sources, under
// the routes of any collection (collections/{c}).
import { API, getJSON, pathOf, postJSON } from "@queve/ui-kit/api";
import type { Source } from "../chat/types";
import type { Field } from "../forms/types";
import type { RawDocuments } from "../sources/api";
import { managedDocuments } from "../sources/manage";
import type { Schemas } from "../schemas";

export const collectionApi = (id: string): string => `${API}/collections/${id}`;

// -- The notebook ----------------------------------------------------------------------------------------------

export type Goal = "default" | "learning" | "custom";
export type Length = "default" | "longer" | "shorter";

export type NotebookSettings = Schemas["NotebookSettings"];

export type SharedView = "notebook" | "chat";

export type Sharing = NonNullable<Schemas["Notebook"]["sharing"]>;

export interface NotebookData {
  id: string;
  name: string;
  /** Personal (only its author) or of the project (all its members), with what they see. */
  scope: "personal" | "project";
  sharing: Sharing | null;
  canShare: boolean;
  /** Generates and deletes its materials and writes the notes of the notebook (otherwise, one's notes are private). */
  edits: boolean;
  /** Generates materials: those of the notebook or, a member who is let, their own, private. */
  canMake: boolean;
  /** Sees its sources, «Studio» and its notes; a member of one shared with «Only the chat», only its chat. */
  studio: boolean;
  sources: number;
  sourcesMax: number;
  hasDocuments: boolean;
  audio: boolean;
  /** Why this installation has no audio overview ("" where it may be offered). */
  audioMissing: string;
  /** How long it may take, where the voice is not made at once ("" where nobody says so). */
  audioWaits: string;
  /** Why its sources, or some, are searched only by words ("" if they are by their meaning too). */
  wordsOnly: string;
  manage: boolean;
  canAdd: boolean;
  overview: Material | null;
  settings: NotebookSettings | null;
  form: Field[];
  maxFileMb: number;
}

type RawNotebook = Schemas["Notebook"];

function notebookOf(raw: RawNotebook): NotebookData {
  return { id: raw.id, name: raw.name, scope: raw.scope, sharing: raw.sharing, canShare: raw.can_share, edits: raw.edits,
           canMake: raw.can_make ?? raw.edits,
           studio: raw.studio, sources: raw.sources, sourcesMax: raw.sources_max, hasDocuments: raw.has_documents,
           audio: raw.audio, audioMissing: raw.audio_missing ?? "", audioWaits: raw.audio_waits ?? "", wordsOnly: raw.words_only ?? "", manage: raw.manage, canAdd: raw.can_add, overview: raw.overview ? materialOf(raw.overview) : null,
           settings: raw.settings ?? null, form: raw.form ?? [], maxFileMb: raw.space?.max_file_mb ?? 50 };
}

export async function notebook(api: string): Promise<NotebookData> {
  return notebookOf(await getJSON<RawNotebook>(`${api}?describe=true`));
}

export async function saveNotebook(api: string, values: Partial<NotebookSettings>): Promise<NotebookData> {
  return notebookOf(await postJSON<RawNotebook>(api, values, "PATCH"));
}

export const deleteNotebook = (api: string, id: string): Promise<unknown> =>
  postJSON(api, undefined, "DELETE", { "Queve-Confirm": id });

/** Shares it with the members of the project, or no longer (which needs `confirm`: the conversations and the private
 *  notes of the others go). */
export const shareNotebook = (api: string, id: string,
                              body: { scope: "personal" | "project"; view: SharedView; download: boolean; materials: boolean },
                              confirm: boolean): Promise<unknown> =>
  postJSON(`${api}/sharing`, body, "PUT", confirm ? { "Queve-Confirm": id } : undefined);

// -- Its sources -----------------------------------------------------------------------------------------------

export interface SourceRow {
  id: number;
  slug: string;
  title: string;
  kind: string;
  url: string;
  /** Ready to ask (published); otherwise converting, indexing or failed. */
  ready: boolean;
  status: string;
  statusLabel: string;
  error: string;
  pdf: string | null;
  api: string;
  /** Its published version (to review its conversion), or 0. */
  version: number;
}

export async function sources(api: string, page: string): Promise<SourceRow[]> {
  const found: RawDocuments = await managedDocuments(api);
  return found.data.map((d) => ({
    id: d.id, slug: d.slug, title: d.title, kind: d.kind ?? d.last?.file.split(".").pop()?.toLowerCase() ?? "",
    url: pathOf(d.url) || `${page}docs/${d.slug}`, ready: d.published, status: d.last?.status ?? (d.published ? "published" : ""),
    statusLabel: d.last?.status_label ?? "", error: d.last?.error ?? "", pdf: d.pdf, api: d.api, version: d.version ?? 0,
  }));
}

export const pasteText = (api: string, title: string, text: string): Promise<unknown> =>
  postJSON(`${api}/documents`, { title, text });

export const importWeb = (api: string, url: string): Promise<unknown> => postJSON(`${api}/documents`, { url });

export const renameSource = (api: string, id: number, title: string): Promise<unknown> =>
  postJSON(`${api}/documents/${id}`, { title }, "PATCH");

export const removeSource = (api: string, id: number): Promise<unknown> => postJSON(`${api}/documents/${id}`, undefined, "DELETE");

// -- Its notes -------------------------------------------------------------------------------------------------

export interface Note {
  id: number;
  title: string;
  text: string;
  sources: Source[];
  origin: "written" | "answer" | "material";
  document: number | null;
  /** Only its author sees it: a note of a member in a notebook of the project. */
  private: boolean;
  /** Whether the person can change it: theirs, or one of the notebook if they write them. */
  editable: boolean;
  updatedAt: string;
}

type RawNote = Schemas["Note"];

const noteOf = (raw: RawNote): Note => ({ id: raw.id, title: raw.title, text: raw.text,
                                          sources: (raw.sources as unknown as Source[]).map((s) => ({ ...s, url: pathOf(s.url) })),
                                          origin: raw.origin, document: raw.document, private: raw.private,
                                          editable: raw.editable, updatedAt: raw.updated_at });

export async function notes(api: string): Promise<Note[]> {
  return (await getJSON<{ data: RawNote[] }>(`${api}/notes`)).data.map(noteOf);
}

export async function createNote(api: string, body: { title: string; text: string; sources?: Source[]; origin?: Note["origin"] }): Promise<Note> {
  return noteOf(await postJSON<RawNote>(`${api}/notes`, body));
}

export async function saveNote(api: string, id: number, body: { title?: string; text?: string }): Promise<Note> {
  return noteOf(await postJSON<RawNote>(`${api}/notes/${id}`, body, "PATCH"));
}

export const deleteNote = (api: string, id: number): Promise<unknown> => postJSON(`${api}/notes/${id}`, undefined, "DELETE");

export const noteToSource = (api: string, id: number): Promise<unknown> => postJSON(`${api}/notes/${id}/source`, undefined);

// -- Its materials ---------------------------------------------------------------------------------------------

export type MaterialKind = "overview" | "study_guide" | "briefing" | "faq" | "timeline" | "mind_map" | "flashcards" | "quiz" | "audio";

export interface MindNode {
  label: string;
  children: MindNode[];
}

export interface MaterialResult {
  title?: string;
  summary?: string;
  questions?: string[] | QuizQuestion[];
  markdown?: string;
  items?: { question: string; answer: string }[];
  events?: { date: string; event: string }[];
  people?: { name: string; role: string }[];
  root?: MindNode;
  cards?: { front: string; back: string }[];
  turns?: { speaker: "A" | "B"; text: string }[];
  seconds?: number;
}

export interface QuizQuestion {
  question: string;
  options: string[];
  answer: number;
  hint: string;
  explanation: string;
}

export interface Material {
  id: number;
  kind: MaterialKind;
  kindLabel: string;
  title: string;
  status: "pending" | "ready" | "failed";
  error: string;
  options: Record<string, unknown>;
  partial: boolean;
  createdAt: string;
  audio: string | null;
  result: MaterialResult | null;
  sources: Source[];
  /** Only its author sees it: a material of a member in a notebook of the project. */
  private: boolean;
  /** Whether the person can delete it. */
  deletable: boolean;
}

type RawMaterial = Schemas["Material"];

export function materialOf(raw: RawMaterial): Material {
  return { id: raw.id, kind: raw.kind, kindLabel: raw.kind_label, title: raw.title, status: raw.status, error: raw.error,
           options: raw.options, partial: raw.partial, createdAt: raw.created_at, audio: raw.audio ? pathOf(raw.audio) : null,
           result: raw.result ?? null, sources: (raw.sources ?? []).map((s) => ({ ...s, url: pathOf(s.url) })),
           private: raw.private ?? false, deletable: raw.deletable ?? false };
}

export interface MaterialKindInfo {
  kind: MaterialKind;
  title: string;
  options: string[];
}

export async function materials(api: string): Promise<{ materials: Material[]; kinds: MaterialKindInfo[] }> {
  const found = await getJSON<{ data: RawMaterial[]; kinds: MaterialKindInfo[] }>(`${api}/materials`);
  return { materials: found.data.map(materialOf), kinds: found.kinds };
}

export async function material(api: string, id: number): Promise<Material> {
  return materialOf(await getJSON<RawMaterial>(`${api}/materials/${id}`));
}

export async function requestMaterial(api: string, kind: MaterialKind, options: Record<string, string>,
                                      documents: number[] | null): Promise<Material> {
  return materialOf(await postJSON<RawMaterial>(`${api}/materials`, { kind, options, documents }));
}

export const deleteMaterial = (api: string, id: number): Promise<unknown> => postJSON(`${api}/materials/${id}`, undefined, "DELETE");

export const materialToSource = (api: string, id: number): Promise<unknown> => postJSON(`${api}/materials/${id}/source`, undefined);
