// Where the conversations of a collection are kept (docs/design/documents.md, 3.7): the root of each kind
// chooses its store. The notebooks and the experts keep them in the server (server.ts), and a public expert, for who is not in its
// project, in the browser (browser.ts; docs/design/notebooks.md, 4).
import type { Message } from "../chat/types";
import { language, t } from "../texts";

export interface Conversation {
  id: string;
  /** Its collection (the name of the field in the browser since the first conversations, kept for them). */
  assistant: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  messages: Message[];
}

/** The conversations of one collection. */
export interface ConversationStore {
  /** Whether it keeps anything: without IndexedDB (private browsing), the chat works without history. */
  available(): Promise<boolean>;
  /** The newest first. */
  list(): Promise<Conversation[]>;
  get(id: string): Promise<Conversation | undefined>;
  save(conversation: Conversation): Promise<void>;
  remove(id: string): Promise<void>;
  clear(): Promise<void>;
}

export function titleOf(messages: Message[]): string {
  const first = messages.find((m) => m.role === "user")?.text.trim() ?? "";
  return first.length > 60 ? `${first.slice(0, 57)}…` : first || t("Conversation");
}

const DAY = 24 * 60 * 60 * 1000;

/** The groups of the side bar, as in LibreChat: Today, Yesterday, Last 7 days, Last 30 days, and
 *  then by month. */
export function groups(conversations: Conversation[], now = Date.now()): { label: string; items: Conversation[] }[] {
  const start = new Date(now);
  start.setHours(0, 0, 0, 0);
  const today = start.getTime();
  const out = new Map<string, Conversation[]>();
  for (const conversation of conversations) {
    const at = conversation.updatedAt;
    const label =
      at >= today ? t("Today")
      : at >= today - DAY ? t("Yesterday")
      : at >= today - 7 * DAY ? t("Last 7 days")
      : at >= today - 30 * DAY ? t("Last 30 days")
      : new Date(at).toLocaleDateString(language(), { month: "long", year: "numeric" });
    out.set(label, [...(out.get(label) ?? []), conversation]);
  }
  return [...out.entries()].map(([label, items]) => ({ label, items }));
}

export function newId(): string {
  return `c${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
}
