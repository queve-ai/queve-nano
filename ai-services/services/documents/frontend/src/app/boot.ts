// The bootstrap JSON that Django writes in the page (services/documents/app.py): every rule is
// computed by the server, and the app only paints it (docs/design/documents.md, 3.4).

export interface Brand {
  name: string;
  logo: string;
  icon: string;
}

export interface ProjectRef {
  /** That of the API and of the token of context (the project of the context of the component). */
  id?: string;
  address: string;
  name: string;
  url: string;
}

export interface Assistant {
  id: string;
  name: string;
  description: string;
  project: ProjectRef;
  template: "study" | "norms";
  norms: boolean;
  hasDocuments: boolean;
  /** It can be asked: about its documents, or only with its instructions. */
  answers: boolean;
  /** In queve, how many other experts of the project the person can ask: with some, the side bar
   *  offers asking all of them at once. Inside another web, 0. */
  otherExperts: number;
  chatOpen: boolean;
  personal: boolean;
  contact: string;
  allowDownload: boolean;
  /** How long a conversation with it is kept without using it. */
  conversationDays: number;
}

/** The kinds of collection, each with its root in the app (App.tsx): the expert, the notebook
 *  (docs/design/notebooks.md) and «My documents» (docs/design/documents-service.md). */
export type CollectionKind = "expert" | "notebook" | "my_documents";

/** What a notebook brings: its route in the API, how many sources it can have, whether the audio overview is
 *  available, whether new sources can be added and whether it is still untitled. */
export interface NotebookBoot {
  api: string;
  sourcesMax: number;
  audio: boolean;
  canAdd: boolean;
  untitled: boolean;
  /** Of the project: all its members use it (docs/design/notebooks.md, 11). */
  shared: boolean;
  /** The person sees its sources and «Studio», or only its chat. */
  studio: boolean;
}

/** The documents of the team of a shared project: their collection in the API and the address of their pages. */
export interface TeamBoot {
  id: string;
  base: string;
}

/** The collection of the page, with its kind. «My documents» says whether its project offers the AI service
 *  «Documents», to order batches there, and where those of the team are, only to an owner or an editor of a shared
 *  project; a notebook, what is its own. */
export type BootCollection = Assistant & { kind: CollectionKind; batches?: boolean; team?: TeamBoot; notebook?: NotebookBoot };

export interface Viewer {
  anonymous: boolean;
  member: boolean;
  manage: boolean;
  staff: boolean;
  restrictedHidden: boolean;
  loginUrl: string;
  name: string;
}

/** The SDK of the errors, only when the portal has its DSN (docs/design/error-monitoring.md, 4.4). */
export type { ErrorsConfig } from "@queve/ui-kit/errors";

export interface Boot {
  /** "page": in queve; "embed": inside an authorised web (no header, no management). */
  mode: "page" | "embed";
  /** Mounted by a shell with a token of context (the minimal shell of the SDK; collections/{c}/app): its routes in
   *  memory, and no CSRF token. */
  shell?: boolean;
  errors?: import("@queve/ui-kit/errors").ErrorsConfig | null;
  /** The visible notices of the known problems (docs/design/error-monitoring.md, 4.10). */
  notices?: string[];
  /** Where to report a problem; null: nowhere (the manager of the incidents is off), and no link is painted. */
  reportUrl?: string | null;
  csrf: string;
  /** The address of the assistant, /p/<project>/experts/<id>/, or of the assistants of a
   *  project, /p/<project>/experts/, in the pages without an assistant. */
  base: string;
  /** The collection of the page, with its kind; null in the pages without one (a new expert). */
  collection?: BootCollection | null;
  /** The same collection, by its name of before: the server sends both while the app moves to the
   *  collection (collectionOf). */
  assistant: Assistant | null;
  project: ProjectRef;
  viewer: Viewer;
  features: Record<string, boolean>;
  /** Whether the platform says what each thing costs (prices@1): queve does. Where it does not, no cost is painted. */
  priced?: boolean;
  chatUrl: string;
  brand: Brand;
  /** What the page is, when the app opens it: the assistant (chat and viewer), a new assistant or
   *  a page of the management. The list of the assistants of a project is a page of the portal. */
  page: "assistant" | "new" | "manage";
  /** Inside another web: the webs that can embed the assistant, the only ones whose messages count. */
  embed?: { origins: string[]; login: boolean; loginUrl: string };
}

/** The collection of the page: `collection` or, from a server that does not send it yet, the assistant,
 *  which is an expert. */
export function collectionOf(boot: Boot): BootCollection | null {
  return boot.collection ?? (boot.assistant ? { ...boot.assistant, kind: "expert" } : null);
}

export function readBoot(doc: Document = document): Boot {
  const node = doc.getElementById("assistant-boot");
  if (!node?.textContent) throw new Error("missing bootstrap data");
  return JSON.parse(node.textContent) as Boot;
}
