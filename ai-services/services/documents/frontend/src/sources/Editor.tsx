// The editor of the converted Markdown (CodeMirror 6, MIT). It says which page of the original
// is at the top of what is seen, by the marks <!-- page N --> of the conversion, so that the PDF
// next to it follows.
import { markdown } from "@codemirror/lang-markdown";
import { EditorState } from "@codemirror/state";
import { EditorView, basicSetup } from "codemirror";
import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";

const PAGE = /<!--\s*page\s+(\d+)\s*-->/g;

export function pageAt(text: string, position: number): number | null {
  let page: number | null = null;
  for (const match of text.slice(0, position).matchAll(PAGE)) page = Number(match[1]);
  return page;
}

const theme = EditorView.theme({
  "&": { color: "var(--text-primary)", backgroundColor: "var(--surface-primary)", height: "100%", fontSize: "0.85rem" },
  ".cm-content": { fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", caretColor: "var(--text-primary)" },
  ".cm-gutters": { backgroundColor: "var(--surface-secondary)", color: "var(--text-tertiary)", border: "none" },
  ".cm-activeLine, .cm-activeLineGutter": { backgroundColor: "color-mix(in srgb, var(--surface-hover) 50%, transparent)" },
  "&.cm-focused": { outline: "2px solid var(--ring-primary)" },
});

export interface EditorHandle {
  goToPage: (page: number) => void;
}

interface Props {
  value: string;
  editable: boolean;
  label: string;
  onChange: (value: string) => void;
  onPage: (page: number) => void;
}

export const Editor = forwardRef<EditorHandle, Props>(function Editor({ value, editable, label, onChange, onPage }, ref) {
  const parent = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const callbacks = useRef({ onChange, onPage });
  callbacks.current = { onChange, onPage };

  useEffect(() => {
    if (!parent.current) return;
    let timer = 0;
    let last: number | null = null;
    const editor = new EditorView({
      parent: parent.current,
      state: EditorState.create({
        doc: value,
        extensions: [
          basicSetup, markdown(), EditorView.lineWrapping, theme, EditorState.readOnly.of(!editable),
          EditorView.contentAttributes.of({ "aria-label": label }),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) callbacks.current.onChange(update.state.doc.toString());
          }),
          EditorView.domEventHandlers({
            scroll(_event, current) {
              clearTimeout(timer);
              timer = window.setTimeout(() => {
                const block = current.lineBlockAtHeight(current.scrollDOM.scrollTop);
                const page = pageAt(current.state.doc.sliceString(0, block.to), block.to);
                if (page && page !== last) {
                  last = page;
                  callbacks.current.onPage(page);
                }
              }, 200);
            },
          }),
        ],
      }),
    });
    view.current = editor;
    return () => {
      clearTimeout(timer);
      editor.destroy();
      view.current = null;
    };
    // The editor is made once per version; its text then lives in it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editable, label]);

  useImperativeHandle(ref, () => ({
    goToPage(page: number) {
      const editor = view.current;
      if (!editor) return;
      const text = editor.state.doc.toString();
      const found = [...text.matchAll(PAGE)].find((m) => Number(m[1]) === page);
      if (found?.index === undefined) return;
      editor.dispatch({ selection: { anchor: found.index }, effects: EditorView.scrollIntoView(found.index, { y: "start" }) });
    },
  }), []);

  return <div ref={parent} className="h-full min-h-[50vh] overflow-hidden rounded-xl border border-border-light" data-testid="markdown-editor" />;
});
