// The conversations kept only in this browser (IndexedDB), by collection: those of who uses a
// public expert without being in its project, or inside another web (docs/design/documents.md, 3.7). Inside another web, the browser keeps them apart for that web. Without
// IndexedDB (private browsing), the chat works without history. The database keeps the names of the first
// conversations with the experts, so that they are still found.
import type { Conversation, ConversationStore } from "./store";

const DB = "queve-assistants";
const STORE = "conversations";
let opening: Promise<IDBDatabase | null> | null = null;

function open(): Promise<IDBDatabase | null> {
  opening ??= new Promise((resolve) => {
    try {
      if (typeof indexedDB === "undefined") return resolve(null);
      const request = indexedDB.open(DB, 1);
      request.onupgradeneeded = () => {
        const store = request.result.createObjectStore(STORE, { keyPath: "id" });
        store.createIndex("assistant", "assistant");
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => resolve(null);
      request.onblocked = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
  return opening;
}

/** Forget the connection (the tests open a new database each time). */
export function reset(): void {
  opening = null;
}

export async function available(): Promise<boolean> {
  return (await open()) !== null;
}

function run<T>(mode: IDBTransactionMode, work: (store: IDBObjectStore) => IDBRequest<T> | void): Promise<T | undefined> {
  return open().then(
    (db) =>
      new Promise((resolve) => {
        if (!db) return resolve(undefined);
        const transaction = db.transaction(STORE, mode);
        const request = work(transaction.objectStore(STORE));
        transaction.oncomplete = () => resolve(request ? request.result : undefined);
        transaction.onerror = () => resolve(undefined);
      }),
  );
}

export async function list(collection: string): Promise<Conversation[]> {
  const found = (await run<Conversation[]>("readonly", (store) => store.index("assistant").getAll(collection))) ?? [];
  return found.sort((a, b) => b.updatedAt - a.updatedAt);
}

export async function get(id: string): Promise<Conversation | undefined> {
  return run<Conversation>("readonly", (store) => store.get(id));
}

export async function save(conversation: Conversation): Promise<void> {
  await run("readwrite", (store) => store.put(conversation));
}

export async function remove(id: string): Promise<void> {
  await run("readwrite", (store) => store.delete(id));
}

/** Delete the history of a collection or, without one, of all. */
export async function clear(collection?: string): Promise<void> {
  if (!collection) {
    await run("readwrite", (store) => store.clear());
    return;
  }
  for (const conversation of await list(collection)) await remove(conversation.id);
}

/** The conversations of a collection in this browser. */
export function browserStore(collection: string): ConversationStore {
  return {
    available,
    list: () => list(collection),
    get: async (id) => {
      const found = await get(id);
      return found?.assistant === collection ? found : undefined;
    },
    save: (conversation) => save({ ...conversation, assistant: collection }),
    remove,
    clear: () => clear(collection),
  };
}
