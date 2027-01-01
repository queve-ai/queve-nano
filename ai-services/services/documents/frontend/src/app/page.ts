// The context of the component of a page of queve (main.tsx; docs/design/software-architecture.md, 2.9): the project and
// the theme of the page and, for whoever has an account, getToken() with the token of context of the project, which the
// page asks for with the session and its CSRF token (sessionTokens) and keeps while it lasts. The Governance gives it to
// a member with their role, to the administration (admin) and to anybody else as a visitor, who uses what is public
// (identity/context.holder). The app calls the API of the services only with it: the API no longer takes the session.
// Nobody, and the app inside another web (the session of its frame, embed.ts), without it.
import { sessionContext, type QueveContext } from "@queve/ui-kit/context";
import { sessionTokens } from "@queve/ui-kit/context-token";
import type { Theme } from "@queve/ui-kit/theme";
import type { Boot } from "./boot";

export function pageContext(boot: Boot, theme: Theme): QueveContext {
  const { project } = boot;
  const id = project.id ?? project.address;
  const context = sessionContext({ id, address: project.address, name: project.name }, boot.csrf, theme);
  return { ...context, getToken: boot.mode !== "embed" && !boot.viewer.anonymous ? sessionTokens(id, boot.csrf) : null };
}
