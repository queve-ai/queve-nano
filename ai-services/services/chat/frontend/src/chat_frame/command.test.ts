// The "$" of the list of skills out of the box of LibreChat (command.ts), also when its draft brings it back.
import { afterEach, describe, expect, it, vi } from "vitest";
import { clearCommand, guardBox } from "./command";

afterEach(() => {
  vi.useRealTimers();
  document.body.replaceChildren();
});

function box(value: string): HTMLTextAreaElement {
  const found = document.createElement("textarea");
  found.id = "prompt-textarea";
  found.value = value;
  document.body.append(found);
  return found;
}

const here = () => ({ win: window as Window & typeof globalThis, doc: document });

describe("the $ of the list of skills", () => {
  it("goes from the box, as the person deletes it, unless the list is open or the box has something else", () => {
    const found = box("$");
    const inputs: string[] = [];
    found.addEventListener("input", () => inputs.push(found.value));
    expect(clearCommand(window as Window & typeof globalThis, document)).toBe(true);
    expect(found.value).toBe("");
    expect(inputs).toEqual([""]);

    found.value = "$";
    const list = document.createElement("div");
    list.className = "popover";
    list.append(document.createElement("input"));
    document.body.append(list);
    expect(clearCommand(window as Window & typeof globalThis, document)).toBe(false);
    list.remove();
    found.value = "$ hola";
    expect(clearCommand(window as Window & typeof globalThis, document)).toBe(false);
    expect(found.value).toBe("$ hola");
  });

  it("goes again when the draft of LibreChat brings it back after the skill is marked, until the person writes", () => {
    vi.useFakeTimers();
    const found = box("$");
    guardBox(here, window.location.pathname);
    expect(found.value).toBe("");
    vi.advanceTimersByTime(1000);
    found.value = "$";                                         // the draft restored over the marked skill
    vi.advanceTimersByTime(200);
    expect(found.value).toBe("");
    found.value = "hola";                                      // the person writes: the guard ends
    vi.advanceTimersByTime(200);
    found.value = "$";
    vi.advanceTimersByTime(5000);
    expect(found.value).toBe("$");
  });

  it("ends when another skill is being marked, which writes its own $", () => {
    vi.useFakeTimers();
    const found = box("");
    let busy = false;
    guardBox(here, window.location.pathname, () => busy);
    busy = true;
    found.value = "$";
    vi.advanceTimersByTime(1000);
    expect(found.value).toBe("$");
  });

  it("ends when the frame leaves the conversation", () => {
    vi.useFakeTimers();
    const found = box("x");
    found.value = "";
    guardBox(here, "/another/");
    found.value = "$";
    vi.advanceTimersByTime(1000);
    expect(found.value).toBe("$");
  });
});
