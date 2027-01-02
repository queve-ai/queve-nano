// Vitest: the matchers of Testing Library, and what jsdom lacks.
import "@testing-library/jest-dom/vitest";
import "@queve/ui-kit/testing-dom";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

// The tests read the page in Spanish, with the texts of its catalogue.
document.documentElement.lang = "es";

afterEach(() => cleanup());

// findBy… and waitFor wait 5 s instead of 1: other tests run at once. Each test may take up to testTimeout
// (vite.config.ts).
configure({ asyncUtilTimeout: 5000 });
