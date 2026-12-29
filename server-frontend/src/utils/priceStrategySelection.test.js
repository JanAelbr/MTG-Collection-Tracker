import { describe, expect, it } from "vitest";

import {
  createPriceStrategySelector,
  strategyFromCard,
} from "./priceStrategySelection.js";

describe("price strategy selection", () => {
  it("saves only the last click when both happen before the first save starts", async () => {
    let current = "trend";
    const saved = [];
    const selector = createPriceStrategySelector({
      getStrategy: () => current,
      setStrategy: (next) => {
        current = next;
      },
      saveStrategy: async (next) => {
        saved.push(next);
      },
      reload: async () => {},
    });

    const first = selector.select("avg7");
    const second = selector.select("low");
    expect(current).toBe("low");
    await Promise.all([first, second]);
    expect(current).toBe("low");
    expect(saved).toEqual(["low"]);
  });

  it("keeps the last click when an earlier save is still in flight", async () => {
    let current = "trend";
    const saved = [];
    let releaseFirst;
    let markFirstStarted;
    const firstSave = new Promise((resolve) => {
      releaseFirst = resolve;
    });
    const firstStarted = new Promise((resolve) => {
      markFirstStarted = resolve;
    });
    const selector = createPriceStrategySelector({
      getStrategy: () => current,
      setStrategy: (next) => {
        current = next;
      },
      saveStrategy: async (next) => {
        saved.push(next);
        if (next === "avg7") {
          markFirstStarted();
          await firstSave;
        }
      },
      reload: async () => {},
    });

    const first = selector.select("avg7");
    await firstStarted;
    const second = selector.select("low");
    expect(current).toBe("low");
    releaseFirst();
    await Promise.all([first, second]);
    expect(current).toBe("low");
    expect(saved).toEqual(["avg7", "low"]);
  });

  it("does not let a stale card payload replace a pending strategy", () => {
    expect(strategyFromCard("avg", "low")).toBe("low");
    expect(strategyFromCard("low", "low")).toBe("low");
    expect(strategyFromCard("trend", "")).toBe("trend");
  });
});
