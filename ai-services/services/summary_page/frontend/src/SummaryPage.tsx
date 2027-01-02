// The page of «Summarize»: a text, summarised at once (the summary written as the model writes it) or ordered in the
// queue, and the summaries in the queue of the person, with their state. The page decides nothing: what cannot be done
// (a project that does not offer it, a text too long, the quota), the API says it, and the page shows it.
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { offers, type QueveContext } from "@queve/ui-kit/context";
import { credits } from "@queve/ui-kit/credits";
import { ModelChooser, type ModelOption } from "@queve/ui-kit/models";
import { call, JOB_TYPE, models as askModels, streamSummary, type Job } from "./api";
import { t } from "./texts";

const ENDED = ["completed", "failed", "cancelled", "expired"];
const REFRESH_MS = 4000;

type Notice = { kind: "success" | "error"; text: string };

export function SummaryPage({ context }: { context: QueveContext }) {
  const [text, setText] = useState("");
  const [models, setModels] = useState<ModelOption[]>([]);
  const [model, setModel] = useState("");
  const [summary, setSummary] = useState("");
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  // Another platform than queve may not have a queue: then there is only the summary at once, and the page says it.
  const queue = offers(context, "jobs@1");

  // The jobs of its type that the person ordered in this project, the newest first (GET /jobs of queve).
  const loadJobs = useCallback(async () => {
    const answer = await call<{ data: Job[] }>(context, "GET", `/jobs?type=${JOB_TYPE}`);
    if (answer.error === undefined) setJobs(answer.data.data);
    else setNotice({ kind: "error", text: answer.error });
  }, [context]);

  useEffect(() => {
    if (queue) void loadJobs();
  }, [loadJobs, queue]);

  // How each one goes is seen without asking for it: again every few seconds, while one has not ended.
  const pending = jobs?.some((job) => !ENDED.includes(job.status)) ?? false;
  useEffect(() => {
    if (!pending) return;
    const again = setInterval(() => void loadJobs(), REFRESH_MS);
    return () => clearInterval(again);
  }, [loadJobs, pending]);

  // Those that the person may choose. If they cannot be known, the page goes on with the one by default.
  useEffect(() => {
    let left = false;
    void askModels(context).then((found) => {
      if (left) return;
      setModels(found);
      setModel(found.length > 1 ? found[0].name : "");
    });
    return () => { left = true; };
  }, [context]);

  async function summarizeNow(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setSummary("");
    setNotice(null);
    const error = await streamSummary(context, text, model, (piece) => setSummary((before) => before + piece));
    if (error) setNotice({ kind: "error", text: error });
    setBusy(false);
  }

  async function orderInQueue() {
    setBusy(true);
    setNotice(null);
    const answer = await call<Job>(context, "POST", "/jobs", { type: JOB_TYPE, text, ...(model ? { model } : {}) });
    if (answer.error === undefined) {
      setNotice({ kind: "success", text: t("Ordered: «{0}». Below you have how it goes; you can leave while it is done.", answer.data.title) });
      setText("");
      await loadJobs();
    } else {
      setNotice({ kind: "error", text: answer.error });
    }
    setBusy(false);
  }

  return (
    <>
      <h2>{t("Summarize")}</h2>
      <p>{queue ? t("A model summarizes the text that you write: at once or, if it is long, in the queue.")
        : t("A model summarizes at once the text that you write. There is no queue here: long texts cannot be summarized.")}</p>
      {notice && (
        <ul className="messages" role={notice.kind === "success" ? "status" : "alert"}>
          <li className={notice.kind}>{notice.text}</li>
        </ul>
      )}
      <form onSubmit={summarizeNow}>
        <p>
          <label htmlFor="summary-text">{t("Text")}</label>
          <textarea id="summary-text" rows={8} value={text} required onChange={(e) => setText(e.target.value)} />
        </p>
        <ModelChooser id="summary-model" models={models} value={model} onChange={setModel} disabled={busy} />
        <p>
          <button type="submit" disabled={busy}>{t("Summarize now")}</button>
          {queue && <>{" "}<button type="button" disabled={busy || !text.trim()} onClick={orderInQueue}>{t("Order in the queue")}</button></>}
        </p>
      </form>
      {summary && (
        <section aria-label={t("Summary")} aria-live="polite" className="summary-now">
          <h3>{t("Summary")}</h3>
          <p>{summary}</p>
        </section>
      )}
      {queue && <>
        <h3>{t("Your summaries in the queue")}</h3>
        <p><button type="button" onClick={() => void loadJobs()}>{t("Refresh")}</button></p>
        {jobs && (
          <ul className="summary-jobs">
            {jobs.length
              ? jobs.map((job) => (
                <li key={job.id}>
                  {/* The page of the job in queve, where its result is downloaded. */}
                  <a href={job.url} onClick={(e) => { e.preventDefault(); context.navigate(job.url); }}>{job.title}</a>
                  {`: ${job.status_label}`}
                  {job.estimated_cost !== null && ` ${t("(estimated cost: {0})", credits(Number(job.estimated_cost)))}`}
                </li>
              ))
              : <li>{t("You have not ordered any yet.")}</li>}
          </ul>
        )}
      </>}
    </>
  );
}
