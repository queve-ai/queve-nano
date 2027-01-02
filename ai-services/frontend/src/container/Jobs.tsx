// What a person has ordered in the queue of the container (docs/design/platform-adapter.md, 9), in one of their projects: the list, and
// the page of each job, where the services take whoever ordered it (`url` of the job): how it goes, its result and how to cancel
// it. What it asks: platform-adapter/container/services_container/jobs/views.py.
import { useCallback, useEffect, useState } from "react";
import { getJSON, postJSON } from "@queve/ui-kit/api";
import { Icon } from "@queve/ui-kit/icons";
import { useLoad } from "@queve/ui-kit/load";
import { errorText } from "@queve/ui-kit/portal";
import { language } from "@queve/ui-kit/texts";
import { texts } from "./texts";

interface Job {
  id: string; title: string; status: string; status_label: string; type_label: string; url: string; error: string | null;
  created_at: number; finished_at: number | null; expires_at: number | null; results: string[]; result_labels: Record<string, string>;
  progress: { percent: number }; links: { result: string };
  /** What its service says of how it came out; only in the page of the job. */
  notice?: string;
  /** How many images it made: each one has its address, though its result is a ZIP. */
  images?: number;
  /** It ended for something that is not its own, and can go on from where it was. */
  goes_on?: boolean;
  /** Of another person of the team, whose name it is: it is seen and saved, not changed. */
  theirs?: boolean;
  by?: string;
  /** Why it does not go on, if no machine has its model now. */
  waiting?: string;
}

const EVERY = 3000;
const isActive = (job: Job) => !["completed", "failed", "cancelled", "expired"].includes(job.status);
const when = (seconds: number) => new Date(seconds * 1000).toLocaleString(language(), { dateStyle: "long", timeStyle: "short" });

const PLAYED = { video: ["mp4"], audio: ["mp3", "opus", "wav", "flac"], image: ["png", "jpg", "webp"] };

/** All the images that a job made, each one to be saved alone. Those out of sight are not asked yet. */
function Images({ job, count }: { job: Job; count: number }) {
  return (
    <ul className="job-images">
      {Array.from({ length: count }, (_, i) => i + 1).map((n) => {
        const address = `/frame/jobs/${encodeURIComponent(job.id)}/images/${n}`;
        return (
          <li key={n}>
            <img src={address} alt={texts.jobs.image(n, count)} loading="lazy" />
            <a href={address} download aria-label={texts.jobs.saveImage(n)}><Icon name="descargar" />{texts.jobs.save}</a>
          </li>
        );
      })}
    </ul>
  );
}

/** What a job made, if a browser shows it: a video with its poster, a sound or an image. */
function Preview({ job }: { job: Job }) {
  const made = (formats: string[]) => job.results.find((format) => formats.includes(format));
  const address = (format: string) => `${job.links.result}&format=${encodeURIComponent(format)}`;
  if ((job.images ?? 0) > 1) return <Images job={job} count={job.images!} />;
  const [video, audio, image] = [made(PLAYED.video), made(PLAYED.audio), made(PLAYED.image)];
  if (video) return <video className="job-preview" controls preload="none" src={address(video)} poster={image && address(image)} aria-label={job.title} />;
  if (audio) return <audio className="job-preview" controls preload="none" src={address(audio)} aria-label={job.title} />;
  return image ? <img className="job-preview" src={address(image)} alt={job.title} /> : null;
}

/** Asks again now and then while something is going on, and only with the page in sight. */
function useWhile(active: boolean, ask: () => Promise<void>) {
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => {
      if (!document.hidden) ask().catch(() => undefined);      // the next time
    }, EVERY);
    return () => window.clearInterval(timer);
  }, [active, ask]);
}

const Failed = ({ text, again }: { text: string; again: () => void }) => (
  <><p className="error" role="alert">{text}</p><button type="button" onClick={again}>{texts.retry}</button></>
);

interface Page { jobs: Job[]; has_more: boolean; team: boolean }

/** A list of jobs, the newest first. `team`: those of the others, only for the owners and the editors of a shared project. */
function List({ project, team = false }: { project: string; team?: boolean }) {
  const address = `/frame/jobs?project=${encodeURIComponent(project)}${team ? "&team=1" : ""}`;
  const { data, failed, reload, refresh } = useLoad(() => getJSON<Page>(address), address);
  const [older, setOlder] = useState<Page>();
  const [problem, setProblem] = useState("");
  useWhile(!!data?.jobs.some(isActive), refresh);
  const jobs = data ? [...data.jobs, ...(older?.jobs ?? []).filter((job) => !data.jobs.some((j) => j.id === job.id))] : [];
  async function more() {
    try {
      const found = await getJSON<Page>(`${address}&after=${jobs[jobs.length - 1].id}`);
      setOlder({ ...found, jobs: [...(older?.jobs ?? []), ...found.jobs] });
      setProblem("");
    } catch (cause) {
      setProblem(errorText(cause));
    }
  }
  if (team && !data?.team) return null;
  return (
    <>
      {team && <><h2>{texts.jobs.team}</h2><p className="muted">{texts.jobs.teamLead}</p></>}
      {!data ? failed ? <Failed text={failed} again={reload} /> : <p className="muted">{texts.loading}</p>
        : jobs.length === 0 ? <p>{team ? texts.jobs.teamNone : texts.jobs.none}</p> : (
          <ul className="service-buttons">
            {jobs.map((job) => (
              <li key={job.id}>
                <a className="service-button" href={job.url}>
                  <strong>{job.title}</strong>
                  <span className="tile-text">{job.type_label}. {job.by && <>{job.by}. </>}{when(job.created_at)}</span>
                  <span className="tile-note">{job.status_label}{isActive(job) && <> · {texts.jobs.percent(job.progress.percent)}</>}</span>
                  {job.waiting && <span className="tile-text">{job.waiting}</span>}
                </a>
              </li>
            ))}
          </ul>
        )}
      {problem && <p className="error" role="alert">{problem}</p>}
      {(older ?? data)?.has_more && <p><button type="button" onClick={() => void more()}>{texts.jobs.more}</button></p>}
    </>
  );
}

export function JobsPage({ project, manages = false }: { project: string; manages?: boolean }) {
  return (
    <>
      <h1>{texts.jobs.title}</h1>
      <p className="lead">{texts.jobs.lead}</p>
      <List project={project} />
      {manages && <List project={project} team />}
    </>
  );
}

/** `leave`: goes to another page of the frame, when the job is no longer there. */
export function JobPage({ id, project, named, leave }: {
  id: string; project: string; named: (title: string) => void; leave: (address: string) => void;
}) {
  const { data: job, failed, reload, refresh, setData } = useLoad(() => getJSON<Job>(`/frame/jobs/${encodeURIComponent(id)}`), id);
  const [said, setSaid] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  useWhile(!!job && isActive(job), refresh);
  const title = job?.title ?? "";
  useEffect(() => {
    named(title);
    return () => named("");
  }, [title, named]);
  const change = useCallback(async (what: "cancel" | "go-on") => {
    setBusy(true);
    try {
      const found = await postJSON<Job>(`/frame/jobs/${encodeURIComponent(id)}/${what}`, {});
      setData(found);
      setSaid(what === "go-on" ? texts.jobs.goingOn : found.status === "cancelled" ? texts.jobs.cancelled : "");
      setProblem("");
    } catch (cause) {
      setProblem(errorText(cause));
    } finally {
      setBusy(false);
    }
  }, [id, setData]);
  async function remove() {
    if (!window.confirm(texts.jobs.deleteAsk)) return;
    setBusy(true);
    try {
      await postJSON(`/frame/jobs/${encodeURIComponent(id)}/delete`, {});
      leave(`/p/${project}/jobs/`);
    } catch (cause) {
      setProblem(errorText(cause));
      setBusy(false);
    }
  }
  return (
    <>
      <nav className="crumbs" aria-label={texts.here}><a href={`/p/${project}/jobs/`}><Icon name="atras" />{texts.jobs.title}</a></nav>
      {!job ? failed ? <Failed text={failed} again={reload} /> : <p className="muted">{texts.loading}</p> : <>
        <h1>{job.title}</h1>
        {said && <ul className="messages" role="status"><li className="success">{said}</li></ul>}
        <dl className="panel facts">
          <dt>{texts.jobs.type}</dt><dd>{job.type_label}</dd>
          <dt>{texts.jobs.status}</dt><dd aria-live="polite"><span className="badge">{job.status_label}</span>{job.error && <> · {job.error}</>}</dd>
          {isActive(job) && <><dt>{texts.jobs.progress}</dt><dd>{texts.jobs.percent(job.progress.percent)}</dd></>}
          {job.by && <><dt>{texts.jobs.by}</dt><dd>{job.by}</dd></>}
          <dt>{texts.jobs.ordered}</dt><dd>{when(job.created_at)}</dd>
          {job.finished_at && <><dt>{texts.jobs.finished}</dt><dd>{when(job.finished_at)}</dd></>}
        </dl>
        {job.waiting && <p className="note" role="note"><Icon name="info" /><span>{job.waiting}</span></p>}
        {job.status === "expired" && <p>{texts.jobs.expired}</p>}
        {job.results.length > 0 && <>
          <h2>{texts.jobs.result}</h2>
          {job.notice && <p className="note" role="note"><Icon name="info" /><span>{job.notice}</span></p>}
          <Preview job={job} />
          {job.expires_at && <p>{texts.jobs.until(when(job.expires_at))}</p>}
          <p>{job.results.map((format, n) => (
            <span key={format}><a className={`button${n ? " secondary" : ""}`} href={`${job.links.result}&format=${encodeURIComponent(format)}`}
              download>{job.result_labels[format] ?? format.toUpperCase()}</a> </span>
          ))}</p>
        </>}
        {problem && <p className="error" role="alert">{problem}</p>}
        {job.goes_on && <>
          <p>{texts.jobs.goOnHelp(when(job.expires_at!))}</p>
          <p><button type="button" disabled={busy} onClick={() => void change("go-on")}>{texts.jobs.goOn}</button></p>
        </>}
        {!job.theirs && !isActive(job) && <p><button type="button" className="danger" disabled={busy} onClick={() => void remove()}>{texts.jobs.delete}</button></p>}
        {!job.theirs && isActive(job) && <>
          <p>{texts.jobs.cancelHelp}</p>
          <button type="button" className="danger" disabled={busy} onClick={() => void change("cancel")}>{texts.jobs.cancel}</button>
        </>}
      </>}
    </>
  );
}
