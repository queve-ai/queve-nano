// The components of Documents (docs/design/documents.md, 3.10): the app of each kind of collection as an element of its
// own, <queve-expert>, <queve-notebook> and <queve-my-documents>, with the base of the components of @queve/ui-kit.
// Each one receives its context (@queve/ui-kit/context) and its collection (the attribute `collection`), and asks the
// API what it needs to be painted (GET collections/{c}/app). The pages of queve give it that already (`boot`, the
// bootstrap JSON of the page), so that nothing changes for whoever uses them; a <queve-expert> without a collection is
// a new expert.
import { StrictMode } from "react";
import { createRoot, type Root } from "react-dom/client";
import { API, ApiError, getJSON, setApiBase, setTokenSource } from "@queve/ui-kit/api";
import { offers, type QueveContext } from "@queve/ui-kit/context";
import { define, QueveElement } from "@queve/ui-kit/element";
import { start } from "@queve/ui-kit/errors";
import { App } from "./App";
import { collectionOf, type Boot, type CollectionKind } from "./boot";
import { ErrorBoundary } from "./ErrorBoundary";
import { setFrameLogin } from "./embed";
import { serviceOf } from "./report";
import { setLeave, toPrincipal } from "./router";
import { t } from "../texts";

/** The element of each kind of collection. */
export const TAGS: Record<CollectionKind, string> = {
  expert: "queve-expert", notebook: "queve-notebook", my_documents: "queve-my-documents",
};

const NAMES: Record<CollectionKind, string> = { expert: t("an expert"), notebook: t("a notebook"), my_documents: t("«My documents»") };

export abstract class CollectionElement extends QueveElement {
  static observedAttributes = ["collection"];
  protected abstract readonly kind: CollectionKind;
  /** The bootstrap data that the page already has: painted without asking for it. */
  boot: Boot | null = null;
  #root: Root | null = null;
  #asked = "";

  protected paint(context: QueveContext): void {
    setApiBase(context.apiBase);
    setTokenSource(context.getToken);
    setLeave(context.navigate);
    if (this.boot && !this.#asked) {
      // The bootstrap that the page already had (the minimal shell of the SDK, the pages of before).
      this.#root ??= createRoot(this);
      this.#show(this.boot);
      return;
    }
    // Asked again when its collection changes or the person enters (inside another web, after the window of queve:
    // a new context with its token), and painted from the start.
    const asked = this.#address(context);
    const key = `${asked}|${context.getToken ? "person" : "nobody"}`;
    if (key === this.#asked) return;
    this.#asked = key;
    if (!asked) {
      this.#root ??= createRoot(this);
      this.#fail(t("The collection is missing."));
      return;
    }
    setFrameLogin(context.login ?? null);
    getJSON<Boot>(asked)
      .then((boot) => {
        if (this.#asked !== key) return;
        // In an own page of the service, the address is the app's; in a shell, the shell's (its routes in memory).
        this.boot = { ...boot, shell: !this.closest("#queve-own-page"), priced: offers(context, "prices@1") };
        if (!this.boot.shell && boot.mode !== "embed") toPrincipal(boot.base);
        this.#root?.unmount();
        this.#root = createRoot(this);
        this.#show(this.boot);
      })
      .catch((error: unknown) => {
        if (this.#asked !== key) return;
        // Nobody, where only a person reads (a page of queve): to the login of queve, as the pages of before.
        if (error instanceof ApiError && !context.getToken && context.login && !this.hasAttribute("embed")) {
          void context.login();
          return;
        }
        this.#root ??= createRoot(this);
        this.#fail(error instanceof ApiError ? t("This collection cannot be opened: {0}", error.message) : String(error));
      });
  }

  /** What it asks the API for its bootstrap: that of its collection or, without one, that of the page of its project
   *  (a new expert, «My documents» of the person); inside another web, as the frame of the expert. */
  #address(context: QueveContext): string {
    const collection = this.getAttribute("collection") ?? "";
    const embed = this.hasAttribute("embed") ? "?embed=1" : "";
    if (collection) return `${API}/collections/${encodeURIComponent(collection)}/app${embed}`;
    const page = this.kind === "my_documents" ? "my_documents" : this.getAttribute("page") === "new" ? "new" : "";
    return page && context.project.id ? `${API}/projects/${encodeURIComponent(context.project.id)}/app?page=${page}` : "";
  }

  protected stop(): void {
    this.#root?.unmount();
    this.#root = null;
    this.#asked = "";
  }

  #show(boot: Boot): void {
    const kind = collectionOf(boot)?.kind ?? (boot.page === "new" ? "expert" : null);
    if (kind !== this.kind) {
      this.#fail(t("This collection is not {0}.", NAMES[this.kind]));
      return;
    }
    // Its errors to GlitchTip, if the portal says so (docs/design/error-monitoring.md, 4.4).
    start(boot.errors);
    this.#root?.render(
      <StrictMode>
        <ErrorBoundary service={serviceOf(boot)} expert={boot.collection?.id ?? boot.assistant?.id} form={boot.reportUrl}>
          <App boot={boot} />
        </ErrorBoundary>
      </StrictMode>,
    );
  }

  #fail(message: string): void {
    this.#root?.render(<p role="alert" className="p-6">{message}</p>);
  }
}

class ExpertElement extends CollectionElement {
  protected readonly kind = "expert";
}

class NotebookElement extends CollectionElement {
  protected readonly kind = "notebook";
}

class MyDocumentsElement extends CollectionElement {
  protected readonly kind = "my_documents";
}

define(TAGS.expert, ExpertElement);
define(TAGS.notebook, NotebookElement);
define(TAGS.my_documents, MyDocumentsElement);
