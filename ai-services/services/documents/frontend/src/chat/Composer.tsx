// The box of the question, as LibreChat's: it grows with the text, Enter sends and Shift+Enter
// breaks the line; «Search without AI» looks for fragments without the model.
import { ArrowUp, Search, Square } from "lucide-react";
import { forwardRef, useImperativeHandle, useRef, useState } from "react";
import { t } from "../texts";

export const MAX_QUESTION = 1000;

interface Props {
  placeholder: string;
  disabled: boolean;
  busy: boolean;
  canSearch: boolean;
  onAsk: (question: string) => void;
  onSearch: (query: string) => void;
  onStop: () => void;
}

export interface ComposerHandle {
  focus: () => void;
}

export const Composer = forwardRef<ComposerHandle, Props>(function Composer(
  { placeholder, disabled, busy, canSearch, onAsk, onSearch, onStop },
  ref,
) {
  const [text, setText] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  useImperativeHandle(ref, () => ({ focus: () => input.current?.focus() }), []);

  const grow = (el: HTMLTextAreaElement) => {
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  };
  const send = (kind: "ask" | "search") => {
    const value = text.trim();
    if (!value || busy || disabled) return;
    setText("");
    if (input.current) {
      input.current.value = "";
      grow(input.current);
    }
    if (kind === "ask") onAsk(value);
    else onSearch(value);
  };

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        send("ask");
      }}
      className="flex w-full flex-col rounded-3xl border border-border-medium bg-surface-chat px-3 py-2 shadow-sm focus-within:border-border-heavy"
    >
      <label htmlFor="question" className="sr-only">
        {t("Your question")}
      </label>
      <textarea
        id="question"
        ref={input}
        rows={1}
        maxLength={MAX_QUESTION}
        value={text}
        disabled={disabled}
        placeholder={placeholder}
        onChange={(event) => {
          setText(event.target.value);
          grow(event.target);
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            send("ask");
          }
        }}
        className="max-h-[200px] w-full resize-none bg-transparent px-1 py-2 text-base text-text-primary outline-none placeholder:text-text-tertiary disabled:cursor-not-allowed"
      />
      <div className="flex items-center justify-between gap-2">
        {canSearch ? (
          <button
            type="button"
            onClick={() => send("search")}
            disabled={disabled || busy || !text.trim()}
            className="flex items-center gap-1.5 rounded-full border border-border-light px-3 py-1.5 text-sm text-text-secondary hover:bg-surface-hover disabled:opacity-50"
          >
            <Search size={15} aria-hidden /> {t("Search without AI")}
          </button>
        ) : (
          <span />
        )}
        {busy ? (
          <button type="button" onClick={onStop} aria-label={t("Stop the answer")}
                  className="grid h-9 w-9 place-items-center rounded-full bg-text-primary text-surface-primary">
            <Square size={14} aria-hidden fill="currentColor" />
          </button>
        ) : (
          <button type="submit" disabled={disabled || !text.trim()} aria-label={t("Ask")}
                  className="grid h-9 w-9 place-items-center rounded-full bg-text-primary text-surface-primary disabled:opacity-30">
            <ArrowUp size={18} aria-hidden />
          </button>
        )}
      </div>
    </form>
  );
});
