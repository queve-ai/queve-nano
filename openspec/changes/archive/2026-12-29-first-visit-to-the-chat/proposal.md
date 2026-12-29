# The first visit, when it is to the chat

## Why

In 0.9.0, a person who opens the platform for the first time, and starts with the chat, cannot sign in: some 4 seconds after the page of the sign-in opens, it loads again, deletes what they had
written, and hangs. Starting with the portal, it works.

LibreChat 0.8.9 installs a worker in the browser. When it starts, `sw-heal.js` asks every page of the same address, and loads again the ones that do not answer in a second and a half: it thinks that they
are old pages of the chat. The sign-in of Keycloak has the same address and does not answer. That load waits for the worker, and the worker waits for it.

The tests did not see it. They fill in the forms without running the code of the pages, and a program also types faster than the worker starts.

## What Changes

- The platform gives LibreChat its own `sw-heal.js`, that leaves alone the pages that are not of the chat: `/auth`, `/portal`, `/help` and `/grafana`.
- A test with Chromium makes the first visit as a person does, with the time that it takes to type a password. It fails without the change. It is the first one with a real browser, and the place for
  the next ones. Playwright (Apache-2.0) is only a dependency of the tests.

- **The log of the entry has no parameters of the addresses.** The same test found it: when the browser cancels the request that comes back from the sign-in, Caddy writes its address, with a code that
  can only be used once. The programs of the other tests never cancel it.

## Discarded

- **An empty `sw-heal.js`.** After an upgrade of the chat, the pages that people had open would stay broken.
- **To block the worker.** The chat uses it to load faster, and it would stay in the browsers that already have it.
- **Another address for the sign-in.** It would need another name and another certificate in each installation.

## Impact

The file has to be compared with the one of LibreChat in each new version. The fault should also be reported to its authors.
