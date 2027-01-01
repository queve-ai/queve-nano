// The "$" that <queve-chat> writes in the box of LibreChat to open its list of skills (element.ts, #marked) must not
// stay in the box. LibreChat takes it out when its list opens (useInitPopoverInput), but it keeps a draft of the box in
// localStorage (useAutoSave): it saves the "$" at once (25 ms) and the empty box only after 850 ms, and restores the
// draft when its key changes or the composer is set up again. In that window the "$" came back over a skill already
// marked, and the person would have sent it with their message.
import { BOX, SKILLS_SEARCH } from "../librechat/selectors";

/** What the guard reads of the frame at each step: its window and its document, or null if they cannot be read. */
export type Frame = { win: Window & typeof globalThis; doc: Document } | null;

/** The command written by the component, and nothing else, out of the box: if the box has only "$" and the list of
 *  skills is not open, the box is emptied as the person does it (so that React and the draft see it). */
export function clearCommand(win: Window & typeof globalThis, doc: Document): boolean {
  const box = doc.querySelector<HTMLTextAreaElement>(BOX);
  if (!box || box.value !== "$" || doc.querySelector(SKILLS_SEARCH)) return false;
  Object.getOwnPropertyDescriptor(win.HTMLTextAreaElement.prototype, "value")!.set!.call(box, "");
  box.dispatchEvent(new win.Event("input", { bubbles: true }));
  return true;
}

/** Watches the box for `limit` ms after the skills are marked: a "$" left or brought back by the draft goes. It ends
 *  before if the frame leaves the conversation (`path`), the person writes something else in the box or the component
 *  marks another skill (`busy`), which writes its own "$". */
export function guardBox(read: () => Frame, path: string, busy: () => boolean = () => false, limit = 30000,
                         every = 200): void {
  const ends = Date.now() + limit;
  const step = (): void => {
    let frame: Frame;
    try {
      frame = read();
    } catch {
      return;
    }
    if (busy() || !frame || frame.win.location.pathname !== path) return;
    const value = frame.doc.querySelector<HTMLTextAreaElement>(BOX)?.value ?? "";
    if (value !== "" && value !== "$") return;                 // the person writes: theirs
    clearCommand(frame.win, frame.doc);
    if (Date.now() < ends) window.setTimeout(step, every);
  };
  step();
}
