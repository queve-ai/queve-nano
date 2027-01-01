// What a page loads from the API (docs/design/software-architecture.md, 2.9): what came, why it did not, and asking again. An
// answer that arrives when the page has asked for something else, or is gone, is dropped, so that no page has to think of it.
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "./api";
import { errorText } from "./portal";

interface State<T> {
  data: T | null;
  /** Why the last answer did not come; what there was before stays in `data`. */
  error: ApiError | null;
  loading: boolean;
  /** How many answers have come: a key for what starts again with each one (a form with its values). */
  answers: number;
}

export interface Loaded<T> extends State<T> {
  /** The text of the error, for the page ("" without one). */
  failed: string;
  /** Asks again, after a change. */
  reload: () => void;
  /** The same, for who waits for it to say how it went: it fails if the answer does not come, and what there was stays. */
  refresh: () => Promise<void>;
  /** Puts what an order has given back, without asking again. */
  setData: (next: T | null | ((now: T | null) => T | null)) => void;
  /** Says why something else of the page did not come (its next rows). */
  fail: (cause: unknown) => void;
}

const refusal = (cause: unknown) => (cause instanceof ApiError ? cause : new ApiError(errorText(cause), 0));

/** What `load` gives, asked again when `key` changes: all that decides what it asks for goes in it. `load` null, nothing yet.
 * `done`, what else the page does with what comes (not with a refresh). `fresh`, for a page that shows nothing of what was
 * before while it asks for something else. */
export function useLoad<T>(load: (() => Promise<T>) | null, key = "",
                           { done, fresh = false }: { done?: (found: T) => void; fresh?: boolean } = {}): Loaded<T> {
  const waits = load === null;
  const [state, setState] = useState<State<T>>({ data: null, error: null, loading: !waits, answers: 0 });
  const [round, setRound] = useState(0);
  const latest = useRef({ load, done });
  latest.current = { load, done };
  const turn = useRef(0);                 // the last request: only its answer counts

  useEffect(() => {
    const mine = ++turn.current;
    if (waits) return undefined;
    setState((now) => ({ ...now, loading: true, ...(fresh ? { data: null, error: null } : {}) }));
    latest.current.load!().then((data) => {
      if (mine !== turn.current) return;
      setState((now) => ({ data, error: null, loading: false, answers: now.answers + 1 }));
      latest.current.done?.(data);
    }).catch((cause: unknown) => {
      if (mine === turn.current) setState((now) => ({ ...now, error: refusal(cause), loading: false }));
    });
    return () => {
      turn.current += 1;
    };
  }, [key, round, waits, fresh]);

  const reload = useCallback(() => setRound((n) => n + 1), []);
  const refresh = useCallback(async () => {
    const mine = ++turn.current;
    try {
      const data = await latest.current.load!();
      if (mine === turn.current) setState((now) => ({ data, error: null, loading: false, answers: now.answers + 1 }));
    } catch (cause) {
      if (mine === turn.current) setState((now) => ({ ...now, loading: false }));
      throw cause;
    }
  }, []);
  const setData = useCallback<Loaded<T>["setData"]>((next) => setState((now) => (
    { ...now, data: typeof next === "function" ? (next as (now: T | null) => T | null)(now.data) : next })), []);
  const fail = useCallback((cause: unknown) => setState((now) => ({ ...now, error: refusal(cause) })), []);
  return { ...state, failed: state.error?.message ?? "", reload, refresh, setData, fail };
}
