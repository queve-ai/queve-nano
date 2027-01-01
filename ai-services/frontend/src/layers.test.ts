import { describe, expect, it } from "vitest";

// The sources of @queve/ui-kit (ui-kit/src), by their name.
const kit = import.meta.glob<string>("../ui-kit/src/**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true });

describe("@queve/ui-kit", () => {
  it("imports nothing of the app: every interface of queve can use it, those of the services too", () => {
    const wrong = Object.entries(kit)
      .filter(([, text]) => /(?:from|import\(?)\s*"(?:\.\.\/)+src\//.test(text))
      .map(([path]) => path);
    expect(Object.keys(kit).length).toBeGreaterThan(4);
    expect(wrong).toEqual([]);
  });
});
