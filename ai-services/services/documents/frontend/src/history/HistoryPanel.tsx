// «Conversations» in the side bar: those of this collection in its store, grouped by date, to
// open again, rename or delete.
import * as Dropdown from "@radix-ui/react-dropdown-menu";
import { MoreHorizontal } from "lucide-react";
import { useState } from "react";
import { groups, type Conversation } from "./store";
import { t } from "../texts";

interface Props {
  /** Where they are kept, and until when. */
  note?: string;
  conversations: Conversation[];
  current: string;
  onOpen: (conversation: Conversation) => void;
  onRename: (conversation: Conversation, title: string) => void;
  onDelete: (conversation: Conversation) => void;
}

export function HistoryPanel({ note, conversations, current, onOpen, onRename, onDelete }: Props) {
  const [editing, setEditing] = useState("");
  const [title, setTitle] = useState("");
  const kept = note ? <p className="px-3 pt-1 text-xs text-text-tertiary">{note}</p> : null;
  if (!conversations.length) return <><p className="px-3 text-xs text-text-tertiary">{t("There are none yet.")}</p>{kept}</>;
  return (
    <div className="flex flex-col gap-2">
      {groups(conversations).map((group) => (
        <div key={group.label}>
          <p className="px-3 pb-0.5 text-[0.7rem] text-text-tertiary first-letter:uppercase">{group.label}</p>
          <ul>
            {group.items.map((conversation) => (
              <li key={conversation.id} className={`group flex items-center rounded-lg pr-1 hover:bg-surface-hover ${conversation.id === current ? "bg-surface-active" : ""}`}>
                {editing === conversation.id ? (
                  <form className="flex-1 px-2 py-1" onSubmit={(event) => { event.preventDefault(); onRename(conversation, title.trim() || conversation.title); setEditing(""); }}>
                    <label htmlFor={`rename-${conversation.id}`} className="sr-only">{t("New name")}</label>
                    <input id={`rename-${conversation.id}`} autoFocus value={title} onChange={(e) => setTitle(e.target.value)} onBlur={() => setEditing("")}
                           onKeyDown={(e) => e.key === "Escape" && setEditing("")}
                           className="w-full rounded border border-border-medium bg-surface-primary px-1.5 py-0.5 text-sm" />
                  </form>
                ) : (
                  <button type="button" onClick={() => onOpen(conversation)} aria-current={conversation.id === current ? "true" : undefined}
                          className="min-w-0 flex-1 truncate px-3 py-1.5 text-left">
                    {conversation.title}
                  </button>
                )}
                <Dropdown.Root>
                  <Dropdown.Trigger asChild>
                    <button type="button" aria-label={t("Options of «{0}»", conversation.title)}
                            className="rounded p-1 opacity-60 group-hover:opacity-100 focus:opacity-100 hover:bg-surface-active">
                      <MoreHorizontal size={16} aria-hidden />
                    </button>
                  </Dropdown.Trigger>
                  <Dropdown.Portal>
                    <Dropdown.Content align="start" className="z-50 min-w-[160px] rounded-xl border border-border-light bg-surface-dialog p-1 text-sm text-text-primary shadow-lg">
                      <Dropdown.Item onSelect={() => { setTitle(conversation.title); setEditing(conversation.id); }}
                                     className="cursor-pointer rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-surface-hover">{t("Rename")}</Dropdown.Item>
                      <Dropdown.Item onSelect={() => onDelete(conversation)}
                                     className="cursor-pointer rounded-lg px-3 py-2 text-text-destructive outline-none data-[highlighted]:bg-surface-hover">{t("Delete")}</Dropdown.Item>
                    </Dropdown.Content>
                  </Dropdown.Portal>
                </Dropdown.Root>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {kept}
    </div>
  );
}
