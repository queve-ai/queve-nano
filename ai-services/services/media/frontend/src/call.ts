// One image or a short text of the page of media (MediaPage.tsx): the call of always to its model, with the token of the
// person and `Prefer: respond-async, wait=N` (docs/design/custom-services.md, 2.16). queve answers with what the model
// made if there is room within N seconds and, if not, 202 with the job that will make it, whose answer (GET
// jobs/{id}/response) is the same.
import { useEffect, useRef } from "react";
import { errorText } from "@queve/ui-kit/portal";
import type { Client } from "@queve/ui-kit/client";
import type { Values } from "@queve/ui-kit/fields";
import { bytes, type ImagesAnswer } from "./ImageBatches";
import { t } from "./texts";

export interface ModelCall {
  path: string;
  model: string;
  /** The most that one call takes: images or characters. */
  max: number;
  /** The seconds that the page waits for its answer. */
  wait: number;
}

/** What was made, with its address and, if it is not one of the API, the name with which it is saved. */
export interface Made {
  kind: "image" | "audio";
  url: string;
  name?: string;
}

const EXTENSIONS: Record<string, string> = { "audio/mpeg": "mp3", "audio/ogg": "opus", "audio/opus": "opus",
                                             "audio/wav": "wav", "audio/x-wav": "wav" };
/** The waits between the questions about a job, in milliseconds: soon at first, then slower. */
const FIRST = 2000, LAST = 30000;

export const waitFor = (call: ModelCall) => ({ Prefer: `respond-async, wait=${call.wait}` });

/** The field of queve of the visible label, only if it was asked for (docs/design/content-marking.md, 2.6). */
export const labelOf = (values: Values) => (values.visible_label ? { visible_label: true } : {});

export function bodyOf(kind: string, call: ModelCall, content: string, values: Values): Record<string, unknown> {
  if (kind === "images") {
    return { model: call.model, prompt: content, n: parseInt(String(values.quantity || "1"), 10) || 1,
             ...(values.size ? { size: values.size } : {}), response_format: "b64_json", ...labelOf(values) };
  }
  return { model: call.model, input: content, ...(values.voice ? { voice: values.voice } : {}),
           response_format: values.format || "mp3", ...labelOf(values) };
}

/** What a call made, from its answer: the images of its JSON, or the audio that it is. */
export async function answerOf(kind: string, response: Response): Promise<Made[]> {
  const local = (data: Blob) => URL.createObjectURL(data);
  if (kind === "images") {
    const body = await response.json() as ImagesAnswer;
    const made = (body.data ?? []).filter((image) => image.b64_json).map((image, i) => ({
      kind: "image" as const, name: t("image-{0}.png", i + 1),
      url: local(new Blob([bytes(image.b64_json!) as BlobPart], { type: "image/png" })) }));
    if (!made.length) throw new Error(t("The service did not give back any image."));
    return made;
  }
  const audio = await response.blob();
  return [{ kind: "audio", name: t("speech.{0}", EXTENSIONS[audio.type.split(";")[0]] ?? "mp3"), url: local(audio) }];
}

/** Asks about the job of a call until it ends, while the page is open, and gives what it made, or why it did not. A
 * question that fails is asked again: the job goes on. */
export function usePending(api: Client, kind: string, job: string, done: (made: Made[]) => void,
                           failed: (message: string) => void): void {
  const answer = useRef({ done, failed });
  answer.current = { done, failed };
  useEffect(() => {
    if (!job) return;
    let timer = 0;
    let gone = false;
    let pause = FIRST;
    const ask = async () => {
      let found: { status: string; error: string | null } | null = null;
      try {
        found = await api.get(`jobs/${job}`);
      } catch { /* asked again */ }
      if (gone) return;
      if (found?.status === "completed") {
        try {
          const made = await answerOf(kind, await api.open(`jobs/${job}/response`));
          if (!gone) answer.current.done(made);
        } catch (error) {
          if (!gone) answer.current.failed(errorText(error));
        }
      } else if (found && ["failed", "cancelled", "expired"].includes(found.status)) {
        answer.current.failed(found.status === "cancelled" ? t("The job was cancelled.")
          : found.error ?? t("The job failed."));
      } else {
        timer = window.setTimeout(() => void ask(), pause);
        pause = Math.min(pause * 1.5, LAST);
      }
    };
    timer = window.setTimeout(() => void ask(), pause);
    return () => {
      gone = true;
      window.clearTimeout(timer);
    };
  }, [api, kind, job]);
}
