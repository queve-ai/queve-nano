// What a page loads (load.ts): an answer out of its time does not reach the page, what there was stays when asking again
// fails, and who waits for it knows.
import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "./api";
import { useLoad } from "./load";

/** Requests that the test answers when it wants, by what was asked. */
function server() {
  const asked: { what: string; answer: (found: string) => void; refuse: (cause: unknown) => void }[] = [];
  const load = (what: string) => new Promise<string>((answer, refuse) => { asked.push({ what, answer, refuse }); });
  return { asked, load };
}

describe("useLoad", () => {
  it("gives the answer of the last thing asked, although that of the one before comes later", async () => {
    const { asked, load } = server();
    const done = vi.fn();
    const page = renderHook(({ q }) => useLoad(() => load(q), q, { done }), { initialProps: { q: "uno" } });
    expect(page.result.current).toMatchObject({ data: null, loading: true, failed: "" });
    page.rerender({ q: "dos" });
    await act(async () => asked[1].answer("de dos"));
    await act(async () => asked[0].answer("de uno"));
    expect(page.result.current).toMatchObject({ data: "de dos", loading: false, answers: 1 });
    expect(done.mock.calls).toEqual([["de dos"]]);
  });

  it("nothing of a page that is gone", async () => {
    const { asked, load } = server();
    const done = vi.fn();
    const page = renderHook(() => useLoad(() => load("x"), "", { done }));
    page.unmount();
    await act(async () => asked[0].answer("tarde"));
    expect(done).not.toHaveBeenCalled();
  });

  it("asks again without forgetting what there was, also if it fails; and a good answer takes the error away", async () => {
    const { asked, load } = server();
    const { result } = renderHook(() => useLoad(() => load("x")));
    await act(async () => asked[0].answer("primera"));
    act(() => result.current.reload());
    expect(result.current).toMatchObject({ data: "primera", loading: true });
    await act(async () => asked[1].refuse(new ApiError("No se puede.", 409)));
    expect(result.current).toMatchObject({ data: "primera", failed: "No se puede.", loading: false });
    expect(result.current.error?.status).toBe(409);
    act(() => result.current.reload());
    await act(async () => asked[2].answer("segunda"));
    expect(result.current).toMatchObject({ data: "segunda", failed: "", answers: 2 });
  });

  it("refresh tells who waits for it that it failed, and not the page; and it does not fill its forms again", async () => {
    const { asked, load } = server();
    const done = vi.fn();
    const { result } = renderHook(() => useLoad(() => load("x"), "", { done }));
    await act(async () => asked[0].answer("primera"));
    let said = "";
    await act(async () => {
      const waiting = result.current.refresh().catch((cause: Error) => { said = cause.message; });
      asked[1].refuse(new Error("Sin red"));
      await waiting;
    });
    expect(said).toBe("Sin red");
    expect(result.current).toMatchObject({ data: "primera", failed: "" });
    await act(async () => {
      const waiting = result.current.refresh();
      asked[2].answer("segunda");
      await waiting;
    });
    expect(result.current.data).toBe("segunda");
    expect(done).toHaveBeenCalledTimes(1);
  });

  it("waits while there is nothing to ask for, and with fresh shows nothing of what was before", async () => {
    const { asked, load } = server();
    const page = renderHook(({ id }) => useLoad(id ? () => load(id) : null, id, { fresh: true }), { initialProps: { id: "" } });
    expect(asked).toHaveLength(0);
    expect(page.result.current.loading).toBe(false);
    page.rerender({ id: "a" });
    await act(async () => asked[0].answer("de a"));
    act(() => page.result.current.setData((now) => `${now} y más`));
    expect(page.result.current.data).toBe("de a y más");
    page.rerender({ id: "b" });
    await waitFor(() => expect(page.result.current).toMatchObject({ data: null, loading: true }));
  });
});
