// The side bar, as in LibreChat: the logo, «New conversation», the sections of the assistant
// (registered by each module: documents, conversations…), «Manage» and the person.
import * as Dropdown from "@radix-ui/react-dropdown-menu";
import { LogIn, Monitor, Moon, Settings, SquarePen, Sun, UserRound, X } from "lucide-react";
import type { ReactNode } from "react";
import { useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { collectionOf } from "./boot";
import { useApp, useNarrow } from "./context";
import { loginInFrame } from "./embed";
import { navigate } from "./router";
import { FoldButton } from "./Shell";
import type { ThemeChoice } from "@queve/ui-kit/theme";
import { ReportLink } from "./report";
import { t } from "../texts";

export interface SidebarSection {
  id: string;
  title: string;
  content: ReactNode;
}

interface Props {
  sections: SidebarSection[];
  onNewConversation?: () => void;
}

const THEMES: { value: ThemeChoice; label: string; icon: ReactNode }[] = [
  { value: "system", label: t("As the system"), icon: <Monitor size={16} aria-hidden /> },
  { value: "light", label: t("Light"), icon: <Sun size={16} aria-hidden /> },
  { value: "dark", label: t("Dark"), icon: <Moon size={16} aria-hidden /> },
];

export function Sidebar({ sections, onNewConversation }: Props) {
  const { boot, theme, setTheme, setSidebarOpen } = useApp();
  const [problem, setProblem] = useState("");
  const narrow = useNarrow();
  const { viewer, mode } = boot;
  const collection = collectionOf(boot);
  const embed = mode === "embed";
  const accountInFrame = embed && Boolean(boot.embed?.login);
  // The own page has no header of queve (docs/design/documents.md, 3.2): the logo leads back to the project from here. In a
  // shell, that is the header of the shell.
  const brand = embed || viewer.anonymous || !boot.shell;
  // The person and their menu, in the web of another or without an account: in queve, the header of its other pages says who
  // is in, and the theme is that of the system.
  const person = embed || viewer.anonymous;
  // «My documents» and a notebook have no management of their own: their person adds, reviews and removes each
  // document where it is.
  const managed = viewer.manage && collection && collection.kind === "expert" && !embed;

  const enter = async () => {
    setProblem("");
    try {
      await loginInFrame(boot);        // the page paints the app again, with the person
    } catch (error) {
      setProblem(error instanceof ApiError || error instanceof Error ? error.message : t("You could not be signed in."));
    }
  };
  const leave = async () => {
    window.location.reload();          // the tokens of the frame live only in its memory
  };

  return (
    <div className="flex h-full min-h-0 flex-col gap-1 p-2 text-sm">
      {/* On a wide screen, the button that folds the bar, first, as in LibreChat. */}
      <div className={`flex items-center gap-1 ${narrow ? "justify-between px-2 py-2" : ""}`}>
          {narrow ? null : <FoldButton />}
          {brand ? (
            <a href={embed ? `${boot.project.url}experts/${collection?.id ?? ""}/` : boot.project.url}
               target={embed ? "_blank" : undefined} rel={embed ? "noopener" : undefined}
               className="flex items-center gap-2" aria-label={`${boot.brand.name}: ${boot.project.name}`}>
              <img src={boot.brand.icon} alt="" className="h-6 w-6" />
              <span className="text-base font-semibold">{boot.brand.name}</span>
            </a>
          ) : <span />}
          {narrow ? (
            <button type="button" onClick={() => setSidebarOpen(false)} aria-label={t("Close the menu")}
                    className="rounded-lg p-2 hover:bg-surface-hover">
              <X size={18} aria-hidden />
            </button>
          ) : null}
      </div>
      {onNewConversation ? (
        <button type="button" onClick={onNewConversation}
                className="flex items-center gap-2 rounded-lg px-3 py-2 text-left font-medium hover:bg-surface-hover">
          <SquarePen size={18} aria-hidden /> {t("New conversation")}
        </button>
      ) : null}
      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto py-2">
        {sections.map((section) => (
          <section key={section.id} aria-labelledby={`side-${section.id}`}>
            <h2 id={`side-${section.id}`} className="px-3 pb-1 text-xs font-semibold text-text-secondary">
              {section.title}
            </h2>
            {section.content}
          </section>
        ))}
      </div>
      <div className="flex flex-col gap-1 border-t border-border-light pt-2">
        {accountInFrame && viewer.anonymous ? (
          <button type="button" onClick={() => void enter()} className="flex items-center gap-2 rounded-lg px-3 py-2 text-left font-medium hover:bg-surface-hover">
            <LogIn size={18} aria-hidden /> {t("Sign in with your account")}
          </button>
        ) : null}
        {problem ? <p role="alert" className="px-3 text-xs text-text-destructive">{problem}</p> : null}
        {/* «Informar de un problema», with a manager of the incidents (docs/design/error-monitoring.md, 4.11). */}
        <ReportLink className="flex items-center gap-2 rounded-lg px-3 py-2 hover:bg-surface-hover">{t("Report a problem")}</ReportLink>
        {managed ? (
          <a href={`${boot.base}manage/`}
             onClick={(event) => { event.preventDefault(); setSidebarOpen(false); navigate(`${boot.base}manage/`); }}
             className="flex items-center gap-2 rounded-lg px-3 py-2 hover:bg-surface-hover">
            <Settings size={18} aria-hidden /> {t("Manage")}
          </a>
        ) : null}
        {person ? (
        <Dropdown.Root>
          <Dropdown.Trigger asChild>
            <button type="button" className="flex items-center gap-2 rounded-lg px-3 py-2 text-left hover:bg-surface-hover">
              <UserRound size={18} aria-hidden />
              <span className="truncate">{viewer.anonymous ? t("Without an account") : viewer.name}</span>
            </button>
          </Dropdown.Trigger>
          <Dropdown.Portal>
            <Dropdown.Content side="top" align="start" sideOffset={6}
                              className="z-50 min-w-[220px] rounded-xl border border-border-light bg-surface-dialog p-1 text-sm text-text-primary shadow-lg">
              <Dropdown.Label className="px-3 py-1.5 text-xs text-text-secondary">{t("Theme")}</Dropdown.Label>
              <Dropdown.RadioGroup value={theme} onValueChange={(value) => setTheme(value as ThemeChoice)}>
                {THEMES.map((item) => (
                  <Dropdown.RadioItem key={item.value} value={item.value}
                                      className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-surface-hover data-[state=checked]:font-semibold">
                    {item.icon} {item.label}
                  </Dropdown.RadioItem>
                ))}
              </Dropdown.RadioGroup>
              {accountInFrame ? (
                <>
                  <Dropdown.Separator className="my-1 h-px bg-border-light" />
                  <Dropdown.Item onSelect={() => void (viewer.anonymous ? enter() : leave())}
                                 className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-surface-hover">
                    <LogIn size={16} aria-hidden /> {viewer.anonymous ? t("Sign in with your account") : t("Sign out")}
                  </Dropdown.Item>
                </>
              ) : null}
              {viewer.anonymous && !embed ? (
                <>
                  <Dropdown.Separator className="my-1 h-px bg-border-light" />
                  <Dropdown.Item asChild>
                    <a href={viewer.loginUrl} className="flex items-center gap-2 rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-surface-hover">
                      <LogIn size={16} aria-hidden /> {t("Sign in with your account")}
                    </a>
                  </Dropdown.Item>
                </>
              ) : null}
              {!embed ? (
                <>
                  <Dropdown.Separator className="my-1 h-px bg-border-light" />
                  <Dropdown.Item asChild>
                    <a href={boot.project.url} className="flex items-center gap-2 rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-surface-hover">
                      {t("Back to the project «{0}»", boot.project.name)}
                    </a>
                  </Dropdown.Item>
                </>
              ) : null}
            </Dropdown.Content>
          </Dropdown.Portal>
        </Dropdown.Root>
        ) : null}
      </div>
    </div>
  );
}
