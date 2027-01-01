// What the chat shows: the questions, the answers and the fragments they cite, from the answers of the
// public API (services/documents/api/).
import type { Schemas } from "../schemas";

/** A fragment that an answer cites, or that the search without model finds (service.source). */
export type Source = Omit<Schemas["Source"], "boxes" | "document_id"> & Partial<Pick<Schemas["Source"], "boxes" | "document_id">>;

/** A step of the agent of an expert (documents/agent.py): a call to a tool, or the check of the citations. */
export interface Step {
  id: number;
  tool: string;
  label: string;
  status: "running" | "done";
  summary?: string;
  error?: boolean;
}

export type MessageStatus = "pending" | "streaming" | "done" | "error";

export interface Message {
  id: string;
  role: "user" | "assistant";
  /** "ask": a question to the model; "search": the search without model. */
  kind: "ask" | "search";
  text: string;
  sources: Source[];
  status: MessageStatus;
  /** False when the documents did not have the answer: the closest fragments are shown. */
  found?: boolean;
  error?: string;
  /** What the agent did (its steps), what it reasoned and whether it is reasoning now. */
  steps?: Step[];
  thinking?: string;
  thinkingActive?: boolean;
  /** What the service says of the answer (a citation that is not in the documents). */
  notices?: string[];
}
