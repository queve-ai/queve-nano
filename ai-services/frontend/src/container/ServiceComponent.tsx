// The component of a page of a service, mounted by its address.
import { useEffect, useState } from "react";
import { API_BASE, type QueveContext } from "@queve/ui-kit/context";
import { sessionTokens } from "@queve/ui-kit/context-token";
import type { QueveElement } from "@queve/ui-kit/element";
import type { Theme } from "@queve/ui-kit/theme";
import type { ProjectHead, ServicePage } from "./page";
import { texts } from "./texts";

const loaded = new Map<string, Promise<unknown>>();

/** The script of a component, once, and its styles. */
function load(page: ServicePage): Promise<unknown> {
  page.styles.forEach((href) => {
    if (document.querySelector(`link[rel=stylesheet][href="${CSS.escape(href)}"]`)) return;
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = href;
    document.head.append(link);
  });
  if (customElements.get(page.element)) return Promise.resolve();
  if (!loaded.has(page.script)) loaded.set(page.script, import(/* @vite-ignore */ page.script));
  return loaded.get(page.script)!;
}

/** The page of a service: its component, with its context (docs/design/software-architecture.md, 2.9) and the
 * parameters of its address as attributes. `tokens`: how it gets its tokens of context, for a platform where they are not those of the session in a
 * project (src/container/); the same function while the page is the same. `capabilities`:
 * those of that platform. */
export function ServiceComponent({ page, params, navigate, csrf, head, tokens, capabilities }: {
  page: ServicePage; params: Record<string, string>; navigate: (url: string) => void; csrf: string;
  head?: { project: Pick<ProjectHead["project"], "id" | "address" | "name"> } | null; tokens?: () => Promise<string>; capabilities?: string[];
}) {
  const [holder, setHolder] = useState<HTMLDivElement | null>(null);
  const [failed, setFailed] = useState("");
  const project = params.project ?? "";
  // The identifier of the project (that of the API and of the token of context), its address and its name, if the shell
  // has its header; if not, what the address says.
  const known = head ? { id: head.project.id, address: head.project.address ?? head.project.id, name: head.project.name }
    : { id: project };
  const described = JSON.stringify(known);
  const attributes = JSON.stringify([...Object.entries(page.attributes ?? {}),
    ...Object.entries(params).filter(([name]) => name !== "project")]);
  const has = capabilities && JSON.stringify(capabilities);
  useEffect(() => {
    if (!holder) return;
    let gone = false;
    let element: QueveElement | null = null;
    load(page).then(() => {
      if (gone) return;
      if (!customElements.get(page.element)) throw new Error(texts.undefinedElement(page.element));
      element = document.createElement(page.element) as QueveElement;
      (JSON.parse(attributes) as [string, string][]).forEach(([name, value]) => element!.setAttribute(name, value));
      const info = JSON.parse(described) as QueveContext["project"];
      const context: QueveContext = {
        project: info, theme: (document.documentElement.dataset.theme as Theme) || "light",
        language: document.documentElement.lang || "es", apiBase: API_BASE,
        getToken: tokens ?? sessionTokens(info.id, csrf), csrf, navigate,
        ...(has ? { capabilities: JSON.parse(has) as string[] } : {}),
      };
      element.context = context;
      holder.replaceChildren(element);
    }).catch((error: unknown) => setFailed(error instanceof Error ? error.message : String(error)));
    return () => {
      gone = true;
      element?.remove();
    };
  }, [holder, page, described, attributes, navigate, csrf, tokens, has]);
  if (failed) return <p className="error" role="alert">{texts.notOpened(failed)}</p>;
  return <div ref={setHolder} data-service={page.service} />;
}
