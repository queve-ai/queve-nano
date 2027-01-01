// The images that the person ordered from the page (MediaPage.tsx): many, a batch of /v1/images/generations of the core,
// ordered by the Batch API with their token of context, whose images go in a ZIP made here from its output (their
// b64_json), with an index of the instruction of each one; and those of one instruction, the deferred call of its job
// (docs/design/custom-services.md, 4.13.4).
import { useEffect, useState } from "react";
import { errorText } from "@queve/ui-kit/portal";
import type { Client } from "@queve/ui-kit/client";
import { Icon } from "@queve/ui-kit/icons";
import { language, t } from "./texts";
import { zip } from "./zip";

export interface ImagesBatch {
  endpoint: string;
  model: string;
}

interface Batch {
  id: string;
  endpoint: string;
  status: string;
  created_at: number;
  input_file_id: string | null;
  output_file_id: string | null;
  request_counts: { total: number; completed: number; failed: number };
}

/** A deferred call to a model, as GET jobs gives it. */
interface CallJob {
  id: string;
  title: string;
  status: string;
  status_label: string;
  created_at: number;
  details?: { call?: { path?: string; status?: number | null } };
}

/** What a call to /v1/images/generations answers. */
export interface ImagesAnswer {
  data?: { b64_json?: string }[];
}

interface Line {
  custom_id: string;
  body?: { prompt?: string };
  response?: { status_code: number; body?: ImagesAnswer } | null;
}

const BATCHES = "/api/openai/v1/batches";
/** A text that is said later, with t(). */
const later = (text: string): string => text;
const STATUS: Record<string, string> = {
  validating: later("Queued"), in_progress: later("Running"), finalizing: later("Ending"), completed: later("Done"),
  failed: later("Failed"), cancelling: later("Cancelling"), cancelled: later("Cancelled"), expired: later("Expired"),
};

/** The lines of a batch of images: one per instruction, with its copies (n) and its size, its images in base64, and
 * the visible label if it was asked for. */
export function imageLines(batch: ImagesBatch, prompts: string[], copies: number, size: string,
                           label: { visible_label?: boolean } = {}) {
  return prompts.map((prompt, i) => ({
    custom_id: String(i + 1).padStart(3, "0"), method: "POST", url: batch.endpoint,
    body: { model: batch.model, prompt, n: copies, ...(size ? { size } : {}), response_format: "b64_json", ...label },
  }));
}

const records = (text: string): Line[] => text.split("\n").filter((l) => l.trim()).map((l) => JSON.parse(l) as Line);

export function bytes(b64: string): Uint8Array {
  const raw = atob(b64);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

/** The ZIP of a batch of images: its PNGs (<line>-<copy>.png) and index.json with the instruction of each one. */
export function imagesZip(output: string, input: string): Uint8Array {
  const prompts = new Map(records(input).map((l) => [l.custom_id, l.body?.prompt ?? ""]));
  const files: [string, Uint8Array][] = [];
  const index: { file: string; prompt: string }[] = [];
  for (const line of records(output)) {
    (line.response?.body?.data ?? []).forEach((image, k) => {
      if (!image.b64_json) return;
      const file = `${line.custom_id}-${k + 1}.png`;
      files.push([file, bytes(image.b64_json)]);
      index.push({ file, prompt: prompts.get(line.custom_id) ?? "" });
    });
  }
  files.push(["index.json", new TextEncoder().encode(JSON.stringify(index, null, 2))]);
  return zip(files);
}

function save(data: Uint8Array, name: string, type = "application/zip") {
  const url = URL.createObjectURL(new Blob([data as BlobPart], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** The last images that the person ordered in the project, with what they made once they are done: a batch (`batch`, if
 * this service has them), its ZIP; the call of one instruction to `endpoint`, its PNG, or a ZIP if it made several. */
export function ImageBatches({ api, batch, endpoint, project, refresh }: {
  api: Client; batch: ImagesBatch | null; endpoint: string; project: string; refresh: number;
}) {
  const [batches, setBatches] = useState<Batch[]>([]);
  const [calls, setCalls] = useState<CallJob[]>([]);
  const [failed, setFailed] = useState("");
  const [making, setMaking] = useState("");
  const many = batch !== null;
  useEffect(() => {
    let gone = false;
    if (many) {
      api.get<{ data: Batch[] }>(`${BATCHES}?limit=20`)
        .then((list) => !gone && setBatches(list.data.filter((b) => b.endpoint === endpoint)))
        .catch(() => !gone && setBatches([]));
    }
    api.get<{ data: CallJob[] }>("jobs?type=call&limit=50")
      .then((list) => !gone && setCalls(list.data.filter((j) => j.details?.call?.path === endpoint)))
      .catch(() => !gone && setCalls([]));
    return () => {
      gone = true;
    };
  }, [api, many, endpoint, refresh]);

  async function download(id: string, make: () => Promise<void>) {
    setMaking(id);
    setFailed("");
    try {
      await make();
    } catch (error) {
      setFailed(errorText(error));
    } finally {
      setMaking("");
    }
  }

  async function saveBatch(b: Batch) {
    const output = await api.text(`/api/openai/v1/files/${b.output_file_id}/content`);
    const input = b.input_file_id
      ? await api.text(`/api/openai/v1/files/${b.input_file_id}/content`).catch(() => "") : "";
    save(imagesZip(output, input), t("images-{0}.zip", b.id));
  }

  async function saveCall(job: CallJob) {
    const body = await api.get<ImagesAnswer>(`jobs/${job.id}/response`);
    const made = (body.data ?? []).filter((image) => image.b64_json);
    if (made.length === 1) save(bytes(made[0].b64_json!), t("image-{0}.png", job.id), "image/png");
    else {
      // Without an index: what was asked is not kept.
      save(zip(made.map((image, k) => [`${k + 1}.png`, bytes(image.b64_json!)])), t("images-{0}.zip", job.id));
    }
  }

  const rows = [
    ...batches.map((b) => ({
      id: b.id, at: b.created_at, status: t(STATUS[b.status] ?? b.status),
      what: t("{0} of {1} instructions", b.request_counts.completed, b.request_counts.total),
      ready: b.status === "completed" && b.output_file_id !== null, label: t("Download ZIP"), make: () => saveBatch(b),
    })),
    ...calls.map((j) => ({
      id: j.id, at: j.created_at, status: j.status_label, what: j.title,
      ready: j.status === "completed" && j.details?.call?.status === 200, label: t("Download"), make: () => saveCall(j),
    })),
  ].sort((a, b) => b.at - a.at).slice(0, 20);
  if (!rows.length) return null;
  return (
    <section className="panel" aria-labelledby="image-batches">
      <h3 id="image-batches" className="panel-title"><Icon name="diferido" />{t("Your ordered images")}</h3>
      {failed && <p className="error" role="alert">{failed}</p>}
      <ul className="plain">
        {rows.map((row) => (
          <li key={row.id}>
            <a href={`/p/${project}/jobs/${row.id}`}>{new Date(row.at * 1000).toLocaleString(language())}</a>{" · "}
            {row.status} · {row.what}
            {row.ready && (
              <>{" "}<button type="button" className="button secondary small" disabled={making === row.id}
                onClick={() => void download(row.id, row.make)}><Icon name="descargar" />{row.label}</button></>
            )}
          </li>
        ))}
      </ul>
      <p className="help">{t("They are kept for 7 days: download them before.")}</p>
    </section>
  );
}
