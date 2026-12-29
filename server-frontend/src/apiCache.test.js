import { beforeEach, describe, expect, it } from "vitest";

import {
  cacheKeyFor,
  clearClientCache,
  clearClientCachePrefix,
  getCacheGeneration,
  getCachedEntry,
  invalidateAfterMutation,
  noteServerEpoch,
  setCachedEntry,
} from "./apiCache.js";

describe("client cache generation", () => {
  beforeEach(() => {
    clearClientCache();
    noteServerEpoch("1.0");
  });

  it("bumps generation when the cache is cleared or a strategy save invalidates settings", () => {
    const start = getCacheGeneration();
    const key = cacheKeyFor("GET", "/cards/LTR/1");
    setCachedEntry(key, { priceStrategy: "avg" }, "etag", 60_000);

    clearClientCachePrefix("/settings");
    expect(getCacheGeneration()).toBeGreaterThan(start);
    expect(getCachedEntry(key)?.data?.priceStrategy).toBe("avg");

    const afterPrefix = getCacheGeneration();
    invalidateAfterMutation("/settings", "PATCH", { priceStrategy: "low" });
    expect(getCacheGeneration()).toBeGreaterThan(afterPrefix);

    const afterInvalidate = getCacheGeneration();
    clearClientCache();
    expect(getCacheGeneration()).toBeGreaterThan(afterInvalidate);
    expect(getCachedEntry(key)).toBeNull();
  });
});
