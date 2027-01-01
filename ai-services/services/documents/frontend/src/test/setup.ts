// Vitest: the matchers of Testing Library, an IndexedDB in memory, and what jsdom lacks.
import "@testing-library/jest-dom/vitest";
import "@queve/ui-kit/testing-dom";
import "fake-indexeddb/auto";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

// The tests read the pages in Spanish, with the texts of their catalogues.
document.documentElement.lang = "es";

afterEach(() => cleanup());

// findBy… and waitFor wait 12 s instead of 1: the first render of a view that the app loads with lazy() makes Vite
// transform it, which takes more than 5 s with the whole battery at once (setup.test.tsx). Each test may take
// up to testTimeout (vite.config.ts).
configure({ asyncUtilTimeout: 12000 });
