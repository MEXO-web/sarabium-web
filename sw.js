/* Sarabium offline cache.
 *
 * Build directories (/b/<hash>/...) never change once published, so they are
 * cache-first and are what makes the game playable with no network at all.
 * Everything else - the stable entry page and the root asset copies - is
 * network-first, so a new deploy is picked up the moment there is a connection
 * and the last good copy is served when there is not. build.json is never
 * cached: it is the pointer to the newest build.
 *
 * RETENTION. Only the two most recently navigated builds are kept. Keeping one
 * would be enough in theory and dangerous in practice: if the entry page sends
 * him to a newer build that then fails to finish caching (no network, a killed
 * tab), deleting the outgoing build would leave him with nothing cached at all.
 * Keeping the outgoing build until the incoming one is the current one means a
 * failed navigation still lands on a build that works. The older ones are
 * dropped on the next navigation, so the cache settles at about 30 MB instead
 * of growing with every publish.
 */
const CACHE = 'sarabium-2';
const BUILD_DIR = /\/b\/[0-9a-f]{6,}\//;
const BUILD_PAGE = /\/b\/[0-9a-f]{6,}\/index\.html$/;
const BUILD_NAV = /\/b\/([0-9a-f]{6,})\/(?:index\.html)?$/;
const KEEP_BUILDS = 2;

self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

function cacheable(res) {
  return !!res && res.status === 200 && res.type !== 'opaque' && !res.headers.get('Content-Range');
}

async function remember(request, response) {
  if (!cacheable(response)) return;
  try {
    const cache = await caches.open(CACHE);
    await cache.put(request, response.clone());
  } catch (err) {
    /* quota or an unreadable body: the network copy still went through */
  }
}

/* Offline, the newest build in the cache is the one to play, even if the entry
   page has since pointed at a newer build that was never downloaded. */
async function newestCachedBuildPage() {
  const cache = await caches.open(CACHE);
  const keys = await cache.keys();
  const pages = keys.filter((r) => BUILD_PAGE.test(new URL(r.url).pathname));
  if (!pages.length) return undefined;
  return cache.match(pages[pages.length - 1]);
}

/* Bookkeeping for retention. The order of navigated builds lives in the cache
   itself under a synthetic key that nothing ever requests. */
function stateKey() {
  return new Request(new URL('./__sarabium_builds', self.registration.scope).href);
}

async function noteBuild(hash) {
  const cache = await caches.open(CACHE);
  let order = [];
  let seeded = false;
  try {
    const res = await cache.match(stateKey());
    if (res) {
      order = await res.json();
      seeded = true;
    }
  } catch (err) {
    seeded = false;
  }
  if (!Array.isArray(order)) {
    order = [];
    seeded = false;
  }
  order = [hash].concat(order.filter((h) => h !== hash)).slice(0, KEEP_BUILDS);
  await cache.put(stateKey(), new Response(JSON.stringify(order), {
    headers: { 'Content-Type': 'application/json' }
  }));

  /* First run after this patch: the cache already holds builds this worker
     never saw navigate. Prune nothing yet, only start the bookkeeping. */
  if (!seeded) return;

  const keep = new Set(order);
  for (const request of await cache.keys()) {
    const match = new URL(request.url).pathname.match(BUILD_DIR);
    if (match && !keep.has(match[1])) await cache.delete(request);
  }
}

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.endsWith('/build.json')) return;

  /* b/latest/ is what the entry page asks for when it cannot read build.json.
     It resolves to the newest build this worker actually holds, so an offline
     start lands on a build that exists instead of a hash nobody downloaded. */
  if (request.mode === 'navigate' && /\/b\/latest\/?$/.test(url.pathname)) {
    event.respondWith((async () => {
      const hit = await newestCachedBuildPage();
      if (hit) return hit;
      return new Response('<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><body style="font:16px/1.5 system-ui;padding:24px"><p>Sarabium is offline and nothing is cached yet.</p><p>Connect to the internet and reload.</p>', { status: 200, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
    })());
    return;
  }

  if (request.mode === 'navigate') {
    const nav = url.pathname.match(BUILD_NAV);
    if (nav) event.waitUntil(noteBuild(nav[1]));
  }

  if (BUILD_DIR.test(url.pathname)) {
    event.respondWith((async () => {
      const hit = await caches.match(request);
      if (hit) return hit;
      try {
        const res = await fetch(request);
        await remember(request, res);
        return res;
      } catch (err) {
        if (request.mode === 'navigate') {
          const fallback = await newestCachedBuildPage();
          if (fallback) return fallback;
        }
        throw err;
      }
    })());
    return;
  }

  event.respondWith((async () => {
    try {
      const res = await fetch(request);
      await remember(request, res);
      return res;
    } catch (err) {
      const hit = await caches.match(request);
      if (hit) return hit;
      if (request.mode === 'navigate') {
        const page = await caches.match(new URL('./index.html', self.registration.scope).href);
        if (page) return page;
      }
      throw err;
    }
  })());
});
