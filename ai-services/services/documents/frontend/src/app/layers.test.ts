import { describe, expect, it } from "vitest";

// The sources of the app, to read their imports.
const found = import.meta.glob<string>("../**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true });
// By their folder under src/ (Vite names those of this folder ./x).
const sources = Object.fromEntries(Object.entries(found).map(([path, text]) => [path.replace(/^\.\//, "../app/").slice(3), text]));

const imports = (text: string) => [...text.matchAll(/(?:from|import\(?)\s*"(\.[^"]*)"/g)].map(([, imported]) => imported);

describe("the common base", () => {
  it("does not import what is only of a kind: only App.tsx chooses the root", () => {
    const own = /^(expert|notebook|my_documents)\//;
    const wrong = Object.entries(sources)
      .filter(([path]) => !own.test(path) && path !== "app/App.tsx" && !path.startsWith("test/"))
      .filter(([, text]) => /(?:from|import\(?)\s*"(?:\.\.\/)+(?:expert|notebook|my_documents)\//.test(text))
      .map(([path]) => path);
    expect(Object.keys(sources).length).toBeGreaterThan(30);
    expect(wrong).toEqual([]);
  });
});

// Another module (page.js, <queve-experts>), which the shell of queve mounts: without the app nor its styles.
describe("the lists of the experts and the notebooks (lists/)", () => {
  it("import only @queve/ui-kit and themselves, and the app nothing of them", () => {
    const ofLists = (path: string) => path === "page.ts" || path.startsWith("lists/");
    const wrong = Object.entries(sources)
      .filter(([path]) => !path.includes(".test."))
      .filter(([path, text]) => imports(text).filter((imported) => !imported.endsWith("/schemas"))      // only types: nothing is loaded
        .some((imported) => /^\/(lists\/|page$)/.test(new URL(imported, `https://src/${path}`).pathname) !== ofLists(path)))
      .map(([path]) => path);
    expect(Object.keys(sources).filter(ofLists).length).toBeGreaterThan(3);
    expect(wrong).toEqual([]);
  });
});
