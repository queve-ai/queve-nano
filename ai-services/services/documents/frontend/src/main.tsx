// Entry of the app of the collections: it defines their components (app/elements.tsx), and mounts the one of the page.
// Django serves at every address of a collection the same minimal page, with the bootstrap JSON, and this script puts
// over it the component of its kind, with the context of the page and that JSON (the converted text of a public
// document, which the page also carries for the search engines, is replaced). In the minimal shell of the SDK
// (/sdk/shell/), the shell gets the context with a token of context and mounts the component, which asks the API for
// the rest. In an own page of a service (own-pages@1: the same page for everybody, which the service serves without the
// session; queve_service.pages), the node of the page says the component and its collection, and the component gets
// the token of context with the session of the portal and asks its bootstrap to the API (GET collections/{c}/app).
import { apply, initialTheme } from "@queve/ui-kit/theme";
import { readBoot, collectionOf, type Boot } from "./app/boot";
import { TAGS, type CollectionElement } from "./app/elements";
import { pageContext } from "./app/page";
import "./app/index.css";

function mountPage(boot: Boot): void {
  const theme = apply(initialTheme(window.location.search, boot.mode === "embed" || boot.viewer.anonymous));
  const root = document.getElementById("assistant-app");
  if (!root) return;
  const collection = collectionOf(boot);
  const element = document.createElement(TAGS[collection?.kind ?? "expert"]) as CollectionElement;
  element.boot = boot;
  if (collection) element.setAttribute("collection", collection.id);
  element.context = pageContext(boot, theme);
  root.replaceChildren(element);
}

const shell = document.getElementById("queve-shell");
const own = document.getElementById("queve-own-page");
if (shell) void import("@queve/ui-kit/shell").then(({ startShell }) => startShell(shell));
else if (own) void import("@queve/ui-kit/own-page").then(({ startOwnPage }) => startOwnPage(own));
else mountPage(readBoot());
