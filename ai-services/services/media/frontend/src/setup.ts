// Vitest: the matchers of Testing Library, and a clean page after each test.
import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

// The tests read the page in Spanish, with the texts of its catalogue.
document.documentElement.lang = "es";

afterEach(() => cleanup());

// findBy… and waitFor wait 5 s instead of 1, as in the app of queve (frontend/src/test/setup.ts): the answers of these
// pages come after an estimate that waits for the person to stop typing.
configure({ asyncUtilTimeout: 5000 });
