import { describe, expect, it } from "vitest";
import { priceSeriesStats, priceSeriesTrendLabel } from "./priceSeriesStats";

describe("priceSeriesStats", () => {
  it("returns null when no numeric points exist", () => {
    expect(priceSeriesStats([])).toBeNull();
    expect(priceSeriesStats([{ value: null }, { value: "x" }])).toBeNull();
  });

  it("computes average, median, range, and sample spread", () => {
    const stats = priceSeriesStats([
      { value: 2 },
      { value: 4 },
      { value: 4 },
      { value: 4 },
      { value: 5 },
      { value: 5 },
      { value: 7 },
      { value: 9 },
    ]);
    expect(stats.count).toBe(8);
    expect(stats.mean).toBe(5);
    expect(stats.median).toBe(4.5);
    expect(stats.min).toBe(2);
    expect(stats.max).toBe(9);
    expect(stats.range).toBe(7);
    expect(stats.variance).toBeCloseTo(4.5714, 3);
    expect(stats.stdDev).toBeCloseTo(2.138, 3);
  });

  it("labels a rising series as upward and a falling series as downward", () => {
    const rising = priceSeriesStats([
      { value: 1 },
      { value: 2 },
      { value: 3 },
      { value: 4 },
    ]);
    const falling = priceSeriesStats([
      { value: 4 },
      { value: 3 },
      { value: 2 },
      { value: 1 },
    ]);
    expect(rising.trend).toBe("up");
    expect(rising.change).toBe(3);
    expect(rising.upMoves).toBe(3);
    expect(falling.trend).toBe("down");
    expect(falling.downMoves).toBe(3);
    expect(priceSeriesTrendLabel(rising.trend)).toBe("Upward");
    expect(priceSeriesTrendLabel(falling.trend)).toBe("Downward");
  });

  it("treats a nearly unchanged series as flat", () => {
    const stats = priceSeriesStats([
      { value: 10 },
      { value: 10.01 },
      { value: 10 },
      { value: 10.01 },
    ]);
    expect(stats.trend).toBe("flat");
    expect(priceSeriesTrendLabel(stats.trend)).toBe("Flat");
  });

  it("labels a cheap rising series as upward", () => {
    const stats = priceSeriesStats([
      { value: 0.03 },
      { value: 0.03 },
      { value: 0.04 },
      { value: 0.04 },
    ]);
    expect(stats.trend).toBe("up");
  });
});
