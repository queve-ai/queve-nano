// The panel «Studio» of a notebook, on the right, as in Gemini Notebook (docs/design/notebooks.md, 8): the tiles
// of the materials (each one is made at once with its usual options, and its pencil customises it), the list of
// those made and being made, and the notes, with «Add a note». A material or a note opens in the panel itself,
// with the way back to «Studio». In a notebook of the project, a member sees the materials and the notes of the
// notebook, without changing them, and their own notes and, if the owner lets them, their own materials, private
// (docs/design/notebooks.md, 11).
import * as Dialog from "@radix-ui/react-dialog";
import * as Dropdown from "@radix-ui/react-dropdown-menu";
import {
  ArrowLeft, AudioLines, ChevronDown, FileText, Layers, ListChecks, Loader2, MoreVertical, Network, Pencil, Plus,
  Lock, StickyNote, X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button, Notice } from "../forms/ui";
import type { Material, MaterialKind, MaterialKindInfo, Note } from "./api";
import { MaterialBody } from "./materials";
import { language, t } from "../texts";

const ICONS: Record<string, ReactNode> = {
  audio: <AudioLines size={18} aria-hidden />, mind_map: <Network size={18} aria-hidden />,
  reports: <FileText size={18} aria-hidden />, study_guide: <FileText size={18} aria-hidden />,
  briefing: <FileText size={18} aria-hidden />, faq: <FileText size={18} aria-hidden />, timeline: <FileText size={18} aria-hidden />,
  flashcards: <Layers size={18} aria-hidden />, quiz: <ListChecks size={18} aria-hidden />, overview: <FileText size={18} aria-hidden />,
};
const REPORTS: MaterialKind[] = ["study_guide", "briefing", "faq", "timeline"];
const REPORT_NOTES: Record<string, string> = {
  study_guide: t("Key concepts, questions to review and a glossary"),
  briefing: t("The main topics and their key points, to catch up"),
  faq: t("The questions that somebody who studies the sources would ask, answered"),
  timeline: t("What happened, in order, and who is who"),
};

export interface Options {
  focus?: string;
  difficulty?: string;
  count?: string;
  format?: string;
  length?: string;
}

function ago(iso: string): string {
  const minutes = Math.round((Date.now() - Date.parse(iso)) / 60000);
  if (minutes < 1) return t("now");
  if (minutes < 60) return t("{0} min ago", minutes);
  const hours = Math.round(minutes / 60);
  return hours < 24 ? t("{0} h ago", hours) : new Date(iso).toLocaleDateString(language());
}

// -- Customising a material -------------------------------------------------------------------------------------

function Choice({ name, value, options, onChange }: { name: string; value: string; options: [string, string, string?][];
                                                     onChange: (value: string) => void }) {
  return (
    <fieldset className="flex flex-col gap-1">
      <legend className="mb-1 text-sm font-semibold">{name}</legend>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] gap-2">
        {options.map(([key, label, note]) => (
          <label key={key} className={`flex cursor-pointer flex-col rounded-xl border px-3 py-2 text-sm ${value === key ? "border-[var(--accent)] bg-surface-secondary" : "border-border-medium"}`}>
            <span className="flex items-center gap-2">
              <input type="radio" name={name} value={key} checked={value === key} onChange={() => onChange(key)} className="accent-[var(--accent)]" />
              {label}
            </span>
            {note ? <span className="mt-0.5 text-xs text-text-secondary">{note}</span> : null}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function Customize({ kind, kinds, onClose, onMake }: {
  kind: MaterialKind | "reports"; kinds: MaterialKindInfo[]; onClose: () => void; onMake: (kind: MaterialKind, options: Options) => void;
}) {
  const [which, setWhich] = useState<MaterialKind>(kind === "reports" ? "study_guide" : kind);
  const [options, setOptions] = useState<Options>({ difficulty: "medium", count: "standard", format: "deep_dive", length: "default" });
  const info = kinds.find((k) => k.kind === which);
  const set = (name: keyof Options) => (value: string) => setOptions((o) => ({ ...o, [name]: value }));
  const title = kind === "reports" ? t("Make a report") : t("Customize: {0}", info?.title ?? "");
  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 flex max-h-[90vh] w-[min(560px,94vw)] -translate-x-1/2 -translate-y-1/2 flex-col gap-4 overflow-y-auto rounded-2xl bg-surface-dialog p-5 text-text-primary shadow-xl">
          <div className="flex items-start justify-between gap-2">
            <Dialog.Title className="text-lg font-semibold">{title}</Dialog.Title>
            <Dialog.Close className="rounded-lg p-1 hover:bg-surface-hover" aria-label={t("Close")}><X size={18} aria-hidden /></Dialog.Close>
          </div>
          <Dialog.Description className="sr-only">{t("Choose how you want the material, and press «Make».")}</Dialog.Description>
          {kind === "reports" ? (
            <Choice name={t("Kind of report")} value={which} onChange={(v) => setWhich(v as MaterialKind)}
                    options={REPORTS.filter((k) => kinds.some((i) => i.kind === k))
                      .map((k) => [k, kinds.find((i) => i.kind === k)!.title, REPORT_NOTES[k]])} />
          ) : null}
          {info?.options.includes("format") ? (
            <Choice name={t("Format")} value={options.format!} onChange={set("format")} options={[
              ["deep_dive", t("In depth"), t("A lively conversation that relates the topics")],
              ["brief", t("Brief"), t("The main ideas, in a short time")],
              ["critique", t("Critique"), t("An expert review, with what could be better")],
              ["debate", t("Debate"), t("The hosts defend different points of view")]]} />
          ) : null}
          {info?.options.includes("length") ? (
            <Choice name={t("Length")} value={options.length!} onChange={set("length")}
                    options={[["short", t("Shorter")], ["default", t("Usual")], ["long", t("Longer")]]} />
          ) : null}
          {info?.options.includes("count") ? (
            <Choice name={t("Number")} value={options.count!} onChange={set("count")}
                    options={[["fewer", t("Fewer")], ["standard", t("Standard")], ["more", t("More")]]} />
          ) : null}
          {info?.options.includes("difficulty") ? (
            <Choice name={t("Difficulty")} value={options.difficulty!} onChange={set("difficulty")}
                    options={[["easy", t("Easy")], ["medium", t("Medium")], ["hard", t("Hard")]]} />
          ) : null}
          {info?.options.includes("focus") ? (
            <label className="flex flex-col gap-1 text-sm">
              <span className="font-semibold">{which === "audio" ? t("What should the hosts focus on?") : t("About what?")}</span>
              <textarea rows={3} maxLength={500} value={options.focus ?? ""} onChange={(e) => set("focus")(e.target.value)}
                        placeholder={which === "audio" ? t("For example: explain the basic concepts to somebody who is starting") : t("For example: only the third lesson, or the hardest part")}
                        className="rounded-xl border border-border-medium bg-surface-primary px-3 py-2" />
            </label>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button onClick={onClose}>{t("Cancel")}</Button>
            <Button kind="primary" onClick={() => onMake(which, options)}>{t("Make")}</Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

// -- The panel ---------------------------------------------------------------------------------------------------

function Tile({ icon, title, onMake, onCustomize, disabled }: { icon: ReactNode; title: string; onMake: () => void;
                                                                onCustomize?: () => void; disabled: boolean }) {
  return (
    <div className="flex items-center rounded-xl border border-border-light bg-surface-primary-alt hover:bg-surface-hover">
      <button type="button" onClick={onMake} disabled={disabled}
              className="flex min-w-0 flex-1 items-center gap-2 px-3 py-2.5 text-left text-sm font-medium disabled:opacity-50">
        {icon} <span className="leading-tight">{title}</span>
      </button>
      {onCustomize ? (
        <button type="button" onClick={onCustomize} disabled={disabled} aria-label={t("Customize: {0}", title)} title={t("Customize")}
                className="mr-1 rounded-lg p-1.5 text-text-secondary hover:bg-surface-active disabled:opacity-50">
          <Pencil size={14} aria-hidden />
        </button>
      ) : null}
    </div>
  );
}

interface Props {
  kinds: MaterialKindInfo[];
  materials: Material[];
  notes: Note[];
  /** No source ready yet: nothing can be made. */
  empty: boolean;
  problem: string;
  open: { kind: "material"; material: Material } | { kind: "note"; note: Note | null } | null;
  onMake: (kind: MaterialKind, options: Options) => void;
  onOpenMaterial: (material: Material) => void;
  onDeleteMaterial: (material: Material) => void;
  onMaterialSource: (material: Material) => void;
  onOpenNote: (note: Note | null) => void;
  onBack: () => void;
  onAsk: (question: string) => void;
  onClose?: () => void;
  noteEditor: ReactNode;
  /** Writes the notes and the materials of the notebook (in a notebook of the project, who manages it). */
  edits: boolean;
  /** Generates materials: those of the notebook, or a member their own, private. */
  canMake: boolean;
  /** Makes a source of a material (who adds sources). */
  canSource: boolean;
  /** Of the project: the notes of a member are private, and say so. */
  shared: boolean;
  /** Why there is no audio overview in this installation. */
  audioMissing?: string;
  /** How long the audio overview may take, where it is not made at once. */
  audioWaits?: string;
}

export function StudioPanel({ kinds, materials, notes, empty, problem, open, onMake, onOpenMaterial, onDeleteMaterial,
                              onMaterialSource, onOpenNote, onBack, onAsk, onClose, noteEditor, edits, canMake,
                              canSource, shared, audioMissing, audioWaits }: Props) {
  const [customizing, setCustomizing] = useState<MaterialKind | "reports" | null>(null);
  const has = (kind: MaterialKind) => kinds.find((k) => k.kind === kind);
  const shown = materials.filter((m) => m.kind !== "overview");

  if (open?.kind === "material") {
    const m = open.material;
    return (
      <div className="flex h-full min-h-0 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-1 border-b border-border-light px-2">
          <button type="button" onClick={onBack} className="flex items-center gap-1 rounded-lg px-2 py-1 text-sm hover:bg-surface-hover">
            <ArrowLeft size={16} aria-hidden /> {t("Studio")}
          </button>
          <span className="ml-auto" />
          {m.deletable ? <MaterialMenu material={m} onDelete={onDeleteMaterial} onSource={canSource && !m.private ? onMaterialSource : undefined} /> : null}
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          <p className="flex items-center gap-1 text-xs text-text-secondary">
            {shared && m.private ? <><Lock size={12} aria-hidden /> {t("Only you see it")} ·</> : null} {m.kindLabel}
          </p>
          <h2 className="mb-3 text-lg font-semibold">{m.title}</h2>
          {m.partial ? <div className="mb-3"><Notice tone="warn">{t("The sources did not fit whole: the beginning of each one has been read.")}</Notice></div> : null}
          {m.status === "pending" && m.kind === "audio" && audioWaits ? <p className="mb-2 text-sm text-text-secondary">{audioWaits}</p> : null}
          {m.status === "pending" ? <p className="flex items-center gap-2 text-text-secondary"><Loader2 size={16} className="animate-spin" aria-hidden /> {t("It is being made… you can go on using the notebook.")}</p>
            : m.status === "failed" ? <Notice tone="error">{m.error || t("It could not be made.")}</Notice>
              : <MaterialBody material={m} onAsk={onAsk} />}
        </div>
      </div>
    );
  }
  if (open?.kind === "note") {
    return (
      <div className="flex h-full min-h-0 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-1 border-b border-border-light px-2">
          <button type="button" onClick={onBack} className="flex items-center gap-1 rounded-lg px-2 py-1 text-sm hover:bg-surface-hover">
            <ArrowLeft size={16} aria-hidden /> {t("Studio")}
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto p-4">{noteEditor}</div>
      </div>
    );
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex h-12 shrink-0 items-center gap-2 border-b border-border-light px-4">
        <h2 className="font-semibold">{t("Studio")}</h2>
        {onClose ? (
          <button type="button" onClick={onClose} aria-label={t("Close «Studio»")} className="ml-auto rounded-lg p-1.5 hover:bg-surface-hover">
            <X size={18} aria-hidden />
          </button>
        ) : null}
      </header>
      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-3">
        {empty && canMake ? <p className="text-sm text-text-secondary">{t("Add a source to make materials.")}</p> : null}
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        {shared && !edits ? (
          <p className="text-xs text-text-secondary">
            {canMake ? t("The materials and the notes that you make are only yours; who manages the notebook prepares the ones of the notebook.")
              : t("Who manages this notebook makes its materials. Your notes are only yours.")}
          </p>
        ) : null}
        {canMake ? <div className="grid grid-cols-[repeat(auto-fill,minmax(9rem,1fr))] gap-2">
          {has("audio") ? <Tile icon={ICONS.audio} title={t("Audio overview")} disabled={empty}
                                onMake={() => onMake("audio", {})} onCustomize={() => setCustomizing("audio")} /> : null}
          {has("mind_map") ? <Tile icon={ICONS.mind_map} title={t("Mind map")} disabled={empty}
                                   onMake={() => onMake("mind_map", {})} onCustomize={() => setCustomizing("mind_map")} /> : null}
          <Dropdown.Root>
            <Dropdown.Trigger asChild disabled={empty}>
              <button type="button" className="flex items-center gap-2 rounded-xl border border-border-light bg-surface-primary-alt px-3 py-2.5 text-left text-sm font-medium hover:bg-surface-hover disabled:opacity-50">
                {ICONS.reports} <span className="flex-1">{t("Reports")}</span> <ChevronDown size={14} aria-hidden />
              </button>
            </Dropdown.Trigger>
            <Dropdown.Portal>
              <Dropdown.Content align="start" sideOffset={4} className="z-50 min-w-[260px] rounded-xl border border-border-light bg-surface-dialog p-1 text-sm text-text-primary shadow-lg">
                {REPORTS.filter(has).map((k) => (
                  <Dropdown.Item key={k} onSelect={() => onMake(k, {})}
                                 className="flex cursor-pointer flex-col rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-surface-hover">
                    <span className="font-medium">{has(k)!.title}</span>
                    <span className="text-xs text-text-secondary">{REPORT_NOTES[k]}</span>
                  </Dropdown.Item>
                ))}
                <Dropdown.Separator className="my-1 h-px bg-border-light" />
                <Dropdown.Item onSelect={() => setCustomizing("reports")}
                               className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-surface-hover">
                  <Pencil size={14} aria-hidden /> {t("Customize a report…")}
                </Dropdown.Item>
              </Dropdown.Content>
            </Dropdown.Portal>
          </Dropdown.Root>
          {has("flashcards") ? <Tile icon={ICONS.flashcards} title={t("Flashcards")} disabled={empty}
                                     onMake={() => onMake("flashcards", {})} onCustomize={() => setCustomizing("flashcards")} /> : null}
          {has("quiz") ? <Tile icon={ICONS.quiz} title={t("Quiz")} disabled={empty}
                               onMake={() => onMake("quiz", {})} onCustomize={() => setCustomizing("quiz")} /> : null}
        </div> : null}
        {canMake && audioMissing ? <p className="text-xs text-text-secondary">{audioMissing}</p> : null}
        {canMake && has("audio") && audioWaits ? <p className="text-xs text-text-secondary">{t("Audio overview: {0}", audioWaits)}</p> : null}

        {shown.length ? (
          <ul className="flex flex-col gap-1" aria-label={t("Materials made")}>
            {shown.map((m) => (
              <li key={m.id} className="flex items-center rounded-lg hover:bg-surface-hover">
                <button type="button" onClick={() => onOpenMaterial(m)} className="flex min-w-0 flex-1 items-center gap-2 px-2 py-2 text-left">
                  <span className="text-text-secondary">{m.status === "pending" ? <Loader2 size={18} className="animate-spin" aria-hidden /> : ICONS[m.kind]}</span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-1 truncate text-sm font-medium">
                      {shared && m.private ? <Lock size={12} className="shrink-0 text-text-tertiary" aria-label={t("Only you see it")} /> : null}
                      <span className="truncate">{m.status === "pending" ? t("Making: {0}…", m.kindLabel.toLowerCase()) : m.title}</span>
                    </span>
                    <span className={`block truncate text-xs ${m.status === "failed" ? "text-text-destructive" : "text-text-tertiary"}`}>
                      {m.status === "failed" ? t("It could not be made") : `${m.kindLabel} · ${ago(m.createdAt)}`}
                    </span>
                  </span>
                </button>
                {m.deletable ? <MaterialMenu material={m} onDelete={onDeleteMaterial} onSource={canSource && !m.private ? onMaterialSource : undefined} /> : null}
              </li>
            ))}
          </ul>
        ) : null}

        <section aria-labelledby="notes-title" className="flex flex-col gap-1 border-t border-border-light pt-3">
          <h3 id="notes-title" className="px-1 text-xs font-semibold text-text-secondary">{t("Notes")}</h3>
          {notes.length ? (
            <ul className="flex flex-col gap-1">
              {notes.map((n) => (
                <li key={n.id}>
                  <button type="button" onClick={() => onOpenNote(n)} className="flex w-full items-start gap-2 rounded-lg px-2 py-2 text-left hover:bg-surface-hover">
                    <StickyNote size={16} className="mt-0.5 shrink-0 text-text-secondary" aria-hidden />
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-1 truncate text-sm font-medium">
                        {shared && n.private ? <Lock size={12} className="shrink-0 text-text-tertiary" aria-label={t("Only you see this note")} /> : null}
                        <span className="truncate">{n.title}</span>
                      </span>
                      <span className="line-clamp-2 text-xs text-text-tertiary">{n.text.replace(/\s?\[\d+(?:,\s*\d+)*\]/g, "").replace(/^#{1,6}\s+|\*\*|`/gm, "")}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : <p className="px-1 text-xs text-text-tertiary">{shared && !edits ? t("Keep answers of the chat, or write your own: only you will see them.") : t("Keep answers of the chat, or write your own.")}</p>}
        </section>
      </div>
      <div className="border-t border-border-light p-3">
        <Button className="w-full justify-center" onClick={() => onOpenNote(null)}><Plus size={16} aria-hidden /> {t("Add a note")}</Button>
      </div>
      {customizing ? (
        <Customize kind={customizing} kinds={kinds} onClose={() => setCustomizing(null)}
                   onMake={(kind, options) => { setCustomizing(null); onMake(kind, options); }} />
      ) : null}
    </div>
  );
}

function MaterialMenu({ material, onDelete, onSource }: { material: Material; onDelete: (m: Material) => void;
                                                          onSource?: (m: Material) => void }) {
  const textual = onSource && material.status === "ready" && material.kind !== "audio";
  return (
    <Dropdown.Root>
      <Dropdown.Trigger asChild>
        <button type="button" aria-label={t("More actions: {0}", material.title)} className="mr-1 rounded-lg p-1.5 text-text-secondary hover:bg-surface-active">
          <MoreVertical size={16} aria-hidden />
        </button>
      </Dropdown.Trigger>
      <Dropdown.Portal>
        <Dropdown.Content align="end" sideOffset={4} className="z-50 min-w-[200px] rounded-xl border border-border-light bg-surface-dialog p-1 text-sm text-text-primary shadow-lg">
          {textual ? (
            <Dropdown.Item onSelect={() => onSource!(material)} className="cursor-pointer rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-surface-hover">
              {t("Make it a source")}
            </Dropdown.Item>
          ) : null}
          <Dropdown.Item onSelect={() => onDelete(material)} className="cursor-pointer rounded-lg px-3 py-2 text-text-destructive outline-none data-[highlighted]:bg-surface-hover">
            {t("Delete")}
          </Dropdown.Item>
        </Dropdown.Content>
      </Dropdown.Portal>
    </Dropdown.Root>
  );
}
