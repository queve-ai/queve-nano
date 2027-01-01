import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useEffect, type ReactNode } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

// PDF.js does not draw in jsdom: a document of four pages, whose size is what this gives.
vi.mock("./pdf", () => ({ OPTIONS: {}, normal: (t: string) => t.trim(), load: vi.fn() }));
vi.mock("react-pdf", () => ({
  Document: function Document({ children, onLoadSuccess }: { children: ReactNode; onLoadSuccess: (pdf: unknown) => void }) {
    // eslint-disable-next-line react-hooks/exhaustive-deps
    useEffect(() => onLoadSuccess({ numPages: 4, getPage: async () => ({ getViewport: () => ({ width: 100, height: 141.4 }) }) }), []);
    return <div>{children}</div>;
  },
  Page: () => <span />,
}));

import PdfView from "./PdfView";

let resize: () => void;
let width: number;
const scrollTo = vi.fn();

beforeEach(() => {
  width = 232;
  scrollTo.mockClear();
  vi.stubGlobal("ResizeObserver", class {
    constructor(callback: () => void) { resize = callback; }
    observe() { resize(); }
    disconnect() {}
  });
  vi.stubGlobal("IntersectionObserver", class { observe() {} disconnect() {} });
  Element.prototype.scrollTo = scrollTo as never;
  // The layout: each page, below those before it, as wide as the panel (minus its margins).
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockImplementation(() => width);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockImplementation(function (this: HTMLElement) { return parseFloat(this.style.minHeight) || 0; });
  vi.spyOn(HTMLElement.prototype, "offsetTop", "get").mockImplementation(function (this: HTMLElement) {
    return (Number(this.dataset.page ?? 1) - 1) * (parseFloat(this.style.minHeight) || 0);
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const show = () => render(<PdfView url="/guia.pdf" page={null} boxes={[[3, 0.1, 0.5, 0.9, 0.6]]} fragment="" focusKey="1" />);
const last = () => (scrollTo.mock.calls.at(-1)![0] as { top: number }).top;

it("goes to the cited passage again when the panel reaches its width", async () => {
  show();
  await waitFor(() => expect(scrollTo).toHaveBeenCalled());
  width = 832;
  act(() => resize());
  await waitFor(() => expect(last()).toBeCloseTo(2.5 * 800 * 1.414 - 80, 0));   // the third page, at its half
});

it("does not move a person who has moved by themselves", async () => {
  show();
  await waitFor(() => expect(scrollTo).toHaveBeenCalled());
  fireEvent.wheel(screen.getByTestId("pdf-pages"));
  scrollTo.mockClear();
  width = 832;
  act(() => resize());
  expect(scrollTo).not.toHaveBeenCalled();
});

it("measures the pages from the panel that scrolls", async () => {
  show();
  expect(screen.getByTestId("pdf-pages")).toHaveClass("relative");
  await waitFor(() => expect(scrollTo).toHaveBeenCalled());
});
