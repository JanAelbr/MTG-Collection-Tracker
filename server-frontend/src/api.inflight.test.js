import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest } from "./api.js";
import {
  cacheKeyFor,
  clearClientCache,
  getCachedEntry,
} from "./apiCache.js";

function jsonResponse(payload) {
  return new Response(JSON.stringify(payload), {
    status: 200,
    headers: { "Content-Type": "application/json", ETag: "etag" },
  });
}

describe("in-flight GET reuse", () => {
  beforeEach(() => {
    clearClientCache();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    clearClientCache();
  });

  it("starts a fresh GET after cache invalidation and ignores the stale response", async () => {
    let releaseFirst;
    const firstGate = new Promise((resolve) => {
      releaseFirst = resolve;
    });
    const fetchMock = vi.fn()
      .mockImplementationOnce(async () => {
        await firstGate;
        return jsonResponse({ priceStrategy: "avg" });
      })
      .mockImplementationOnce(async () => jsonResponse({ priceStrategy: "low" }));
    vi.stubGlobal("fetch", fetchMock);

    const first = apiRequest("/cards/LTR/1?finish=1");
    clearClientCache();
    const second = apiRequest("/cards/LTR/1?finish=1");
    releaseFirst();

    await first.catch(() => {});
    await expect(second).resolves.toEqual({ priceStrategy: "low" });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(getCachedEntry(cacheKeyFor("GET", "/cards/LTR/1?finish=1"))?.data).toEqual({
      priceStrategy: "low",
    });
  });
});
