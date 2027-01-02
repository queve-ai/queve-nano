// The conversations kept in the server (the notebooks, docs/design/notebooks.md, 4): the same interface as the
// browser (store.ts), on the routes of the conversations of the collection in the API (`api`: notebooks/{n}). They
// open the same in any device. The app chooses the key of each one, as in the browser.
import { ApiError, getJSON, postJSON } from "@queve/ui-kit/api";
import type { Message } from "../chat/types";
import type { Schemas } from "../schemas";
import type { Conversation, ConversationStore } from "./store";

type RawConversation = Schemas["Conversation"];

function of(collection: string, raw: RawConversation): Conversation {
  return { id: raw.id, assistant: collection, title: raw.title, createdAt: Date.parse(raw.created_at),
           updatedAt: Date.parse(raw.updated_at), messages: (raw.messages ?? []) as Message[] };
}

/** The conversations of a collection in the server; `collection`, its identifier. */
export function serverStore(api: string, collection: string): ConversationStore {
  const base = `${api}/conversations`;
  return {
    available: async () => true,
    list: async () => (await getJSON<{ data: RawConversation[] }>(base)).data.map((c) => of(collection, c)),
    get: async (id) => {
      try {
        return of(collection, await getJSON<RawConversation>(`${base}/${encodeURIComponent(id)}`));
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return undefined;
        throw error;
      }
    },
    save: async (conversation) => {
      // Only what is finished: an answer that is still coming is saved when it ends.
      const messages = conversation.messages.filter((m) => m.status !== "pending" && m.status !== "streaming");
      await postJSON(`${base}/${encodeURIComponent(conversation.id)}`, { title: conversation.title, messages }, "PUT");
    },
    remove: async (id) => {
      await postJSON(`${base}/${encodeURIComponent(id)}`, undefined, "DELETE");
    },
    clear: async () => {
      await postJSON(base, undefined, "DELETE");
    },
  };
}
