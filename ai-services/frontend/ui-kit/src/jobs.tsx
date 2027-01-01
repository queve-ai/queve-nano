// What the pages that order jobs share (those of media and that of the Batch API; docs/design/custom-services.md,
// 4.13.4): the header with its icon, what a job would cost and when it would end (GET jobs/estimate), the zone to drop
// the file, the timeline of a job and the notice of what was ordered. With the HTML and the classes of the portal that
// the page of Django had.
import { useEffect, useState, type ReactNode } from "react";
import { credits, shareOfRemaining } from "./credits";
import type { Client } from "./client";
import { Icon } from "./icons";
import type { Answer } from "./answers";
import { language, t } from "./texts";

export interface Ordered {
  id: string;
  url: string;
  message: string;
}

export type Estimate = Answer<"/jobs/estimate">;

/** The icon of each kind (config/site/icons.svg), as _icon_name.html. */
export const ICONS: Record<string, string> = {
  images: "imagenes", speech: "locucion", transcription: "transcripcion", video: "video", music: "musica", batch: "lotes",
};

/** «~12 credits, 4% of what you have left» (docs/design/custom-services.md, 4.6). */
export function money(value: number, remaining: number | null): string {
  const part = shareOfRemaining(value, remaining);
  return `${value >= 0.005 ? "~" : ""}${credits(value)}${part ? `, ${part}` : ""}`;
}

/** The cost of an estimate, as the pages say it before ordering: «~0.25 credits, 4% of what you have left». */
export function costText({ cost_text: cost, share }: Estimate): string {
  return cost ? `${/^(menos|less) /.test(cost) ? "" : "~"}${t("{0} credits", cost)}${share ? `, ${share}` : ""}` : t("cost depends on the answers");
}

/** What «Generate when possible» would cost and when it would end, asked a moment after the form changes. */
export function useEstimate(api: Client, type: string, query: string | null): Estimate | null {
  const [found, setFound] = useState<Estimate | null>(null);
  useEffect(() => {
    if (query === null) {
      setFound(null);
      return;
    }
    let gone = false;
    const timer = setTimeout(() => {
      api.get<Estimate>(`jobs/estimate?type=${encodeURIComponent(type)}&${query}`)
        .then((e) => !gone && setFound(e)).catch(() => !gone && setFound(null));
    }, 400);
    return () => {
      gone = true;
      clearTimeout(timer);
    };
  }, [api, type, query]);
  return found;
}

/** The zone to drop the file, and the chosen file: its name, its size and, for an audio or a video, its duration. The
 * input stays, invisible, over the zone: a click opens the picker and a file dropped on it is chosen. */
export function DropZone({ file, control, duration }: { file: File | null; control: ReactNode; duration: number | null }) {
  const [over, setOver] = useState(false);
  const size = (bytes: number) => (bytes >= 1048576
    ? `${(bytes / 1048576).toLocaleString(language(), { maximumFractionDigits: 1 })} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`);
  const length = (seconds: number) => {
    const s = Math.round(seconds), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? `${h} h ${m} min` : m ? `${m} min` : `${s} s`;
  };
  return (
    <>
      <div className={`drop${over ? " over" : ""}`} onDragEnter={() => setOver(true)} onDragOver={() => setOver(true)}
        onDragLeave={() => setOver(false)} onDrop={() => setOver(false)}>
        <Icon name="subir" />
        <strong>{t("Drop the file here")}</strong><span>{t("or")} <u>{t("choose it on your computer")}</u></span>
        {control}
      </div>
      <p className="file-chip" hidden={!file} aria-live="polite">
        {file && <><Icon name="fichero" /><span><b>{file.name}</b>
          <small>{duration !== null ? `${length(duration)} · ${size(file.size)}` : size(file.size)}</small></span></>}
      </p>
    </>
  );
}

/** The duration of an audio or a video, read by the browser (null: not one, or it could not). */
export function useDuration(file: File | null): number | null {
  const [seconds, setSeconds] = useState<number | null>(null);
  useEffect(() => {
    setSeconds(null);
    if (!file || !/^(audio|video)\//.test(file.type) || typeof URL.createObjectURL !== "function") return;
    const media = document.createElement(file.type.startsWith("video") ? "video" : "audio");
    media.preload = "metadata";
    const url = URL.createObjectURL(file);
    media.onloadedmetadata = () => {
      if (Number.isFinite(media.duration)) setSeconds(media.duration);
      URL.revokeObjectURL(url);
    };
    media.src = url;
  }, [file]);
  return seconds;
}

/** The timeline of a deferred job, beside the form, whose button is `button`. */
export function Timeline({ button = t("Generate when possible"), notices = true }: { button?: string; notices?: boolean }) {
  return (
    <aside className="panel">
      <h3 className="panel-title"><Icon name="diferido" />{t("How a job goes")}</h3>
      <ol className="timeline">
        <li className="done"><b>{t("You order it")}</b><span>{t("With «{0}». You can close the page.", button)}</span></li>
        <li><b>{t("It waits its turn")}</b><span>{notices ? t("It is done when the service has free capacity, often at night.")
          : t("It is done when the service has free capacity.")}</span></li>
        {notices ? <li><b>{t("We tell you")}</b><span>{t("When it ends; you have it in «Jobs» for 7 days.")}</span></li>
          : <li><b>{t("You collect it")}</b><span>{t("In «Jobs», when it ends.")}</span></li>}
      </ol>
    </aside>
  );
}

/** The header of the page of a service: its icon, its title, what it does and, if only deferred, the mark. */
export function Hero({ kind, title, help, onlyLater }: { kind: string; title: string; help: string; onlyLater: boolean }) {
  return (
    <div className="svc-hero">
      <span className="svc-ico xl"><Icon name={ICONS[kind] ?? "proyecto"} /></span>
      <div>
        <h2>{title}</h2>
        <p className="lead">{help}</p>
      </div>
      {onlyLater && <span className="mode later"><Icon name="diferido" />{t("When possible")}</span>}
    </div>
  );
}

/** What is ordered: its message and the link to the job. */
export function OrderedNotice({ ordered }: { ordered: Ordered }) {
  return (
    <ul className="messages" role="status">
      <li className="success">{ordered.message} <a href={ordered.url}>{t("See the job")}</a></li>
    </ul>
  );
}

