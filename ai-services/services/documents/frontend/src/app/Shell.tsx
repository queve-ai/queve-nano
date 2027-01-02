// The frame of the app, as in LibreChat: the side bar on the left, the conversation in the
// centre and, when it is open, the viewer on the right (docs/design/documents.md, 3.2). On a
// narrow screen the side bar is a drawer and the right panel a sheet over the whole screen; on a
// wide one it folds into a strip, with the same button as LibreChat.
import * as Dialog from "@radix-ui/react-dialog";
import type { ReactNode } from "react";
import { Group, Panel, Separator } from "react-resizable-panels";
import { useApp, useNarrow } from "./context";
import { SidebarIcon } from "./icons";
import { ServiceNotices } from "./report";
import { t } from "../texts";

interface Props {
  sidebar: ReactNode;
  /** What the folded side bar keeps under the button that unfolds it (icon buttons). */
  rail?: ReactNode;
  children: ReactNode;
  /** The right panel (the viewer), or nothing. */
  aside?: ReactNode;
  asideLabel?: string;
  onCloseAside?: () => void;
  /** The right panel over the whole app, without the side bar and the conversation (the viewer
   *  enlarged; on a phone it is already over the whole screen). */
  asideOnly?: boolean;
  /** Its starting width (the viewer, half; the panel «Studio» of a notebook, less). */
  asideSize?: string;
  /** What the side bar is, for the screen readers. */
  sidebarLabel?: string;
}

/** The button that folds the side bar into a strip and unfolds it, with LibreChat's icon. */
export function FoldButton() {
  const { sidebarFolded, setSidebarFolded } = useApp();
  const label = sidebarFolded ? t("Open the side bar") : t("Close the side bar");
  return (
    <button type="button" onClick={() => setSidebarFolded(!sidebarFolded)} aria-label={label} title={label}
            aria-expanded={!sidebarFolded} data-testid="fold-sidebar"
            className="grid h-9 w-9 shrink-0 place-items-center rounded-lg text-text-primary hover:bg-surface-hover">
      <SidebarIcon size={20} />
    </button>
  );
}

export function Shell({ sidebar, rail, children, aside, asideLabel = t("Viewer"), onCloseAside, asideOnly = false,
                       asideSize = "50%", sidebarLabel = t("Expert") }: Props) {
  const { sidebarOpen, setSidebarOpen, sidebarFolded } = useApp();
  const narrow = useNarrow();

  if (asideOnly && aside && !narrow) {
    return (
      <div className="flex h-full bg-presentation text-text-primary">
        <aside aria-label={asideLabel} className="flex h-full min-h-0 w-full flex-col bg-surface-primary">
          {aside}
        </aside>
      </div>
    );
  }

  if (narrow) {
    return (
      <div className="flex h-full flex-col bg-presentation text-text-primary">
        <Dialog.Root open={sidebarOpen} onOpenChange={setSidebarOpen}>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-black/40" />
            <Dialog.Content
              className="fixed inset-y-0 left-0 z-50 flex w-[min(320px,85vw)] flex-col bg-surface-primary-alt shadow-xl outline-none"
              aria-describedby={undefined}
            >
              <Dialog.Title className="sr-only">{t("Menu")}</Dialog.Title>
              {sidebar}
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
        <main className="flex min-h-0 flex-1 flex-col" id="main">
          <ServiceNotices />
          {children}
        </main>
        <Dialog.Root open={Boolean(aside)} onOpenChange={(open) => !open && onCloseAside?.()}>
          <Dialog.Portal>
            <Dialog.Content
              className="fixed inset-0 z-50 flex flex-col bg-surface-primary outline-none"
              aria-describedby={undefined}
            >
              <Dialog.Title className="sr-only">{asideLabel}</Dialog.Title>
              {aside}
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      </div>
    );
  }

  return (
    <div className="flex h-full bg-presentation text-text-primary">
      {sidebarFolded ? (
        // Folded, as in LibreChat: a strip with the button that unfolds it and the actions of the bar.
        <nav aria-label={sidebarLabel} className="flex w-[52px] shrink-0 flex-col items-center gap-1 border-r border-border-light bg-surface-primary-alt py-2">
          <FoldButton />
          {rail}
        </nav>
      ) : null}
      {/* Hidden, not removed, while folded: what was unfolded or being written in it stays. */}
      <nav aria-label={sidebarLabel} hidden={sidebarFolded}
           className="flex w-[260px] shrink-0 flex-col border-r border-border-light bg-surface-primary-alt [&[hidden]]:hidden">
        {sidebar}
      </nav>
      <Group orientation="horizontal" className="min-w-0 flex-1">
        <Panel id="center" minSize={360}>
          <main className="flex h-full min-h-0 flex-col" id="main">
            <ServiceNotices />
            {children}
          </main>
        </Panel>
        {aside ? (
          <>
            <Separator className="w-1.5 bg-border-light transition-colors hover:bg-border-heavy data-[separator=active]:bg-border-heavy" />
            <Panel key={asideSize} id="aside" defaultSize={asideSize} minSize={320}>
              <aside aria-label={asideLabel} className="flex h-full min-h-0 flex-col bg-surface-primary">
                {aside}
              </aside>
            </Panel>
          </>
        ) : null}
      </Group>
    </div>
  );
}
