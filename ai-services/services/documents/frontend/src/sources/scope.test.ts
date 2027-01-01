import { describe, expect, it } from "vitest";
import { modeOf, only, searched, withMode, type Scope } from "./scope";

/** The boxes of before the modes: null, all; else the documents marked. */
function boxes(scope: number[] | null, all: number[], ids: number[], on: boolean): number[] | null {
  const next = new Set(scope ?? all);
  ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
  return all.every((d) => next.has(d)) ? null : all.filter((d) => next.has(d));
}

describe("the scope with modes", () => {
  it("is, with search and off, the boxes of the expert", () => {
    const all = [4, 1, 7, 2, 9];
    let random = 7;
    const next = () => (random = (random * 48271) % 2147483647) / 2147483647;
    for (let round = 0; round < 50; round++) {
      let modes: Scope = null;
      let old: number[] | null = null;
      for (let step = 0; step < 12; step++) {
        const ids = all.filter(() => next() < 0.4);
        const on = next() < 0.5;
        modes = withMode(modes, all, ids, on ? "search" : "off");
        old = boxes(old, all, ids, on);
        expect(searched(modes)).toEqual(old);
      }
    }
  });

  it("asks one document, and the others are left out", () => {
    const scope = only([1, 2, 3], [2]);
    expect(searched(scope)).toEqual([2]);
    expect(modeOf(scope, 1)).toBe("off");
    expect(modeOf(null, 1)).toBe("search");
    expect(withMode(scope, [1, 2, 3], [1, 3], "search")).toBeNull();
  });
});
