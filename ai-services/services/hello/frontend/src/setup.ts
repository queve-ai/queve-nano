// Vitest: the matchers of Testing Library, and a clean page after each test.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// The tests read the page in Spanish, with the texts of its catalogue.
document.documentElement.lang = "es";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
