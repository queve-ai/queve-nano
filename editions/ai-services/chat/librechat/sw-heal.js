/* This is sw-heal.js of LibreChat 0.8.9 (MIT), with two more lines, the ones of OTHERS. The original one loads
 * again every page of the same address that does not answer it, also the sign-in, the portal and
 * the dashboards, which are not of the chat: it deletes what a person is typing there, and hangs.
 *
 * Runs inside the generated service worker via workbox `importScripts`.
 * When a new build's worker activates, pages served from a previous build
 * can no longer load their hashed chunks (the old precache is purged) and
 * carry no recovery code of their own — the worker is the only code path
 * stale clients fetch fresh. Ping every window client; reload the ones
 * that cannot answer. */
const PING_TYPE = 'LC_SW_PING';
const PONG_TYPE = 'LC_SW_PONG';
const PONG_TIMEOUT_MS = 1500;
const OTHERS = /^\/(auth|portal|start|help|grafana)(\/|$)/;

const pendingPongs = new Map();

self.addEventListener('message', (event) => {
  if (!event.data || event.data.type !== PONG_TYPE || !event.source) {
    return;
  }
  const resolvePong = pendingPongs.get(event.source.id);
  if (resolvePong) {
    pendingPongs.delete(event.source.id);
    resolvePong(true);
  }
});

function pingClient(client) {
  return new Promise((resolve) => {
    pendingPongs.set(client.id, resolve);
    setTimeout(() => {
      if (pendingPongs.delete(client.id)) {
        resolve(false);
      }
    }, PONG_TIMEOUT_MS);
    client.postMessage({ type: PING_TYPE });
  });
}

async function reloadUnresponsiveClients() {
  await self.clients.claim();
  const windowClients = await self.clients.matchAll({
    type: 'window',
    includeUncontrolled: true,
  });
  const topLevelClients = windowClients.filter((client) => client.frameType !== 'nested');
  await Promise.all(
    topLevelClients.map(async (client) => {
      if (OTHERS.test(new URL(client.url).pathname)) return;
      const responsive = await pingClient(client);
      if (responsive) {
        return;
      }
      try {
        await client.navigate(client.url);
      } catch {
        /* client closed or no longer controllable */
      }
    }),
  );
}

self.addEventListener('activate', (event) => {
  event.waitUntil(reloadUnresponsiveClients());
});
