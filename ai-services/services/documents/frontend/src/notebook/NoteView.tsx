// A note of the notebook, in the panel «Studio» (docs/design/notebooks.md, 4): its title and its text in Markdown,
// to read (with its citations, which open the viewer, when it is an answer of the chat) or to edit; «Make it a
// source» makes a source of it, and «Delete» deletes it. A note of the notebook that the person does not write (a
// member in a notebook of the project) is only read (docs/design/notebooks.md, 11).
import { useEffect, useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { Markdown } from "../chat/Markdown";
import { Button, Confirm, Notice } from "../forms/ui";
import type { Note } from "./api";
import { t } from "../texts";

interface Props {
  note: Note | null;
  canSource: boolean;
  /** Of the project: say whose the note is. */
  shared?: boolean;
  /** Writes the notes of the notebook; otherwise, a new note is private. */
  edits?: boolean;
  onSave: (values: { title: string; text: string }) => Promise<Note>;
  onDelete: (note: Note) => Promise<void>;
  onSource: (note: Note) => Promise<void>;
}

export function NoteView({ note, canSource, shared = false, edits = true, onSave, onDelete, onSource }: Props) {
  const [title, setTitle] = useState(note?.title ?? "");
  const [text, setText] = useState(note?.text ?? "");
  const [editing, setEditing] = useState(!note || note.origin === "written");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [deleting, setDeleting] = useState(false);
  useEffect(() => {
    setTitle(note?.title ?? "");
    setText(note?.text ?? "");
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only with another note: what is being written stays when the same one is saved
  }, [note?.id]);
  const changed = !note || title !== note.title || text !== note.text;

  if (note && !note.editable) {
    return (
      <div className="flex flex-col gap-3">
        <h3 className="px-1 text-lg font-semibold">{note.title}</h3>
        <p className="px-1 text-xs text-text-tertiary">{t("A note of the notebook: who manages it writes it.")}</p>
        <div className="rounded-xl border border-border-light px-3 py-2"><Markdown text={note.text} sources={note.sources} /></div>
      </div>
    );
  }

  const act = async (work: () => Promise<unknown>, done: string) => {
    setBusy(true);
    setMessage(null);
    try {
      await work();
      setMessage({ tone: "ok", text: done });
    } catch (error) {
      setMessage({ tone: "error", text: error instanceof ApiError ? error.message : t("It did not work.") });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-3">
      <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={t("Title of the note")} maxLength={200}
             aria-label={t("Title of the note")} className="rounded-lg border border-transparent bg-transparent px-1 text-lg font-semibold hover:border-border-medium focus:border-border-medium" />
      {note?.origin === "answer" ? <p className="px-1 text-xs text-text-tertiary">{t("Saved from the chat, with its citations.")}</p> : null}
      {shared ? (
        <p className="px-1 text-xs text-text-tertiary">
          {(note ? note.private : !edits) ? t("Only you see it.") : t("A note of the notebook: all the members of the project see it.")}
        </p>
      ) : null}
      {editing ? (
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={14} aria-label={t("Text of the note")}
                  placeholder={t("Write your note (Markdown works)")}
                  className="min-h-48 rounded-xl border border-border-medium bg-surface-primary px-3 py-2 font-mono text-sm" />
      ) : (
        <div className="rounded-xl border border-border-light px-3 py-2"><Markdown text={text} sources={note?.sources ?? []} /></div>
      )}
      {message ? <Notice tone={message.tone}>{message.text}</Notice> : null}
      <div className="flex flex-wrap gap-2">
        <Button kind="primary" disabled={busy || !changed || (!title.trim() && !text.trim())}
                onClick={() => void act(() => onSave({ title, text }), t("Note saved."))}>{t("Save")}</Button>
        <Button onClick={() => setEditing(!editing)}>{editing ? t("See") : t("Edit")}</Button>
        {note && canSource ? (
          <Button disabled={busy || changed || Boolean(note.document)} title={note.document ? t("It is already a source") : undefined}
                  onClick={() => void act(() => onSource(note), t("It is now a source: it will appear in «Sources» when its conversion ends."))}>
            {note.document ? t("It is already a source") : t("Make it a source")}
          </Button>
        ) : null}
        {note ? <Button kind="ghost" className="ml-auto text-text-destructive" onClick={() => setDeleting(true)}>{t("Delete")}</Button> : null}
      </div>
      {note ? (
        <Confirm open={deleting} title={t("Delete the note?")} action={t("Delete")} kind="danger" busy={busy}
                 onCancel={() => setDeleting(false)}
                 onConfirm={() => { setDeleting(false); void onDelete(note); }}>
          {note.document ? t("«{0}» is deleted from the notebook; the source that you made with it stays.", note.title) : t("«{0}» is deleted from the notebook.", note.title)}
        </Confirm>
      ) : null}
    </div>
  );
}
