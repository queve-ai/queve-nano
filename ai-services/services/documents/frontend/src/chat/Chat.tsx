// The messages of the conversation, as in LibreChat: the question on the right, the answer on
// the left with its citations, its sources and «Copy». The finished answer is announced to
// screen readers (RD 1112/2018).
import { Check, Copy, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { collectionOf } from "../app/boot";
import { useApp } from "../app/context";
import { Markdown } from "./Markdown";
import { Progress } from "./Progress";
import { Sources } from "./Sources";
import { shownSources } from "./useChat";
import type { Message } from "./types";
import { ReportLink } from "../app/report";
import { t } from "../texts";

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          /* without permission to the clipboard */
        }
      }}
      aria-label={copied ? t("Copied") : t("Copy the answer")}
      className="rounded-lg p-1.5 text-text-secondary hover:bg-surface-hover"
    >
      {copied ? <Check size={16} aria-hidden /> : <Copy size={16} aria-hidden />}
    </button>
  );
}

/** What a kind of collection adds under each answer (a notebook: «Keep it in a note»), and how it calls what
 *  it searches («the documents», «your sources»). */
export interface ChatExtras {
  actions?: (message: Message) => ReactNode;
  searching?: string;
}

function Answer({ message, hasDocuments, extras }: { message: Message; hasDocuments: boolean; extras: ChatExtras }) {
  const sources = useMemo(() => shownSources(message), [message]);
  if (message.status === "pending" && (message.steps?.length || message.thinkingActive)) {
    return <Progress message={message} />;
  }
  if (message.status === "pending") {
    return (
      <p className="animate-pulse text-text-secondary">
        {message.kind === "search" ? t("Searching…") : hasDocuments ? (extras.searching ?? t("Searching the documents…")) : t("Thinking…")}
      </p>
    );
  }
  if (message.status === "error") {
    return (
      <p data-testid="answer-error" className="rounded-lg border-l-4 border-border-destructive bg-surface-secondary px-3 py-2 text-text-primary">
        {message.error}<ReportLink before=" · " className="underline text-text-secondary">{t("Report")}</ReportLink>
      </p>
    );
  }
  if (message.kind === "search") {
    return sources.length ? (
      <Sources sources={sources} title={t("Passages found")} open />
    ) : (
      <p>{t("Nothing similar has been found.")}</p>
    );
  }
  return (
    <>
      <Progress message={message} />
      <Markdown text={message.text} sources={message.sources} cited={sources} />
      {message.status === "done" ? (
        message.found === false ? (
          <Sources sources={sources} title={t("The most similar passages")} open />
        ) : (
          <Sources sources={sources} />
        )
      ) : null}
      {message.status === "done" && message.notices?.length ? (
        <p className="mt-1 text-xs text-text-secondary" role="note">{message.notices.join(" ")}</p>
      ) : null}
      {message.status === "done" && message.text ? (
        <div className="mt-1 flex gap-1">
          <CopyButton text={message.text} />
          {extras.actions?.(message)}
        </div>
      ) : null}
    </>
  );
}

export function Chat({ messages, extras = {} }: { messages: Message[]; extras?: ChatExtras }) {
  const { boot } = useApp();
  const end = useRef<HTMLDivElement>(null);
  const [announcement, setAnnouncement] = useState("");
  const last = messages[messages.length - 1];

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages.length, last?.text.length, last?.status]);
  useEffect(() => {
    if (last?.role !== "assistant") return;
    if (last.status === "done") setAnnouncement(last.kind === "search" ? t("{0} passages found.", last.sources.length) : t("Answer: {0}", last.text));
    if (last.status === "error") setAnnouncement(last.error ?? "");
  }, [last?.status, last?.role, last?.text, last?.kind, last?.error, last?.sources.length]);

  return (
    <>
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-5 px-4 py-4" role="log" aria-label={t("Conversation")}>
      {messages.map((message) =>
        message.role === "user" ? (
          <div key={message.id} className="flex justify-end">
            <p className="max-w-[85%] rounded-3xl bg-surface-tertiary px-4 py-2 whitespace-pre-wrap">
              {message.kind === "search" ? (
                <Search size={14} aria-label={t("Search without AI:")} className="mr-1.5 inline align-[-2px]" />
              ) : null}
              {message.text}
            </p>
          </div>
        ) : (
          <div key={message.id} className="flex gap-3" data-testid="answer">
            <img src={boot.brand.icon} alt="" className="mt-1 h-6 w-6 shrink-0 rounded-full" />
            <div className="min-w-0 flex-1">
              <Answer message={message} hasDocuments={collectionOf(boot)?.hasDocuments ?? false} extras={extras} />
            </div>
          </div>
        ),
      )}
      <div ref={end} />
    </div>
    <p className="sr-only" role="status" aria-live="polite">
      {announcement}
    </p>
    </>
  );
}
