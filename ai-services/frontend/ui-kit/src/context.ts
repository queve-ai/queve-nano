// The contract between a component of a service and the page that mounts it (docs/design/software-architecture.md,
// 2.9): the shell of queve, the minimal shell of the SDK, a page of Django of queve or another web. The component
// receives this context, and nothing more; it asks the API of its service for the rest.

import type { Theme } from "./theme";

export interface QueveContext {
  /** The project: its identifier (that of the API and of the token of context) and, if the page knows them, its
   *  address (/p/<address>/) and its name. */
  project: { id: string; address?: string; name?: string };
  /** The theme in force, which the page marks in data-theme of <html> (the one theme of queve, theme.ts). */
  theme: Theme;
  /** The language of the interface ("es"). */
  language: string;
  /** The base of the API of the service, /api/queve/v1. */
  apiBase: string;
  /** The token of context of the person in the project (docs/design/software-architecture.md, 2.5), asked for each
   *  request: the page keeps it until it expires. null: without it, what is public, as anybody (nobody, or a person
   *  who is not a member of the project), or the session of the frame of the app inside another web. */
  getToken: (() => Promise<string>) | null;
  /** The CSRF token of the session of the page: to ask for the token of context, and for the views of the page that
   *  are not of the API. */
  csrf?: string;
  /** Go to another page of queve, out of the component. */
  navigate: (url: string) => void;
  /** For nobody, how to enter with an account, if the page knows it (an own page of a service: ownPage.ts): in queve,
   *  the login of queve; inside another web, a window of queve, after which the page gives the component a new context
   *  with its token. */
  login?: () => Promise<void>;
  /** What the platform has of the optional parts of the contract («jobs@1», «prices@1»…: queve_service.capabilities), when it is
   *  not queve, which has them all and does not say them. A page asks for one with `offers`. */
  capabilities?: string[];
}

/** Whether the platform has an optional part of the contract: what needs one that is not there is not shown, instead of failing. */
export function offers(context: QueveContext, capability: string): boolean {
  return context.capabilities?.includes(capability) ?? true;
}

/** The web of the guides of queve (/help/), which only queve has: elsewhere, `offers` says no, and a page does not link it. */
export const GUIDES = "guides";

export const API_BASE = "/api/queve/v1";

/** The context of a page of queve with its session, without the token (the page adds it for whoever gets it). */
export function sessionContext(project: QueveContext["project"], csrf: string, theme: Theme): QueveContext {
  return {
    project, theme, csrf, language: document.documentElement.lang || "en", apiBase: API_BASE, getToken: null,
    navigate: (url) => window.location.assign(url),
  };
}
