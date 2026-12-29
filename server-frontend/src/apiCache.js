import { getActiveProfileId } from "./utils/profileSession.js";

/** Kept until a mutation or server epoch clears it. Survives route changes. */
const SESSION_TTL_MS = Number.POSITIVE_INFINITY;

const DEFAULT_TTL_MS = SESSION_TTL_MS;

const TTL_BY_PREFIX = [
  ["/meta", 30_000],
  ["/prices/sync/status", 0],
];

const store = new Map();
let knownEpoch = null;
let cacheGeneration = 0;

function bumpCacheGeneration() {
  cacheGeneration += 1;
}

export function getCacheGeneration() {
  return cacheGeneration;
}

function ttlForPath(path) {
  for (const [prefix, ttl] of TTL_BY_PREFIX) {
    if (path.startsWith(prefix)) {
      return ttl;
    }
  }
  return DEFAULT_TTL_MS;
}

export function getKnownEpoch() {
  return knownEpoch;
}

/** Server epochs are opaque strings ("<catalog>.<profile>"); any change clears the cache. */
export function noteServerEpoch(epoch) {
  if (epoch == null || epoch === "") {
    return;
  }
  const next = String(epoch);
  if (knownEpoch !== null && knownEpoch !== next) {
    store.clear();
    bumpCacheGeneration();
  }
  knownEpoch = next;
}

export function getCachedEntry(cacheKey) {
  const entry = store.get(cacheKey);
  if (!entry) {
    return null;
  }
  if (Date.now() > entry.expiresAt) {
    store.delete(cacheKey);
    return null;
  }
  return entry;
}

export function setCachedEntry(cacheKey, data, etag, ttlMs) {
  store.set(cacheKey, {
    data,
    etag: etag || null,
    expiresAt: Date.now() + ttlMs,
    cachedAt: Date.now(),
  });
}

export function touchCachedEntry(cacheKey) {
  const entry = store.get(cacheKey);
  if (!entry) {
    return;
  }
  entry.expiresAt = Date.now() + ttlForPath(cachePathFromKey(cacheKey));
}

export function clearClientCache() {
  store.clear();
  bumpCacheGeneration();
}

export function clearClientCachePrefix(prefix) {
  for (const key of [...store.keys()]) {
    if (key.includes(prefix)) {
      store.delete(key);
    }
  }
  bumpCacheGeneration();
}

const MUTATION_PREFIXES = {
  "/settings": ["/settings", "/stats/", "/reports/", "/decks/", "/cards/", "/storage/"],
  "/storage/": ["/storage/", "/reports/", "/stats/"],
  "/manager/": ["/manager/", "/stats/", "/reports/", "/decks/", "/storage/"],
  "/decks/": ["/decks/", "/stats/"],
  "/prices/sync": () => clearClientCache(),
};

export function invalidateAfterMutation(path, method, body) {
  if (method !== "POST" && method !== "PATCH" && method !== "DELETE") {
    return;
  }
  if (path.startsWith("/prices/sync")) {
    clearClientCache();
    return;
  }
  if (path.startsWith("/settings") && method === "PATCH") {
    const keys = body && typeof body === "object" ? Object.keys(body) : [];
    if (keys.length === 1 && keys[0] === "priceStrategy") {
      clearClientCachePrefix("/settings");
      return;
    }
  }
  for (const [prefix, targets] of Object.entries(MUTATION_PREFIXES)) {
    if (!path.startsWith(prefix)) {
      continue;
    }
    if (typeof targets === "function") {
      targets();
      return;
    }
    for (const target of targets) {
      clearClientCachePrefix(target);
    }
    return;
  }
}

export function cacheKeyFor(method, path, profileId = getActiveProfileId()) {
  return `${profileId || "default"}|${method}:${path}`;
}

export function cachePathFromKey(cacheKey) {
  const request = cacheKey.includes("|") ? cacheKey.slice(cacheKey.indexOf("|") + 1) : cacheKey;
  return request.includes(":") ? request.slice(request.indexOf(":") + 1) : request;
}

export function clientTtlForPath(path) {
  return ttlForPath(path);
}
