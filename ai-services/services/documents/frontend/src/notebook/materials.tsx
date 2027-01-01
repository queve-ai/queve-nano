// The materials of the panel «Studio», each painted from its JSON (docs/design/notebooks.md, 8): the reports in
// Markdown with their citations, the mind map as a tree whose topics ask the chat, the flashcards to turn over, the
// quiz with its correction and the audio overview with its transcript. Their citations open the viewer, as those of
// the chat (CitationContext).
import { Check, ChevronLeft, ChevronRight, Download, Lightbulb, Minus, Plus, RotateCcw, X } from "lucide-react";
import { useMemo, useState } from "react";
import { withParam } from "@queve/ui-kit/api";
import { Markdown } from "../chat/Markdown";
import { Button } from "../forms/ui";
import type { Material, MindNode, QuizQuestion } from "./api";
import { fileName, gift, save } from "./gift";
import { t } from "../texts";

const SPEAKERS = { A: "Álex", B: "Dora" } as const;

export function MaterialBody({ material, onAsk }: { material: Material; onAsk: (question: string) => void }) {
  const r = material.result;
  if (!r) return null;
  const md = (text: string) => <Markdown text={text} sources={material.sources} />;
  switch (material.kind) {
    case "study_guide":
    case "briefing":
      return md(r.markdown ?? "");
    case "faq":
      return (
        <div className="flex flex-col gap-4">
          {(r.items ?? []).map((item, i) => (
            <section key={i}>
              <h3 className="font-semibold">{item.question}</h3>
              {md(item.answer)}
            </section>
          ))}
        </div>
      );
    case "timeline":
      return <Timeline material={material} />;
    case "mind_map":
      return r.root ? <MindMap root={r.root} onAsk={onAsk} /> : null;
    case "flashcards":
      return <Flashcards material={material} />;
    case "quiz":
      return (
        <div className="flex flex-col gap-3">
          <Quiz material={material} />
          <ToMoodle material={material} />
        </div>
      );
    case "audio":
      return <Audio material={material} />;
    case "overview":
      return md(r.summary ?? "");
    default:
      return null;
  }
}

function Timeline({ material }: { material: Material }) {
  const r = material.result!;
  return (
    <div className="flex flex-col gap-4">
      {r.events?.length ? (
        <ol className="flex flex-col gap-3 border-l-2 border-border-medium pl-4">
          {r.events.map((e, i) => (
            <li key={i} className="relative">
              <span className="absolute top-1.5 -left-[1.4rem] h-2.5 w-2.5 rounded-full bg-[var(--accent)]" aria-hidden />
              <p className="text-sm font-semibold">{e.date}</p>
              <Markdown text={e.event} sources={material.sources} />
            </li>
          ))}
        </ol>
      ) : <p className="text-sm text-text-secondary">{t("The sources have no events with a date.")}</p>}
      {r.people?.length ? (
        <section>
          <h3 className="mb-1 font-semibold">{t("People and organizations")}</h3>
          <ul className="flex flex-col gap-1 text-sm">
            {r.people.map((p, i) => <li key={i}><strong>{p.name}</strong>: {p.role}</li>)}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

// -- The mind map ------------------------------------------------------------------------------------------------

function count(node: MindNode): number {
  return 1 + node.children.reduce((n, c) => n + count(c), 0);
}

function Topic({ node, depth, open, toggle, onAsk, path }: {
  node: MindNode; depth: number; open: Set<string>; toggle: (path: string) => void; onAsk: (label: string) => void; path: string;
}) {
  const expanded = open.has(path);
  const tones = ["bg-[var(--accent)] text-white", "bg-surface-tertiary", "bg-surface-secondary", "bg-surface-primary"];
  return (
    <div className="flex items-center gap-2">
      <div className="flex shrink-0 items-center gap-1">
        <button type="button" onClick={() => onAsk(node.label)} title={t("Ask about «{0}» in the chat", node.label)}
                className={`max-w-[16rem] rounded-xl border border-border-light px-3 py-1.5 text-left text-sm hover:ring-2 hover:ring-[var(--accent)] ${tones[Math.min(depth, 3)]}`}>
          {node.label}
        </button>
        {node.children.length ? (
          <button type="button" onClick={() => toggle(path)} aria-expanded={expanded}
                  aria-label={`${expanded ? t("Fold") : t("Unfold")} «${node.label}»`}
                  className="grid h-6 w-6 place-items-center rounded-full border border-border-medium bg-surface-primary text-text-secondary hover:bg-surface-hover">
            {expanded ? <ChevronLeft size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
          </button>
        ) : null}
      </div>
      {expanded && node.children.length ? (
        <div className="flex flex-col gap-2 border-l border-border-medium py-1 pl-3">
          {node.children.map((child, i) => (
            <Topic key={i} node={child} depth={depth + 1} open={open} toggle={toggle} onAsk={onAsk} path={`${path}.${i}`} />
          ))}
        </div>
      ) : null}
    </div>
  );
}

function paths(node: MindNode, path = "0"): string[] {
  return [path, ...node.children.flatMap((c, i) => paths(c, `${path}.${i}`))];
}

export function MindMap({ root, onAsk }: { root: MindNode; onAsk: (question: string) => void }) {
  const [open, setOpen] = useState<Set<string>>(() => new Set(["0"]));
  const all = useMemo(() => paths(root), [root]);
  const toggle = (path: string) => setOpen((current) => {
    const next = new Set(current);
    if (next.has(path)) next.delete(path);
    else next.add(path);
    return next;
  });
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2 text-xs text-text-secondary">
        <span>{t("{0} topics. Press one to ask about it in the chat.", count(root))}</span>
        <span className="ml-auto flex gap-1">
          <Button kind="ghost" onClick={() => setOpen(new Set(all))}><Plus size={14} aria-hidden /> {t("Unfold all")}</Button>
          <Button kind="ghost" onClick={() => setOpen(new Set(["0"]))}><Minus size={14} aria-hidden /> {t("Fold")}</Button>
        </span>
      </div>
      <div className="overflow-auto rounded-xl border border-border-light bg-surface-primary-alt p-3" data-testid="mind-map">
        {/* As wide as the tree: it scrolls instead of squeezing its topics. */}
        <div className="w-max min-w-full">
          <Topic node={root} depth={0} open={open} toggle={toggle} path="0"
                 onAsk={(label) => onAsk(t("Explain «{0}», as the sources say.", label))} />
        </div>
      </div>
    </div>
  );
}

// -- The flashcards ----------------------------------------------------------------------------------------------

function Flashcards({ material }: { material: Material }) {
  const cards = material.result?.cards ?? [];
  const [at, setAt] = useState(0);
  const [back, setBack] = useState(false);
  const card = cards[at];
  if (!card) return null;
  const go = (n: number) => {
    setAt((n + cards.length) % cards.length);
    setBack(false);
  };
  return (
    <div className="flex flex-col items-center gap-3">
      <p className="text-xs text-text-secondary">{t("Card {0} of {1}", at + 1, cards.length)}</p>
      <button type="button" onClick={() => setBack(!back)} aria-label={back ? t("See the question") : t("See the answer")}
              data-testid="flashcard"
              className={`flex min-h-48 w-full flex-col items-center justify-center gap-2 rounded-2xl border p-6 text-center shadow-sm transition-colors ${back ? "border-[var(--accent)] bg-surface-secondary" : "border-border-medium bg-surface-primary"}`}>
        {back ? <div className="text-left"><Markdown text={card.back} sources={material.sources} /></div>
          : <p className="text-lg font-semibold">{card.front}</p>}
        <span className="text-xs text-text-tertiary">{back ? t("Press to see the question") : t("Press to see the answer")}</span>
      </button>
      <div className="flex items-center gap-2">
        <Button onClick={() => go(at - 1)} aria-label={t("Previous card")}><ChevronLeft size={16} aria-hidden /></Button>
        <Button onClick={() => setBack(!back)}>{back ? t("See the question") : t("See the answer")}</Button>
        <Button onClick={() => go(at + 1)} aria-label={t("Next card")}><ChevronRight size={16} aria-hidden /></Button>
      </div>
    </div>
  );
}

// -- The quiz ----------------------------------------------------------------------------------------------------

function Quiz({ material }: { material: Material }) {
  const questions = (material.result?.questions ?? []) as QuizQuestion[];
  const [at, setAt] = useState(0);
  const [chosen, setChosen] = useState<(number | null)[]>(() => questions.map(() => null));
  const [hint, setHint] = useState(false);
  const right = chosen.filter((c, i) => c !== null && c === questions[i]?.answer).length;
  const done = chosen.every((c) => c !== null);
  if (at >= questions.length) {
    return (
      <div className="flex flex-col items-center gap-3 py-6 text-center">
        <p className="text-2xl font-semibold">{t("{0} of {1}", right, questions.length)}</p>
        <p className="text-text-secondary">{right === questions.length ? t("All of them right!") : t("Read the explanations of the ones that you missed.")}</p>
        <Button onClick={() => { setChosen(questions.map(() => null)); setAt(0); }}><RotateCcw size={15} aria-hidden /> {t("Start again")}</Button>
      </div>
    );
  }
  const q = questions[at];
  const answered = chosen[at];
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-text-secondary">{t("Question {0} of {1}", at + 1, questions.length)}{done ? t(" · {0} right", right) : ""}</p>
      <p className="font-semibold">{q.question}</p>
      <ul className="flex flex-col gap-2">
        {q.options.map((option, i) => {
          const state = answered === null ? "" : i === q.answer ? "ok" : i === answered ? "wrong" : "";
          return (
            <li key={i}>
              <button type="button" disabled={answered !== null}
                      onClick={() => setChosen((current) => current.map((c, n) => (n === at ? i : c)))}
                      className={`flex w-full items-start gap-2 rounded-xl border px-3 py-2 text-left text-sm ${state === "ok" ? "border-[var(--green-700)] bg-surface-secondary" : state === "wrong" ? "border-border-destructive bg-surface-secondary" : "border-border-medium hover:bg-surface-hover"}`}>
                <span className="font-semibold">{String.fromCharCode(65 + i)}.</span>
                <span className="flex-1">{option}</span>
                {state === "ok" ? <Check size={16} aria-label={t("Right")} className="text-[var(--green-700)]" /> : null}
                {state === "wrong" ? <X size={16} aria-label={t("Wrong")} className="text-text-destructive" /> : null}
              </button>
            </li>
          );
        })}
      </ul>
      {answered === null && q.hint ? (
        hint ? <p className="text-sm text-text-secondary"><Lightbulb size={14} className="mr-1 inline" aria-hidden />{q.hint}</p>
          : <div><Button kind="ghost" onClick={() => setHint(true)}><Lightbulb size={14} aria-hidden /> {t("Hint")}</Button></div>
      ) : null}
      {answered !== null ? (
        <div className="rounded-xl bg-surface-secondary px-3 py-2 text-sm" role="status">
          <p className="font-semibold">{answered === q.answer ? t("Correct") : t("It is not that one")}</p>
          {q.explanation ? <Markdown text={q.explanation} sources={material.sources} /> : null}
        </div>
      ) : null}
      <div className="flex justify-between">
        <Button onClick={() => { setAt(Math.max(at - 1, 0)); setHint(false); }} disabled={at === 0}>
          <ChevronLeft size={16} aria-hidden /> {t("Previous")}
        </Button>
        <Button kind="primary" onClick={() => { setAt(at + 1); setHint(false); }} disabled={answered === null}>
          {at + 1 === questions.length ? t("See the result") : t("Next")} <ChevronRight size={16} aria-hidden />
        </Button>
      </div>
    </div>
  );
}

function ToMoodle({ material }: { material: Material }) {
  const questions = (material.result?.questions ?? []) as QuizQuestion[];
  const title = material.title || t("Quiz");
  return (
    <div className="flex flex-wrap items-center gap-2 border-t border-border-light pt-3 text-xs text-text-secondary">
      <span className="flex-1">{t("With its answers, to import it in Moodle (GIFT format). Made with AI: check it before you use it.")}</span>
      <Button onClick={() => save(`${fileName(title)}.gift.txt`, gift(title, questions))}>
        <Download size={14} aria-hidden /> {t("Download for Moodle")}
      </Button>
    </div>
  );
}

// -- The audio overview ------------------------------------------------------------------------------------------

function Audio({ material }: { material: Material }) {
  const r = material.result!;
  return (
    <div className="flex flex-col gap-3">
      {material.audio ? (
        <>
          <audio controls preload="metadata" src={material.audio} className="w-full" data-testid="audio-player">
            {t("Your browser does not play audio.")}
          </audio>
          <div className="flex flex-wrap items-center gap-2 text-xs text-text-secondary">
            <span>{t("Synthetic voices: Álex and Dora. Made with AI from your sources: check it in them.")}</span>
            <a href={withParam(material.audio, "download=1")} className="ml-auto inline-flex items-center gap-1 underline">
              <Download size={14} aria-hidden /> {t("Download")}
            </a>
          </div>
        </>
      ) : <p className="text-sm text-text-secondary">{t("Making the voice…")}</p>}
      <details open={!material.audio}>
        <summary className="cursor-pointer text-sm font-semibold">{t("Transcript")}</summary>
        <ol className="mt-2 flex flex-col gap-2 text-sm">
          {(r.turns ?? []).map((t, i) => (
            <li key={i}><strong>{SPEAKERS[t.speaker]}:</strong> {t.text}</li>
          ))}
        </ol>
      </details>
    </div>
  );
}
