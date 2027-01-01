import { beforeEach, describe, expect, it } from "vitest";
import { browserStore, clear } from "./browser";
import type { Conversation } from "./store";

const conversation = (id: string, updatedAt: number): Conversation =>
  ({ id, assistant: "", title: id, createdAt: 0, updatedAt, messages: [] });

beforeEach(() => clear());

describe("the store of the conversations in this browser", () => {
  it("keeps each collection apart", async () => {
    const one = browserStore("a1b2c3d4e5");
    const other = browserStore("f6e5d4c3b2");
    expect(await one.available()).toBe(true);
    await one.save(conversation("c1", 1));
    await one.save(conversation("c2", 2));
    await other.save(conversation("c3", 3));
    expect((await one.list()).map((c) => c.id)).toEqual(["c2", "c1"]);
    expect((await one.get("c1"))?.assistant).toBe("a1b2c3d4e5");
    expect(await one.get("c3")).toBeUndefined();
    await one.remove("c2");
    expect((await one.list()).map((c) => c.id)).toEqual(["c1"]);
    await one.clear();
    expect(await one.list()).toEqual([]);
    expect((await other.list()).map((c) => c.id)).toEqual(["c3"]);
  });
});
