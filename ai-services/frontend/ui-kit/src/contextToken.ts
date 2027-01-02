// The token of context of the person of the session in a project (docs/design/software-architecture.md, 2.5): what a
// shell gives each component as getToken(). Asked for with the session and its CSRF token (POST me/context-token) and
// kept until a little before it expires. The pages of queve give it to the app of the collections (src/app/page.ts) and
// the shell to the components of the services; the API of the services does not take the session. Inside another web
// (an own page of a service in a frame: ownPage.ts), with the grant that a window of queve gave the frame (grantTokens).

import { API, fetchAgain } from "./api";
import { t } from "./texts";

/** The seconds before it expires when it is asked for again. */
const MARGIN_MS = 30_000;

/** A token of context that was not given: its status (401, without the session or with a grant that expired). */
export class TokenError extends Error {
  status: number;

  /** `said`: what the platform answered, for a person who opens the link of a project that is not theirs. */
  constructor(status: number, said = "") {
    super(said || t("The context token could not be obtained ({0}).", status));
    this.status = status;
  }
}

async function saidIn(response: Response): Promise<string> {
  const body = (await response.json().catch(() => null)) as { error?: { message?: string } | string } | null;
  return (typeof body?.error === "string" ? body.error : body?.error?.message) ?? "";
}

/** The tokens asked for with `init` (the session, or a grant), each kept while it lasts. */
function tokens(init: RequestInit): () => Promise<string> {
  let held: { token: string; until: number } | null = null;
  let asking: Promise<string> | null = null;
  return async () => {
    if (held && held.until - MARGIN_MS > Date.now()) return held.token;
    asking ??= (async () => {
      try {
        // Asked again, it gives another token: nothing changes.
        const response = await fetchAgain(`${API}/me/context-token`, { method: "POST", ...init }, true);
        if (!response.ok) throw new TokenError(response.status, await saidIn(response));
        const data = (await response.json()) as { token: string; expires_in: number };
        held = { token: data.token, until: Date.now() + data.expires_in * 1000 };
        return data.token;
      } finally {
        asking = null;
      }
    })();
    return asking;
  };
}

/** Those of the session in a project. `service`: only on a platform whose tokens are of one service each (that of the services
 *  without queve: docs/design/platform-adapter.md, 6); those of queve are of the project. */
export function sessionTokens(project: string, csrf: string, service = ""): () => Promise<string> {
  return tokens({
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "X-Requested-With": "documents" },
    body: JSON.stringify(service ? { project, service } : { project }),
  });
}

/** The tokens of a frame, with the grant of the person for the project (portal/identity/frames.py): without the session,
 *  which a frame inside another web does not have. */
export function grantTokens(grant: string): () => Promise<string> {
  return tokens({
    credentials: "omit",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ grant }),
  });
}
