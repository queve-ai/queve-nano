// The theme of queve in a page of React that owns <html> (theme.ts, docs/design/software-architecture.md, 2.10).
import { useCallback, useEffect, useState } from "react";
import { apply, initialTheme, KEY, remember, type ThemeChoice } from "./theme";

/** The theme of a page that owns <html>, followed while it is open (the system, and another tab that chooses).
 *  `chosen`: whether the page lets the person choose. */
export function useTheme(chosen = true): [ThemeChoice, (choice: ThemeChoice, keep?: boolean) => void] {
  const [choice, setChoice] = useState<ThemeChoice>(() => initialTheme(window.location.search, chosen));
  useEffect(() => {
    apply(choice);
    if (choice !== "system" || typeof window.matchMedia !== "function") return;
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    const listener = () => apply("system");
    query.addEventListener("change", listener);
    return () => query.removeEventListener("change", listener);
  }, [choice]);
  useEffect(() => {
    const listener = (event: StorageEvent) => {
      if (event.key === KEY) setChoice(initialTheme(window.location.search, chosen));
    };
    window.addEventListener("storage", listener);
    return () => window.removeEventListener("storage", listener);
  }, [chosen]);
  const change = useCallback((next: ThemeChoice, keep = true) => {
    setChoice(next);
    if (keep) remember(next);
  }, []);
  return [choice, change];
}
