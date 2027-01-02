// The text of an answer: Markdown (GitHub flavour and formulas), with the citations [n] as pills.
// The links of the answer open in a new tab; nothing of the answer runs as HTML. KaTeX, which
// weighs as much as the rest of the app, is loaded only when an answer has formulas.
import { useEffect, useMemo, useState } from "react";
import ReactMarkdown, { defaultUrlTransform, type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import { Citation } from "./Citation";
import type { Source } from "./types";

const CITE = /\[(\d+(?:\s*,\s*\d+)*)\]/g;
const MATH = /\$|\\\(|\\\[/;

type Plugins = NonNullable<Parameters<typeof ReactMarkdown>[0]["rehypePlugins"]>;
let mathPlugins: Plugins | null = null;
let loadingMath: Promise<void> | null = null;

function loadMath(): Promise<void> {
  loadingMath ??= Promise.all([import("rehype-katex"), import("katex/dist/katex.min.css")]).then(([katex]) => {
    mathPlugins = [katex.default];
  });
  return loadingMath;
}

/** [1] and [1, 2] become links cite:1 that the component of the links paints as pills; only
 *  the numbers that are sources, and never inside code. */
export function linkCitations(text: string, sources: Source[]): string {
  const known = new Set(sources.map((s) => s.n));
  return text
    .split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/)
    .map((part, i) =>
      i % 2 === 1
        ? part
        : part.replace(CITE, (whole, list: string) => {
            const numbers = list.split(/\s*,\s*/).map(Number);
            if (!numbers.every((n) => known.has(n))) return whole;
            return numbers.map((n) => `[${n}](cite:${n})`).join("");
          }),
    )
    .join("");
}

/** `cited`: the sources that the answer cites, among which «citation n of m» moves in the viewer. */
export function Markdown({ text, sources = [], cited }: { text: string; sources?: Source[]; cited?: Source[] }) {
  const needsMath = MATH.test(text);
  const [, loaded] = useState(0);
  useEffect(() => {
    if (needsMath && !mathPlugins) void loadMath().then(() => loaded((n) => n + 1));
  }, [needsMath]);
  // Stable while the sources do not change: otherwise each new piece of the answer would mount
  // its citations again (and close the card of the one under the pointer).
  const components: Components = useMemo(() => {
    const byNumber = new Map(sources.map((s) => [s.n, s]));
    return {
      a({ href, children }) {
        if (href?.startsWith("cite:")) {
          const source = byNumber.get(Number(href.slice(5)));
          return source ? <Citation source={source} all={cited?.length ? cited : sources} /> : <>{children}</>;
        }
        return (
          <a href={href} target="_blank" rel="noopener noreferrer">
            {children}
          </a>
        );
      },
    };
  }, [sources, cited]);
  return (
    <div className="prose-chat">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={needsMath && mathPlugins ? mathPlugins : []}
        components={components}
        urlTransform={(url) => (url.startsWith("cite:") ? url : defaultUrlTransform(url))}
      >
        {linkCitations(text, sources)}
      </ReactMarkdown>
    </div>
  );
}
