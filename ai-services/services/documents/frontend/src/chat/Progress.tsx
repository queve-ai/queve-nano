// What the agent of an expert does while it answers (docs/design/documents.md, 5.4): what it thinks, what it searches
// and what it reads, each step with what it found, and the check of the citations. While it works, the steps are
// shown; once answered, they fold into one line that opens them again.
import { BookOpen, Brain, ChevronDown, ListTree, Search, ShieldCheck, TriangleAlert } from "lucide-react";
import { useState } from "react";
import type { Message, Step } from "./types";
import { t } from "../texts";

const ICONS = { search: Search, read: BookOpen, outline: ListTree, check: ShieldCheck } as const;

function StepRow({ step }: { step: Step }) {
  const Icon = step.error ? TriangleAlert : (ICONS[step.tool as keyof typeof ICONS] ?? Search);
  const running = step.status === "running";
  return (
    <li className="flex items-start gap-2" data-testid="agent-step">
      <Icon size={14} aria-hidden className={`mt-0.5 shrink-0 ${running ? "animate-pulse" : ""}`} />
      <span className="min-w-0">
        <span className={running ? "animate-pulse" : ""}>{step.label}{running ? "…" : ""}</span>
        {step.summary ? <span className="text-text-tertiary"> · {step.summary}</span> : null}
      </span>
    </li>
  );
}

function Thinking({ text, active }: { text: string; active: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="flex items-start gap-2">
      <Brain size={14} aria-hidden className={`mt-0.5 shrink-0 ${active ? "animate-pulse" : ""}`} />
      <span className="min-w-0 flex-1">
        <span className={active ? "animate-pulse" : ""}>{active ? t("Thinking…") : t("It has thought")}</span>
        {text ? (
          <button
            type="button"
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            className="ml-2 text-xs text-text-tertiary underline"
          >
            {open ? t("hide") : t("see")}
          </button>
        ) : null}
        {open && text ? (
          <span className="mt-1 block max-h-40 overflow-y-auto whitespace-pre-wrap text-xs text-text-tertiary">{text}</span>
        ) : null}
      </span>
    </li>
  );
}

/** The steps of an answer of the agent, or nothing if it answered in one go (the search of one step). */
export function Progress({ message }: { message: Message }) {
  const steps = message.steps ?? [];
  const working = message.status === "pending" || message.status === "streaming";
  const [open, setOpen] = useState(false);
  if (!steps.length && !message.thinking && !message.thinkingActive) return null;
  const consulted = steps.filter((s) => s.tool !== "check").length;
  const shown = working || open;
  return (
    <div className="mb-2 text-sm text-text-secondary" data-testid="agent-progress">
      {!working ? (
        <button
          type="button"
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          className="flex items-center gap-1 rounded-lg px-2 py-1 hover:bg-surface-hover"
        >
          <ChevronDown size={16} aria-hidden className={open ? "" : "-rotate-90"} />
          {consulted === 1 ? t("It has looked at the documents in 1 step") : t("It has looked at the documents in {0} steps", consulted)}
        </button>
      ) : null}
      {shown ? (
        <ol className={`grid gap-1 ${working ? "" : "mt-1 pl-2"}`} aria-live={working ? "polite" : undefined}>
          {steps.map((step) => (
            <StepRow key={step.id} step={step} />
          ))}
          {message.thinking || message.thinkingActive ? (
            <Thinking text={message.thinking ?? ""} active={Boolean(message.thinkingActive)} />
          ) : null}
        </ol>
      ) : null}
    </div>
  );
}
