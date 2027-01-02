// The page of a service of media in a project (docs/design/custom-services.md, 4.13.4): images, speech, transcription,
// video and music, with the form that the API describes (GET media/{kind}; services/media/api.py) and what it would cost
// before sending. Images and speech have one button, «Generate»: one instruction or a short text is a call to its model
// that waits a little for its answer and, if there is no room, is a job whose answer the page shows when it comes
// (call.ts); many images, a batch of the core (ImageBatches.tsx); a longer text, a deferred job. The others, «Generate
// when possible», a deferred job. With the HTML and the classes of the portal that the page of Django had.
// The page of the Batch API (frontend/src/services/batch/) paints with the same pieces of @queve/ui-kit.
import { useEffect, useMemo, useRef, useState } from "react";
import { useLoad } from "@queve/ui-kit/load";
import { ApiError } from "@queve/ui-kit/api";
import { offers, type QueveContext } from "@queve/ui-kit/context";
import { errorText, fieldsOf, FormErrors, Messages, type Message } from "@queve/ui-kit/portal";
import { client, type Client } from "@queve/ui-kit/client";
import { DescribedField, initial, type Described, type Values } from "@queve/ui-kit/fields";
import { Icon } from "@queve/ui-kit/icons";
import { costText, DropZone, Hero, money, OrderedNotice, Timeline, useDuration, useEstimate, type Ordered } from "@queve/ui-kit/jobs";
import { answerOf, bodyOf, labelOf, usePending, waitFor, type Made, type ModelCall } from "./call";
import { ImageBatches, imageLines, type ImagesBatch } from "./ImageBatches";
import { language, t } from "./texts";
import type { AnswerOf } from "@queve/ui-kit/answers";
import type { paths } from "./openapi";

export type MediaInfo = AnswerOf<paths, "/media/{kind}", "get">;

const lines = (value: string) => value.split("\n").filter((l) => l.trim()).length;

/** A text that is said later, with t(). */
const later = (text: string): string => text;
const LANGUAGES: [string, string][] = [["", later("Detect it")], ["es", later("Spanish")], ["en", later("English")]];

/** The language, in buttons that fill the field (the field, for «Other…»). */
function LanguageButtons({ value, onChange, other, setOther }: {
  value: string; onChange: (value: string) => void; other: boolean; setOther: (other: boolean) => void;
}) {
  const known = LANGUAGES.some(([v]) => v === value.trim().toLowerCase());
  const pressed = other || !known ? "*" : value.trim().toLowerCase();
  return (
    <div className="seg" role="group" aria-label={t("Language")}>
      {[...LANGUAGES, ["*", later("Other…")] as [string, string]].map(([v, label]) => (
        <button key={v} type="button" aria-pressed={pressed === v} onClick={() => {
          if (v === "*") {
            if (known) onChange("");
            setOther(true);
          } else {
            onChange(v);
            setOther(false);
          }
        }}>{t(label)}</button>
      ))}
    </div>
  );
}

export function MediaPage({ context, kind }: { context: QueveContext; kind: string }) {
  const api = useMemo(() => client(context), [context]);
  const { data: info, failed } = useLoad(() => api.get<MediaInfo>(`media/${encodeURIComponent(kind)}`), kind, { fresh: true });
  if (failed) return <p className="error" role="alert">{failed}</p>;
  if (!info) return <p className="muted">{t("Loading…")}</p>;
  return <MediaForm key={kind} api={api} info={info} project={context.project.address ?? context.project.id}
    priced={offers(context, "prices@1")} notices={offers(context, "notices@1")} />;
}

/** `priced`: the platform says what each thing costs; `notices`: it tells a person when what they ordered ends. */
function MediaForm({ api, info, project, priced, notices }: {
  api: Client; info: MediaInfo; project: string; priced: boolean; notices: boolean;
}) {
  const { kind } = info;
  const nowOn = info.now !== null;      // images and speech: one button, «Generate»
  const call = info.call ?? null;
  const [values, setValues] = useState<Values>(() => initial(info.fields));
  const [file, setFile] = useState<File | null>(null);
  const [fileText, setFileText] = useState<string | null>(null);
  const [otherLanguage, setOtherLanguage] = useState(false);
  const [errors, setErrors] = useState<Record<string, string[]>>({});
  const [general, setGeneral] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [sending, setSending] = useState(false);
  const [results, setResults] = useState<Made[]>([]);
  /** The job of the images or the audio that is shown (kept 7 days); "" for what is made with mode=now (an hour). */
  const [resultJob, setResultJob] = useState("");
  const [pending, setPending] = useState("");
  const [ordered, setOrdered] = useState<Ordered | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [batches, setBatches] = useState(0);
  const form = useRef<HTMLFormElement>(null);
  const duration = useDuration(file);

  // The text of a file of instructions or of text (images, speech), read here to count it.
  useEffect(() => {
    setFileText(null);
    if (!file || kind === "transcription" || kind === "video" || file.size >= 20 * 1024 * 1024) return;
    let gone = false;
    file.text().then((t) => !gone && setFileText(t)).catch(() => undefined);
    return () => {
      gone = true;
    };
  }, [file, kind]);

  // What it takes: images (instructions × copies), characters, seconds of audio; a video, its options; a music, its
  // seconds.
  const text = String(values.text ?? "");
  const fromFile = fileText !== null;
  let quantity = 0;
  let instructions = 0;
  let query: string | null = null;
  if (kind === "video") {
    query = `quantity=1&model=${encodeURIComponent(String(values.model ?? ""))}`
      + `&narration=${String(values.narration ?? "").trim().length}&music=${values.music ? "1" : "0"}`;
  } else if (kind === "music") {
    quantity = parseInt(String(values.seconds || "0"), 10) || 0;
  } else if (kind === "transcription") {
    quantity = duration !== null ? Math.round(duration) : 0;
  } else if (kind === "images") {
    instructions = lines(fromFile ? fileText! : text);
    quantity = instructions * (fromFile ? 1 : parseInt(String(values.quantity || "1"), 10));
  } else {
    quantity = (fromFile ? fileText! : text).length;
  }
  if (kind !== "video") query = quantity ? `quantity=${quantity}` : null;
  // Many images: the estimate of a batch of so many lines, which take the instructions by the copies.
  const batch = kind === "images" ? info.batch ?? null : null;
  // How it is made: one call to the model, a batch of images, a deferred job of the service or, without deferred jobs, at
  // once by the service; and why it cannot be made, if it cannot.
  const unread = file !== null && !fromFile;      // too large to count it here: queve looks at it
  const several = unread || (kind === "images" ? fromFile || instructions > 1 : quantity > ((call ?? info.now)?.max ?? 0));
  const mode: "call" | "batch" | "later" | "now" = !nowOn ? "later"
    : several && info.later ? (kind === "images" ? "batch" : "later") : call ? "call" : "now";
  let why = mode === "now" ? info.now?.refusal ?? "" : "";
  if (nowOn && several && !info.later) {
    why = kind === "images" ? t("This service makes the images of a single instruction each time.")
      : t("This service makes speech of up to {0} characters.", (call ?? info.now)!.max.toLocaleString(language()));
  }
  if (batch && mode === "batch") query = instructions ? `quantity=${instructions}&model=${encodeURIComponent(batch.model)}&amount=${quantity}` : null;
  if (call && mode === "call") query = quantity ? `quantity=${quantity}&model=${encodeURIComponent(call.model)}` : null;
  const estimate = useEstimate(api, mode === "later" ? info.job_type : mode, mode === "now" || why || !priced ? null : query);
  const nowCost = mode === "now" && quantity && !why && priced ? money(quantity * info.now!.unit_cost, info.remaining) : "";

  // The answer of a call that did not come in time, while the page is open.
  usePending(api, kind, pending, (made) => {
    setResults(made);
    setResultJob(pending);
    setPending("");
    setOrdered(null);
    setBatches((n) => n + 1);
  }, (message) => {
    setPending("");
    setOrdered(null);
    setMessages([{ kind: "error", text: message }]);
  });

  /** One image or a short text: the call to its model, whose answer comes now or, if there is no room, later. */
  async function sendCall(asked: ModelCall) {
    if (fromFile && fileText!.includes("\uFFFD")) {
      setErrors({ file: [t("The file must be text in UTF-8 (.txt or .md).")] });
      return;
    }
    const content = (fromFile ? fileText! : text).trim();
    if (!content) {
      setErrors({ text: [kind === "images" ? t("Write an instruction.") : t("Write a text, or upload a file.")] });
      return;
    }
    const response = await api.call(`/api/openai${asked.path}`, bodyOf(kind, asked, content, values), waitFor(asked));
    if (response.status === 202) {
      const job = await response.json() as Ordered & { priority: string };
      setResults([]);
      setPending(job.id);
      setOrdered({ id: job.id, url: job.url, message: job.priority === "very_low"
        ? t("Ordered with very low priority, because the quota is spent: it is only done when no other job is waiting, so it has no estimated end. It does not spend quota. We will tell you when it ends.")
        : notices ? t("Ordered: there is no room right now. If you leave the page open, you will see it here as soon as it is ready; if not, we will tell you when it ends.")
        : t("Ordered. If you leave the page open, you will see it here as soon as it is ready; if not, you will have it in «Jobs».") });
    } else {
      setResults(await answerOf(kind, response));
      setResultJob(response.headers.get("Queve-Job") ?? "");
      setPending("");
      setOrdered(null);
    }
    setBatches((n) => n + 1);
  }

  /** Many images for later: a batch of the core, with one line per instruction (POST /api/openai/v1/batches). */
  async function sendBatch(found: ImagesBatch) {
    const prompts = (fromFile ? fileText! : text).split("\n").map((l) => l.trim()).filter(Boolean);
    if (!prompts.length) {
      setErrors({ text: [t("Write an instruction, or upload a file with one per line.")] });
      return;
    }
    const copies = fromFile ? 1 : parseInt(String(values.quantity || "1"), 10) || 1;
    const made = await api.send<{ id: string }>("/api/openai/v1/batches", "POST", {
      endpoint: found.endpoint, completion_window: "24h", metadata: { from: "media" },
      requests: imageLines(found, prompts, copies, String(values.size ?? ""), labelOf(values)),
    });
    const total = prompts.length * copies;
    setOrdered({ id: made.id, url: `/p/${project}/jobs/${made.id}`,
                 message: `${total === 1 ? t("Ordered: {0} image in a batch.", total)
                   : t("Ordered: {0} images in a batch.", total)} ${notices
                   ? t("We will tell you when it ends, and you download them in a ZIP here.")
                   : t("When it ends, you download them in a ZIP here.")}` });
    setBatches((n) => n + 1);
  }

  async function send() {
    const data = new FormData();
    data.append("mode", mode === "now" ? "now" : "later");
    Object.entries(values).forEach(([name, value]) => {
      if (typeof value === "boolean") {
        if (value) data.append(name, "on");
      } else data.append(name, value);
    });
    if (file) data.append("file", file);
    setSending(true);
    setErrors({});
    setGeneral([]);
    setBusy(false);
    setMessages([]);
    try {
      if (mode === "call") {
        await sendCall(call!);
      } else if (mode === "now") {
        const made = await api.form<{ results: Made[] }>(`media/${kind}`, data);
        setResults(made.results);
        setResultJob("");
      } else {
        setPending("");
        if (mode === "batch") await sendBatch(batch!);
        else setOrdered(await api.form<Ordered>(`media/${kind}`, data));
        setResults([]);
      }
    } catch (error) {
      if (error instanceof ApiError && error.code === "service_busy") setBusy(true);
      else if (error instanceof ApiError && error.code === "invalid_fields") {
        const found = fieldsOf(error);
        setErrors(found);
        const known = new Set(info.fields.map((f) => f.name));
        setGeneral([...(found.__all__ ?? []), ...Object.entries(found).filter(([n]) => n !== "__all__" && !known.has(n)).flatMap(([, e]) => e)]);
      } else setMessages([{ kind: "error", text: errorText(error) }]);
    } finally {
      setSending(false);
    }
  }

  const timeline = info.later || call !== null;
  const languageHidden = !otherLanguage && LANGUAGES.some(([v]) => v === String(values.language ?? "").trim().toLowerCase());
  const fieldOf = (field: Described) => {
    const props = {
      field, value: values[field.name], errors: errors[field.name],
      onChange: (value: string | boolean) => setValues((v) => ({ ...v, [field.name]: value })),
    };
    if (field.type === "file") {
      return <DescribedField key={field.name} {...props} onFile={setFile}
        around={(control) => <DropZone file={file} control={control} duration={duration} />} />;
    }
    if (field.name === "language") {
      return <DescribedField key={field.name} {...props} hidden={languageHidden}
        before={<LanguageButtons value={String(values.language ?? "")} other={otherLanguage} setOther={setOtherLanguage}
          onChange={(v) => setValues((old) => ({ ...old, language: v }))} />} />;
    }
    return <DescribedField key={field.name} {...props} />;
  };
  return (
    <>
      <Hero kind={kind} title={info.title} help={info.help} onlyLater={info.later && !nowOn} />
      {info.notice && <p className="note" role="note"><Icon name="info" /><span>{info.notice}</span></p>}
      <Messages messages={messages} />
      {ordered && <OrderedNotice ordered={ordered} />}
      {results.length > 0 && (
        <section className="panel results" aria-labelledby="results-title">
          <h3 id="results-title" className="panel-title"><Icon name="listo" />{t("Result")}</h3>
          {results.map((r, i) => (
            <div className="result" key={r.url}>
              {r.kind === "image" ? <img src={r.url} alt={t("Generated image {0}", i + 1)} /> : <audio controls src={r.url} />}
              <p><a className="button secondary small" download={r.name}
                href={r.name ? r.url : `${r.url}${r.url.includes("?") ? "&" : "?"}download=1`}>
                <Icon name="descargar" />{t("Download")}{r.kind === "audio" ? ` ${(r.name ?? ".mp3").split(".").pop()!.toUpperCase()}` : ""}</a></p>
            </div>
          ))}
          {resultJob
            ? <p className="help">{t("It is also in")} <a href={`/p/${project}/jobs/${resultJob}`}>{t("«Jobs»")}</a>{t(", for 7 days.")}</p>
            : <p className="help">{t("It is not kept: download it now. The file is deleted in an hour.")}</p>}
        </section>
      )}
      {busy && <p className="error" role="alert">{t("The service is very busy now. Try again in a while: your text is still in the form.")}</p>}
      <div className={timeline ? "form-grid" : ""}>
        <form ref={form} noValidate id="generate" className="panel form"
          data-type={info.job_type} onSubmit={(e) => e.preventDefault()}>
          <FormErrors errors={general} />
          {info.fields.map(fieldOf)}
          <div className="generate-actions">
            {mode === "now" ? (
              <p><button type="submit" name="mode" value="now" data-now disabled={Boolean(why) || sending} onClick={() => void send()}>
                <Icon name="ahora" />{t("Generate")}</button>{" "}
                <span className="help">{nowCost && <span data-now-cost><span data-value>{nowCost}</span> · </span>}
                  {t("in a few seconds")}{priced && ` · ${t("it counts in your limit of 5 hours")}`}</span></p>
            ) : (
              <>
                <p><button type="submit" name="mode" value={mode} className={nowOn ? undefined : "later"}
                  disabled={Boolean(why) || sending} onClick={() => void send()}>
                  <Icon name={nowOn ? "ahora" : "diferido"} />{nowOn ? t("Generate") : t("Generate when possible")}</button>{" "}
                  <span className="help" id="estimate" aria-live="polite" hidden={!estimate}>
                    {estimate && <><span data-cost>{costText(estimate)}</span> · {mode === "call" ? t("in a few seconds if there is room; if not,") : t("ready")}{" "}
                      <span data-end>{estimate.end}</span></>}
                  </span></p>
                <p className="help" data-notice role="status" hidden={!estimate?.notice}>{estimate?.notice}</p>
                {nowOn && <p className="help">{sending && mode === "call" ? t("Waiting for room…")
                  : priced ? t("It does not count in your limit of 5 hours.") : ""}</p>}
              </>
            )}
            {info.waits && (mode === "batch" || mode === "later")
              && <p className="note" role="note" data-waits><Icon name="info" /><span>{info.waits}</span></p>}
            <p className="help" data-now-why role="status" hidden={!why}>{why}</p>
          </div>
        </form>
        {timeline && <Timeline button={nowOn ? t("Generate") : undefined} notices={notices} />}
      </div>
      {kind === "images" && timeline && <ImageBatches api={api} batch={info.later ? batch : null}
        endpoint={(batch?.endpoint ?? call?.path)!} project={project} refresh={batches} />}
    </>
  );
}
