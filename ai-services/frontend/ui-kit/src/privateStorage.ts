// What a page keeps in localStorage that is of the person and not of the browser: what somebody wrote and did not send (the drafts
// of the chat, services/chat). It is of the whole origin, so it stays for whoever comes next in the same browser. The page that keeps
// it says so (`keepFor`), with the person who is using it: what another one left goes first, also if their session only expired.
// Signing out (`forget`: the header of the shell, and that of the pages of Django, portal/static/sign-out.js) takes it away, without
// knowing whose keys they are. Not Clear-Site-Data, which would also take the theme and the conversations of who has no account
// (services/documents/frontend/src/history/), which are of the browser.

/** The person whose it is, and the beginnings of its keys: {"of": …, "keys": […]}. */
export const KEPT = "queve-private";

interface Kept { of: string; keys: string[] }

function read(): Kept | null {
  try {
    const found = JSON.parse(localStorage.getItem(KEPT) ?? "null") as Partial<Kept> | null;
    return found && typeof found.of === "string" && Array.isArray(found.keys) ? { of: found.of, keys: found.keys } : null;
  } catch {
    return null;
  }
}

function remove(keys: string[]): void {
  for (const key of Object.keys(localStorage)) if (keys.some((start) => start && key.startsWith(start))) localStorage.removeItem(key);
}

/** Before a page opens what keeps `keys` (their beginnings) for `person`: what is not known to be theirs goes. An empty person is
 *  nobody known, never the same as before. */
export function keepFor(person: string, keys: string[]): void {
  try {
    const kept = read();
    const same = person !== "" && kept?.of === person;
    if (!same) remove([...(kept?.keys ?? []), ...keys]);
    localStorage.setItem(KEPT, JSON.stringify({ of: person, keys: [...new Set([...(same ? kept.keys : []), ...keys])] }));
  } catch {
    // Without storage, nothing is kept.
  }
}

/** The person signs out: nothing of theirs stays. */
export function forget(): void {
  try {
    remove([...(read()?.keys ?? []), KEPT]);
  } catch {
    // Without storage, nothing was kept.
  }
}
