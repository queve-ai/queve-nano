// The app: the bootstrap data, the theme and the route decide what is shown.
import { lazy, Suspense, useCallback, useEffect, useMemo, useState, type ComponentType } from "react";
import { ExpertView } from "../expert/ExpertView";
import { setCsrf, setWidget } from "@queve/ui-kit/api";
import { toParent, type FrameMode } from "./embed";
import { collectionOf, type Boot, type CollectionKind } from "./boot";
import { AppContext } from "./context";
import { setMemoryRouting, useRoute, type Route } from "./router";
import { useTheme } from "@queve/ui-kit/use-theme";
import { t } from "../texts";

// The root of each kind of collection: what it composes over the common pieces (docs/design/documents.md,
// 3.9). «My documents» and the notebook, each in a chunk of its own.
const MyDocumentsView = lazy(() => import("../my_documents/MyDocumentsView"));
const NotebookView = lazy(() => import("../notebook/NotebookView"));

function MyDocumentsRoot({ route }: { route: Route }) {
  return (
    <Suspense fallback={<p className="p-6">{t("Loading…")}</p>}>
      <MyDocumentsView route={route} />
    </Suspense>
  );
}

function NotebookRoot({ route }: { route: Route }) {
  return (
    <Suspense fallback={<p className="p-6">{t("Loading the notebook…")}</p>}>
      <NotebookView route={route} />
    </Suspense>
  );
}

const ROOTS: Partial<Record<CollectionKind, ComponentType<{ route: Route }>>> = {
  expert: ExpertView, my_documents: MyDocumentsRoot, notebook: NotebookRoot,
};

// A new expert, only for who creates one: in a chunk of its own.
const ProjectView = lazy(() => import("../expert/ProjectView"));

export function App({ boot: initial }: { boot: Boot }) {
  const [boot, setBoot] = useState(initial);
  // The CSRF token, for the views of the page that are not of the API (the batches of «My documents», the session of
  // the frame inside another web): the API goes with the token of context of the page (page.ts) or without anybody.
  setCsrf(boot.csrf);
  setWidget(boot.mode === "embed");
  if (boot.mode === "embed") setMemoryRouting(boot.base + window.location.search);
  // In a shell, the address is the shell's: the routes of the app live in memory, as inside another web.
  else if (boot.shell) setMemoryRouting(boot.base);
  // The person chooses the theme only where the side bar has their menu (Sidebar.tsx).
  const [theme, setTheme] = useTheme(boot.mode === "embed" || initial.viewer.anonymous);
  useEffect(() => {
    if (boot.mode !== "embed") return;
    const origins = new Set(boot.embed?.origins ?? []);
    const listener = (event: MessageEvent) => {
      const data = event.data as { type?: string; version?: number; theme?: string; mode?: string } | null;
      if (!origins.has(event.origin) || event.source !== window.parent || data?.version !== 1) return;
      if (data.type === "queve:theme" && (data.theme === "light" || data.theme === "dark" || data.theme === "system")) {
        setTheme(data.theme, false);
      }
      if (data.type === "queve:mode" && (data.mode === "small" || data.mode === "full")) setFrameMode(data.mode);
    };
    window.addEventListener("message", listener);
    toParent(boot, "queve:ready");
    return () => window.removeEventListener("message", listener);
  }, [boot, setTheme]);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarFolded, setFolded] = useState(() => readFolded());
  const setSidebarFolded = useCallback((folded: boolean) => {
    setFolded(folded);
    try {
      localStorage.setItem(FOLDED_KEY, folded ? "1" : "0");
    } catch {
      // Without storage (a private window), it is only for this visit.
    }
  }, []);
  const [frameMode, setFrameMode] = useState<FrameMode>(null);
  const route = useRoute(boot.base, projectBase(boot));
  const collection = collectionOf(boot);
  const Root = collection ? ROOTS[collection.kind] : undefined;
  const state = useMemo(
    () => ({ boot, theme, setTheme: (choice: typeof theme) => setTheme(choice, boot.mode !== "embed"), sidebarOpen, setSidebarOpen,
             sidebarFolded, setSidebarFolded, frameMode,
             setViewer: (viewer: Boot["viewer"]) => setBoot((current) => ({ ...current, viewer })) }),
    [boot, theme, setTheme, sidebarOpen, sidebarFolded, setSidebarFolded, frameMode],
  );
  return (
    <AppContext.Provider value={state}>
      {Root ? (
        // A new person (entering with an account inside another web): the documents are asked again.
        <Root key={boot.viewer.anonymous ? "anonymous" : boot.viewer.name} route={route} />
      ) : collection ? (
        <NotHere />
      ) : boot.page === "new" ? (
        <Suspense fallback={<p className="p-6">{t("Loading…")}</p>}>
          <ProjectView />
        </Suspense>
      ) : (
        <NotHere />
      )}
    </AppContext.Provider>
  );
}

const FOLDED_KEY = "queve:sidebar-folded";

function readFolded(): boolean {
  try {
    return localStorage.getItem(FOLDED_KEY) === "1";
  } catch {
    return false;
  }
}

/** The address of the experts of the project, /p/<project>/experts/, where the documents of the
 *  other experts are (the viewer opens them too when the questions go to all of them). Only in an
 *  expert, and not inside another web, where only this expert is. */
export function projectBase(boot: Boot): string | undefined {
  if (boot.mode === "embed" || collectionOf(boot)?.kind !== "expert") return undefined;
  return boot.base.replace(/[^/]+\/$/, "");
}

function NotHere() {
  return (
    <main id="main" className="grid h-full place-items-center p-6 text-center text-text-secondary">
      <p>{t("This page is not in the application yet.")}</p>
    </main>
  );
}
