// The messages of what a page has just done, for the next one (a skill saved, back in the list), as Django gave them
// after a change and its redirection: in the storage of the tab, with the same key as the shell (shell/parts.tsx), so
// that a page of the shell shows them too.
import { useEffect, useState } from "react";
import type { Message } from "@queve/ui-kit/portal";
import { t } from "./texts";

const FLASH = "queve-flash";

export function flash(messages: Message[]): void {
  try {
    sessionStorage.setItem(FLASH, JSON.stringify(messages));
  } catch {
    // Without storage, no messages: the page works without them.
  }
}

/** The messages of the page: at first, those that the previous page left, once. */
export function useMessages(): [Message[], (messages: Message[]) => void] {
  const [messages, setMessages] = useState<Message[]>(() => {
    try {
      return JSON.parse(sessionStorage.getItem(FLASH) ?? "[]") as Message[];
    } catch {
      return [];
    }
  });
  useEffect(() => {
    try {
      sessionStorage.removeItem(FLASH);
    } catch {
      // Nothing to forget.
    }
  }, []);
  return [messages, setMessages];
}

/** After a change of the skills or the MCP servers: it is in the chat of the project, for whoever uses queve (its copy
 * in LibreChat is lazy, made when the chat is opened: docs/design/skills.md, 3.3). */
export function toChat(saved: string): Message {
  return { kind: "success", text: `${saved} ${t("It is already in the chat of the project.")}` };
}
