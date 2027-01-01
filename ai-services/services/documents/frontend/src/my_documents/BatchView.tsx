// A batch of «Documents» (docs/design/documents-service.md, 4 and 5): its progress, each document with its state,
// its quality, its doubts and what it is about, its ZIP (with what has ended while it goes on) and cancelling it. While
// it goes on, it is asked again every few seconds.
import { useEffect, useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { credits } from "@queve/ui-kit/credits";
import { useApp } from "../app/context";
import { navigate } from "../app/router";
import { useLoad } from "../app/useFetch";
import { Badge, Button, Confirm, Notice, Section } from "../forms/ui";
import { again, againEstimate, batchDetail, cancelBatch, zipUrl, type BatchRow, type MyDocument } from "./api";
import { ToExpert } from "./ToExpert";
import { language, t } from "../texts";

const POLL_MS = 5000;
const STATUS: Record<string, string> = {
  done: t("finished"), converted: t("converted"), failed: t("failed"), skipped: t("not read"), duplicate: t("duplicate"), queued: t("in the queue"),
  not_done: t("not done"),
};
const TONE: Record<string, "neutral" | "ok" | "warn" | "error"> = { done: "ok", converted: "neutral", failed: "error", skipped: "error" };

export function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

export function BatchView({ base, id, documents, onProgress, project, collection }: {
  base: string; id: string; documents: MyDocument[]; onProgress: () => void; project: string; collection: string;
}) {
  const { data, error, reload } = useLoad(() => batchDetail(id), id);
  const [cancelling, setCancelling] = useState(false);
  const [repeating, setRepeating] = useState(false);
  const [toExpert, setToExpert] = useState<"expert" | "notebook" | null>(null);
  const { boot } = useApp();
  const [problem, setProblem] = useState("");
  useEffect(() => {
    if (!data?.active) return;
    const timer = setTimeout(reload, POLL_MS);
    return () => clearTimeout(timer);
  }, [data, reload]);
  // What has ended appears in «My documents» (and in the list of batches) while the batch goes on.
  const progress = data ? `${data.status}-${data.table.filter((row) => row.my_document).length}` : "";
  useEffect(() => {
    if (progress) onProgress();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [progress]);
  if (error) return <Notice tone="error">{error.message}</Notice>;
  if (!data) return <p className="text-text-secondary">{t("Loading…")}</p>;
  const byId = new Map(documents.map((d) => [d.id, d]));
  const counts = data.documents ?? { total: 0, done: 0, doubtful: 0, failed: 0 };
  const kept = data.table.filter((row) => row.my_document && byId.has(row.my_document));
  // Where they are: in those of the team or in «My documents» (never in both, batch/order.py).
  const from = kept.length ? byId.get(kept[0].my_document!)!.collection : collection;
  const order = async (mode: "rebuild" | "repeat", fields: Record<string, string>) => {
    setProblem("");
    try {
      const made = await again(mode, { batch: id, ...fields });
      onProgress();
      navigate(`${base}?lote=${made.id}`);
    } catch (e) {
      setProblem(e instanceof ApiError ? e.message : t("It could not be ordered."));
    }
  };
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-lg font-semibold">{data.title}</h1>
        <Badge tone={data.active ? "neutral" : data.status === "completed" ? "ok" : "warn"}>{data.status_label}</Badge>
      </div>
      <p className="text-sm text-text-secondary">
        {t("{0} of {1} finished", counts.done, counts.total)}{counts.doubtful ? t(", {0} with doubts", counts.doubtful) : ""}
        {counts.failed ? t(", {0} not read", counts.failed) : ""}
        {data.active && data.estimated_end ? t(" · expected end: {0}", new Date(data.estimated_end).toLocaleString(language())) : ""}
        {boot.priced === false ? "" : t(" · cost: {0}", credits(data.cost))}
      </p>
      {data.active ? (
        <div className="h-2 overflow-hidden rounded-full bg-surface-tertiary" role="progressbar" aria-label={t("Progress of the batch")}
             aria-valuemin={0} aria-valuemax={100} aria-valuenow={data.percent}>
          <div className="h-full bg-[var(--accent)]" style={{ width: `${data.percent}%` }} />
        </div>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {data.zip || (data.active && counts.done > 0) ? (
          <a href={zipUrl(data)} className="rounded-full border border-border-medium px-3 py-1.5 text-sm hover:bg-surface-hover">
            {data.active ? t("Download what is finished (ZIP)") : t("Download the ZIP")}
          </a>
        ) : null}
        {data.active ? <Button kind="danger" onClick={() => setCancelling(true)}>{t("Cancel the batch")}</Button> : null}
        {!data.active && kept.length && !data.followup_of ? (
          <>
            <Button onClick={() => void order("rebuild", {})}>{t("Download with the corrections")}</Button>
            <Button onClick={() => setRepeating(true)}>{t("Repeat…")}</Button>
            <Button onClick={() => setToExpert("expert")}>{t("Create an expert…")}</Button>
            {boot.features.notebooks ? <Button onClick={() => setToExpert("notebook")}>{t("Create a notebook…")}</Button> : null}
          </>
        ) : null}
        <a href={data.page} className="rounded-full px-3 py-1.5 text-sm underline">{t("See in «Jobs»")}</a>
      </div>
      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {data.followup_of ? (
        <Notice tone="info">{t("The DOIs of the references of")} <a className="underline" href={`${base}?lote=${data.followup_of}`}
          onClick={(e) => { e.preventDefault(); navigate(`${base}?lote=${data.followup_of}`); }}>{t("another batch")}</a>{t(": its ZIP brings the completed bibliographies, which replace the ones of that batch.")}</Notice>
      ) : data.followup ? (
        <Notice tone="info">{t("The DOIs of the references come in")} <a className="underline" href={`${base}?lote=${data.followup}`}
          onClick={(e) => { e.preventDefault(); navigate(`${base}?lote=${data.followup}`); }}>{t("another batch")}</a>{t(", with its own notice.")}</Notice>
      ) : null}
      <Section title={t("Documents")}>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-text-secondary">
              <tr><th className="py-1">{t("File")}</th><th className="py-1">{t("State")}</th><th className="py-1">{t("Quality")}</th><th className="py-1">{t("Doubts")}</th><th className="py-1">{t("What it is about")}</th></tr>
            </thead>
            <tbody>
              {data.table.map((row) => {
                const mine = row.my_document ? byId.get(row.my_document) : undefined;
                return (
                  <tr key={row.n} className="border-t border-border-light align-top">
                    <td className="py-1.5">
                      {mine ? (
                        <a href={mine.url} onClick={(e) => { e.preventDefault(); navigate(mine.url); }} className="font-medium hover:underline">{row.title || row.file}</a>
                      ) : <span className="font-medium">{row.title || row.file}</span>}
                      <div className="text-xs text-text-tertiary">{row.file}{row.reused ? t(" · it was already converted") : ""}</div>
                    </td>
                    <td className="py-1.5"><Badge tone={TONE[row.status] ?? "neutral"}>{STATUS[row.status] ?? row.status}</Badge>
                      {row.reason ? <div className="text-xs text-text-destructive">{row.reason}</div> : null}</td>
                    <td className="py-1.5">{row.quality ?? ""}</td>
                    <td className="py-1.5">{row.doubts || ""}</td>
                    <td className="py-1.5 text-text-secondary">{row.about ?? ""}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Section>
      {toExpert ? (
        <ToExpert kind={toExpert} project={project} from={from} documents={kept.map((row) => row.my_document!)}
                  onClose={() => setToExpert(null)} />
      ) : null}
      {repeating ? (
        <Repeat base={base} rows={kept} team={Boolean(data.team)} onCancel={() => setRepeating(false)}
                onOrder={(fields) => { setRepeating(false); void order("repeat", fields); }} />
      ) : null}
      <Confirm open={cancelling} title={t("Cancel the batch?")} action={t("Cancel the batch")} kind="danger" onCancel={() => setCancelling(false)}
               onConfirm={async () => {
                 setCancelling(false);
                 try {
                   await cancelBatch(id);
                   reload();
                 } catch (e) {
                   setProblem(e instanceof ApiError ? e.message : t("It could not be cancelled."));
                 }
               }}>
        {data.team ? t("What has not started will not be done. The finished documents stay in those of the team, and are charged.")
          : t("What has not started will not be done. The finished documents stay in «My documents», and are charged.")}
      </Confirm>
    </div>
  );
}

/** «Repeat»: some documents of the batch converted again with another reading, as a new version of each; first
 * those with doubts. Its cost before ordering it. */
function Repeat({ base, rows, team, onOrder, onCancel }: {
  base: string; rows: BatchRow[]; team: boolean; onOrder: (fields: Record<string, string>) => void; onCancel: () => void;
}) {
  const [chosen, setChosen] = useState<Set<number>>(() => {
    const doubtful = rows.filter((r) => r.doubts).map((r) => r.my_document!);
    return new Set(doubtful.length ? doubtful : rows.map((r) => r.my_document!));
  });
  const [reading, setReading] = useState<"full" | "fast">("full");
  const priced = useApp().boot.priced !== false;
  const [cost, setCost] = useState<number | null>(null);
  const fields = { documents: [...chosen].join(","), reading };
  useEffect(() => {
    let live = true;
    setCost(null);
    if (chosen.size && priced) {
      againEstimate("repeat", fields).then((found) => live && setCost(found.estimated_cost)).catch(() => undefined);
    }
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [base, fields.documents, reading]);
  return (
    <Confirm open title={t("Repeat some documents")} action={t("Repeat")} onCancel={onCancel} busy={!chosen.size}
             onConfirm={() => onOrder(fields)}>
      <p>{team ? t("They are converted again with another reading, and the new result replaces, for the whole team, what is there now.")
        : t("They are converted again with another reading, and the new result replaces what is in «My documents».")}</p>
      <ul className="mt-2 flex max-h-48 flex-col gap-1 overflow-y-auto">
        {rows.map((row) => (
          <li key={row.n}>
            <label className="flex items-center gap-1.5 text-text-primary">
              <input type="checkbox" checked={chosen.has(row.my_document!)} className="accent-[var(--accent)]"
                     onChange={(e) => setChosen((current) => {
                       const next = new Set(current);
                       if (e.target.checked) next.add(row.my_document!); else next.delete(row.my_document!);
                       return next;
                     })} />
              {row.title || row.file}{row.doubts ? ` (${plural(row.doubts, t("doubt"), t("doubts"))})` : ""}
            </label>
          </li>
        ))}
      </ul>
      <fieldset className="mt-3 flex gap-4 text-text-primary"><legend className="sr-only">{t("Reading")}</legend>
        <label className="flex items-center gap-1.5"><input type="radio" name="repeat-reading" checked={reading === "full"}
          onChange={() => setReading("full")} className="accent-[var(--accent)]" />{t("Full reading")}</label>
        <label className="flex items-center gap-1.5"><input type="radio" name="repeat-reading" checked={reading === "fast"}
          onChange={() => setReading("fast")} className="accent-[var(--accent)]" />{t("Quick reading")}</label>
      </fieldset>
      {priced ? <p className="mt-2">{cost === null ? t("Working out the cost…") : t("Estimated cost: {0}", credits(cost))}</p> : null}
    </Confirm>
  );
}
