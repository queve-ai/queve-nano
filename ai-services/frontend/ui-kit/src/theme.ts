// The theme of queve, one for every interface (docs/design/software-architecture.md, 2.10): light or dark, that of the
// system unless the person chose one. The same rule as the pages of the portal (config/site/theme.js), which do not
// load this module because they paint before any script of the build:
// - the choice is kept in the browser under one key, "queve-theme" ("light" or "dark"; choosing the theme of the
//   system forgets it), whichever page made it;
// - the theme in force is the attribute data-theme of <html>, always "light" or "dark" (with the system, the one of
//   the system, followed while the page is open), and the CSS reads only it: the variant dark of Tailwind, the tokens
//   of the app (src/app/tokens.css) and the header of queve (portal/static/page-bar.css);
// - ?theme=light or dark in the address of an embedding, or the message queve:theme of the web that embeds it,
//   choose it for that page without keeping it.
// LibreChat keeps its own class and key, and the window of the chat (services/chat/frontend/src/chat_attach/) gives it this
// choice before it starts.
// Without React: the page of the chat and the window of the chat load it; the hook of the app is in useTheme.ts.

export type ThemeChoice = "system" | "light" | "dark";
export type Theme = "light" | "dark";

export const KEY = "queve-theme";
/** The key of the menu of the app before 12/2026: read only where the page lets the person choose, if there is no
 *  other choice, and forgotten at the next one. */
const LEGACY = "queve.assistant.theme";

function read(key: string): ThemeChoice {
  try {
    const value = localStorage.getItem(key);
    return value === "light" || value === "dark" ? value : "system";
  } catch {
    return "system";
  }
}

/** The theme chosen for this page: ?theme=, or the choice kept in the browser. `chosen`: whether the page lets the
 *  person choose (the menu of the side bar of the app), where the choice of before 12/2026 still counts. */
export function initialTheme(search = window.location.search, chosen = true): ThemeChoice {
  const asked = new URLSearchParams(search).get("theme");
  if (asked === "light" || asked === "dark") return asked;
  const kept = read(KEY);
  return kept === "system" && chosen ? read(LEGACY) : kept;
}

function prefersDark(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches;
}

/** The theme in force for a choice. */
export function resolve(choice: ThemeChoice): Theme {
  return choice === "dark" || (choice === "system" && prefersDark()) ? "dark" : "light";
}

/** Marks <html> (or `root`) with the theme in force. */
export function apply(choice: ThemeChoice, root: HTMLElement = document.documentElement): Theme {
  const theme = resolve(choice);
  root.setAttribute("data-theme", theme);
  root.style.colorScheme = theme;
  return theme;
}

/** Keeps the choice in the browser, as the button of the header of queve does: the system, by forgetting it. */
export function remember(choice: ThemeChoice): void {
  try {
    if (choice === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, choice);
    localStorage.removeItem(LEGACY);
  } catch {
    /* private browsing: only for this page */
  }
}
