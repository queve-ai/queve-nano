// What jsdom lacks in some tests, one test at a time: leaving the app for another page, and a place for the
// rejections that the app does not handle (Vitest fails the whole run on them).
import { vi, type Mock } from "vitest";

/** window.location.assign, which jsdom does not implement (it does not navigate): the addresses it is given. The
 *  rest of the location is that of jsdom, so the router still reads it. vi.unstubAllGlobals() puts it back. */
export function stubAssign(): Mock<(url: string) => void> {
  const real = window.location;
  const assign = vi.fn<(url: string) => void>();
  vi.stubGlobal("location", new Proxy({}, {
    get: (_target, name) => {
      if (name === "assign") return assign;
      const value = Reflect.get(real, name);
      return typeof value === "function" ? value.bind(real) : value;
    },
  }));
  return assign;
}

/** The rejections that nobody handles while `run` lasts (and a moment after, when Node reports them), instead of
 *  failing the run: for the tests that show that a screen does not handle an error of the API. */
export async function unhandledRejections(run: () => Promise<void>): Promise<unknown[]> {
  const found: unknown[] = [];
  const others = process.listeners("unhandledRejection");
  const mine = (reason: unknown) => void found.push(reason);
  process.removeAllListeners("unhandledRejection");
  process.on("unhandledRejection", mine);
  try {
    await run();
  } finally {
    await new Promise((resolve) => setTimeout(resolve, 50));
    process.off("unhandledRejection", mine);
    others.forEach((listener) => process.on("unhandledRejection", listener));
  }
  return found;
}
