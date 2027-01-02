// The conversation with a collection: the question goes to `ask` of the API (streamed answer with its
// sources) or to `search` (fragments, without model), under the base of the routes of the collection. The
// server keeps nothing; the history of the conversation travels with each question.
import { useCallback, useRef, useState } from "react";
import { ApiError, pathOf, postJSON, postStream } from "@queve/ui-kit/api";
import type { Message, Source, Step } from "./types";
import { t } from "../texts";

export const OFFICIAL_NOTE = t("This answer is only a guide; the official text of the regulation prevails.");

let counter = 0;
const newId = () => `m${Date.now().toString(36)}${(counter++).toString(36)}`;

export interface ChatOptions {
  /** The base of the routes of the collection in the API (the expert's, experts/{e}). */
  api: string;
  /** What else the questions and the searches of this kind carry (an expert: experts: "all", to all the
   *  experts of the project that the person can ask at once). */
  extra?: Record<string, unknown>;
  norms: boolean;
  /** The documents searched (the scope of the question, sources/scope.ts), or null for all of them. */
  documents: number[] | null;
  initial?: Message[];
  onChange?: (messages: Message[]) => void;
}

/** The sources of an answer, with the path of their link to the viewer. */
function withPaths(items: Source[]): Source[] {
  return items.map((s) => ({ ...s, url: pathOf(s.url) }));
}

/** The history that goes with a question: the questions and answers that succeeded. */
export function historyOf(messages: Message[]): { role: string; content: string }[] {
  const out: { role: string; content: string }[] = [];
  for (let i = 0; i < messages.length - 1; i++) {
    const question = messages[i];
    const answer = messages[i + 1];
    if (question.role === "user" && question.kind === "ask" && answer.role === "assistant" && answer.status === "done" && answer.text) {
      out.push({ role: "user", content: question.text }, { role: "assistant", content: answer.text });
    }
  }
  return out;
}

/** The numbers of the fragments that an answer cites: [1], [2, 3]. */
export function citedNumbers(text: string): Set<number> {
  const found = new Set<number>();
  for (const match of text.matchAll(/\[(\d+(?:\s*,\s*\d+)*)\]/g)) {
    match[1].split(/\s*,\s*/).forEach((n) => found.add(Number(n)));
  }
  return found;
}

/** The sources that go under an answer: those it cites, or all if it cites none. */
export function shownSources(message: Message): Source[] {
  const withLink = message.sources.filter((s) => s.url);
  if (message.kind === "search" || message.found === false) return withLink;
  const cited = citedNumbers(message.text);
  const shown = withLink.filter((s) => cited.has(s.n));
  return shown.length ? shown : withLink;
}

const NOTHING = {};

export function useChat({ api, extra = NOTHING, norms, documents, initial = [], onChange }: ChatOptions) {
  const [messages, setMessages] = useState<Message[]>(initial);
  const [busy, setBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const latest = useRef(messages);

  const update = useCallback(
    (change: (current: Message[]) => Message[]) => {
      setMessages((current) => {
        const next = change(current);
        latest.current = next;
        onChange?.(next);
        return next;
      });
    },
    [onChange],
  );

  const patch = useCallback(
    (id: string, fields: Partial<Message>) => update((current) => current.map((m) => (m.id === id ? { ...m, ...fields } : m))),
    [update],
  );

  const ask = useCallback(
    async (question: string) => {
      const history = historyOf(latest.current);
      const answerId = newId();
      update((current) => [
        ...current,
        { id: newId(), role: "user", kind: "ask", text: question, sources: [], status: "done" },
        { id: answerId, role: "assistant", kind: "ask", text: "", sources: [], status: "pending" },
      ]);
      setBusy(true);
      const controller = new AbortController();
      abort.current = controller;
      let text = "";
      let sources: Source[] = [];
      let steps: Step[] = [];
      let thinking = "";
      const notices: string[] = [];
      let failed = false;
      try {
        await postStream(
          `${api}/ask`,
          { question, history, documents, stream: true, ...extra },
          (event) => {
            if (event.type === "sources") {
              sources = withPaths(event.sources as Source[]);
              patch(answerId, { sources });
            } else if (event.type === "delta") {
              text += String(event.text ?? "");
              patch(answerId, { text, status: "streaming" });
            } else if (event.type === "step") {
              const step = event as unknown as Step;
              steps = steps.some((s) => s.id === step.id) ? steps.map((s) => (s.id === step.id ? { ...s, ...step } : s)) : [...steps, step];
              patch(answerId, { steps });
            } else if (event.type === "thinking") {
              if (event.text) thinking += String(event.text);
              patch(answerId, { thinking, ...(event.status ? { thinkingActive: event.status === "running" } : {}) });
            } else if (event.type === "notice") {
              notices.push(String(event.message ?? ""));
              patch(answerId, { notices: [...notices] });
            } else if (event.type === "error") {
              failed = true;
              patch(answerId, { status: "error", error: String(event.message ?? t("It could not answer.")) });
            } else if (event.type === "done") {
              patch(answerId, { found: Boolean(event.found) });
            }
          },
          controller.signal,
        );
        if (!failed) {
          if (norms && text && !text.includes("prevalece el texto oficial")) text += `\n\n*${OFFICIAL_NOTE}*`;
          patch(answerId, { text, status: "done" });
        }
      } catch (error) {
        if ((error as Error).name === "AbortError") {
          patch(answerId, { status: text ? "done" : "error", error: text ? undefined : t("Answer stopped.") });
        } else {
          patch(answerId, { status: "error", error: error instanceof ApiError ? error.message : t("It could not ask now.") });
        }
      } finally {
        setBusy(false);
        abort.current = null;
      }
    },
    [api, extra, norms, documents, patch, update],
  );

  const search = useCallback(
    async (query: string) => {
      const answerId = newId();
      update((current) => [
        ...current,
        { id: newId(), role: "user", kind: "search", text: query, sources: [], status: "done" },
        { id: answerId, role: "assistant", kind: "search", text: "", sources: [], status: "pending" },
      ]);
      setBusy(true);
      try {
        const data = await postJSON<{ results: Source[] }>(`${api}/search`, { query, documents, ...extra });
        const results = withPaths(data.results);
        patch(answerId, { sources: results, status: "done", found: results.length > 0 });
      } catch (error) {
        patch(answerId, { status: "error", error: error instanceof ApiError ? error.message : t("It could not search now.") });
      } finally {
        setBusy(false);
      }
    },
    [api, extra, documents, patch, update],
  );

  const stop = useCallback(() => abort.current?.abort(), []);
  const reset = useCallback((next: Message[] = []) => {
    abort.current?.abort();
    latest.current = next;
    setMessages(next);
  }, []);

  return { messages, busy, ask, search, stop, reset };
}
