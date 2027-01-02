// What every part of the app shares: the bootstrap data, the theme, and which side panels are
// open (docs/design/documents.md, 3.9).
import { createContext, useContext, useEffect, useState } from "react";
import type { Boot } from "./boot";
import type { FrameMode } from "./embed";
import type { ThemeChoice } from "@queve/ui-kit/theme";

export interface AppState {
  boot: Boot;
  /** Who uses the app changes only inside another web, when the person enters with their account. */
  setViewer?: (viewer: Boot["viewer"]) => void;
  theme: ThemeChoice;
  setTheme: (choice: ThemeChoice) => void;
  /** The drawer of the side bar, on a narrow screen. */
  sidebarOpen: boolean;
  setSidebarOpen: (open: boolean) => void;
  /** The side bar folded into a narrow strip, on a wide screen (remembered in the browser). */
  sidebarFolded: boolean;
  setSidebarFolded: (folded: boolean) => void;
  /** Inside the floating button of another web: how it is shown. */
  frameMode?: FrameMode;
}

export const AppContext = createContext<AppState | null>(null);

export function useApp(): AppState {
  const state = useContext(AppContext);
  if (!state) throw new Error("useApp outside the app");
  return state;
}

/** Whether the screen is narrow (the side bar is a drawer and the viewer a full sheet). */
export function useNarrow(width = 900): boolean {
  const query = `(max-width: ${width - 1}px)`;
  const [narrow, setNarrow] = useState(() => typeof window.matchMedia === "function" && window.matchMedia(query).matches);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const list = window.matchMedia(query);
    const listener = () => setNarrow(list.matches);
    list.addEventListener("change", listener);
    return () => list.removeEventListener("change", listener);
  }, [query]);
  return narrow;
}

/** Each view sets the title of the page (RD 1112/2018: the title says where one is). Empty: a
 *  view inside it sets it. */
export function useTitle(title: string): void {
  const { boot } = useApp();
  useEffect(() => {
    if (title) document.title = `${title} · ${boot.brand.name}`;
  }, [title, boot.brand.name]);
}
