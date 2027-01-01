// The greetings of the project and, for who may greet, the form. The page decides nothing: what cannot be done, the
// API says it (a project that does not offer the service, a name too long), and the page shows it.
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import type { QueveContext } from "@queve/ui-kit/context";
import { call, type Answer, type Greeting, type Greetings } from "./api";
import { t } from "./texts";

type Notice = { kind: "success" | "error" | "warning"; text: string };

/** What is painted: the last answer of the list and, once, the notice of what was just done. */
interface Shown {
  answer: Answer<Greetings>;
  notice: Notice | null;
  turn: number;
}

export function HelloPage({ context }: { context: QueveContext }) {
  const [shown, setShown] = useState<Shown | null>(null);
  const [busy, setBusy] = useState(false);
  // The last painting asked for: an older answer does not paint over it.
  const asked = useRef(0);

  const load = useCallback(async (notice: Notice | null = null) => {
    const turn = ++asked.current;
    const answer = await call<Greetings>(context, "GET");
    if (turn === asked.current) setShown({ answer, notice, turn });
  }, [context]);

  useEffect(() => {
    void load();
    return () => {
      asked.current += 1;
    };
  }, [load]);

  async function greet(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = new FormData(event.currentTarget).get("name") as string;
    setBusy(true);
    const answer = await call<Greeting>(context, "POST", { name });
    await load(answer.error !== undefined ? { kind: "error", text: answer.error }
      : { kind: "success", text: t("Greeting for «{0}» kept.", answer.data.name) });
    setBusy(false);
  }

  if (!shown) return null;
  const { data, error, code } = shown.answer;
  const notice: Notice | null = error !== undefined
    ? { kind: code === "not_offered" ? "warning" : "error", text: error } : shown.notice;
  return (
    <>
      <h2>{t("Greetings")}</h2>
      <p>{t("A model writes a greeting for whoever you say. It is the service of example of queve.")}</p>
      {notice && (
        <ul className="messages" role={notice.kind === "success" ? "status" : "alert"}>
          <li className={notice.kind}>{notice.text}</li>
        </ul>
      )}
      {data?.can_greet && (
        // A new form on each painting, empty, as after greeting.
        <form key={shown.turn} onSubmit={greet}>
          <p>
            <label htmlFor="hello-name">{t("Whom do I greet?")}</label>{" "}
            <input id="hello-name" name="name" maxLength={data.max_name} required />{" "}
            <button type="submit" disabled={busy}>{t("Greet")}</button>
          </p>
        </form>
      )}
      {data && (
        <ul className="hello-list">
          {data.greetings.length
            ? data.greetings.map((g) => <li key={g.id}><strong>{g.name}</strong>{`: ${g.text}`}</li>)
            : <li>{t("There are no greetings yet.")}</li>}
        </ul>
      )}
    </>
  );
}
