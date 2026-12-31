import { describe, expect, it } from "vitest";
import {
  formatPopularityAverageChange,
  nextPopularityChartStart,
  POPULARITY_RATING_LEGEND,
  popularityChangeLabel,
  popularityDetailSummary,
  popularityFlameCount,
  popularityHistoryPoints,
  popularityPointsFrom,
  popularityTodayAverage,
  popularityTooltip,
  showChartSeriesOrb,
  showPopularityIcon,
} from "./cardPopularity";
import { formatSyncStamp } from "./format";

describe("cardPopularity", () => {
  it("hides the icon for unowned cards and missing history", () => {
    expect(showPopularityIcon({ owned: false, popularity: { tier: "hot" } })).toBe(false);
    expect(showPopularityIcon({ owned: true, popularity: { tier: "none" } })).toBe(false);
    expect(showPopularityIcon({ owned: true, popularity: { tier: "quiet" } })).toBe(true);
    expect(showPopularityIcon({
      ownedNonfoil: true,
      popularity: { tier: "quiet" },
    })).toBe(true);
  });

  it("builds a tooltip from inferred sale counts", () => {
    expect(popularityTooltip({
      tier: "hot",
      saleCount: 18,
      comparedSyncs: 29,
    })).toContain("Hot · sale averages changed on 18 of 29 syncs");
  });

  it("formats unchanged averages as a single price", () => {
    expect(formatPopularityAverageChange(299.88, 299.88)).toBe("€299.88");
    expect(formatPopularityAverageChange(299.88, 310)).toBe("€299.88 → €310.00");
    expect(popularityChangeLabel({ saleInferred: false })).toBe("Unchanged");
    expect(formatSyncStamp("")).toBe("—");
  });

  it("maps history points onto Avg 1 day and Low", () => {
    expect(popularityHistoryPoints([
      { syncedAt: "2026-12-24T08:00:00Z", trend: 10, avg1: 9, avg7: 8.5, avg30: 8, low: 7, saleInferred: false },
      { syncedAt: "2026-12-24T09:00:00Z", trend: 11, avg1: 9.5, avg7: 8.6, avg30: 8.1, low: 7.2, saleInferred: true },
    ])).toEqual([
      { syncedAt: "2026-12-24T08:00:00Z", saleInferred: false, avg1: 9, avg7: 8.5, avg30: 8, low: 7, trend: 10, value: 9 },
      { syncedAt: "2026-12-24T09:00:00Z", saleInferred: true, avg1: 9.5, avg7: 8.6, avg30: 8.1, low: 7.2, trend: 11, value: 9.5 },
    ]);
  });

  it("keeps one graph point per day unless Avg 1 day, Low, or the sale signal changes", () => {
    expect(popularityHistoryPoints([
      { syncedAt: "2026-12-23T12:00:00Z", avg1: 10, low: 8, saleInferred: false },
      { syncedAt: "2026-12-24T10:00:00Z", avg1: 10, low: 8, saleInferred: false },
      { syncedAt: "2026-12-24T11:00:00Z", avg1: 10, low: 8, saleInferred: false },
      { syncedAt: "2026-12-24T12:00:00Z", avg1: 10.5, low: 8, saleInferred: true },
      { syncedAt: "2026-12-24T13:00:00Z", avg1: 10.5, low: 8, saleInferred: true },
      { syncedAt: "2026-12-24T14:00:00Z", avg1: 10.5, low: 7.5, saleInferred: true },
      { syncedAt: "2026-12-25T12:00:00Z", avg1: 10.5, low: 7.5, saleInferred: false },
    ])).toEqual([
      { syncedAt: "2026-12-23T12:00:00Z", saleInferred: false, avg1: 10, avg7: null, avg30: null, low: 8, trend: null, value: 10 },
      { syncedAt: "2026-12-24T11:00:00Z", saleInferred: false, avg1: 10, avg7: null, avg30: null, low: 8, trend: null, value: 10 },
      { syncedAt: "2026-12-24T13:00:00Z", saleInferred: true, avg1: 10.5, avg7: null, avg30: null, low: 8, trend: null, value: 10.5 },
      { syncedAt: "2026-12-24T14:00:00Z", saleInferred: true, avg1: 10.5, avg7: null, avg30: null, low: 7.5, trend: null, value: 10.5 },
      { syncedAt: "2026-12-25T12:00:00Z", saleInferred: false, avg1: 10.5, avg7: null, avg30: null, low: 7.5, trend: null, value: 10.5 },
    ]);
  });

  it("keeps a same-day point when Trend changes", () => {
    expect(popularityHistoryPoints([
      { syncedAt: "2026-12-24T10:00:00Z", avg1: 10, low: 8, trend: 11, saleInferred: false },
      { syncedAt: "2026-12-24T12:00:00Z", avg1: 10, low: 8, trend: 11.4, saleInferred: false },
    ])).toEqual([
      { syncedAt: "2026-12-24T10:00:00Z", saleInferred: false, avg1: 10, avg7: null, avg30: null, low: 8, trend: 11, value: 10 },
      { syncedAt: "2026-12-24T12:00:00Z", saleInferred: false, avg1: 10, avg7: null, avg30: null, low: 8, trend: 11.4, value: 10 },
    ]);
  });

  it("starts chart stats from a selected point and resets on a second click", () => {
    const points = [
      { syncedAt: "2026-12-28T08:00:00Z", value: 2.4 },
      { syncedAt: "2026-12-29T08:00:00Z", value: 2.5 },
      { syncedAt: "2026-12-31T08:00:00Z", value: 2.1 },
    ];
    expect(popularityPointsFrom(points, 1)).toEqual(points.slice(1));
    expect(nextPopularityChartStart(points, 0, 1)).toBe(1);
    expect(nextPopularityChartStart(points, 1, 1)).toBe(0);
  });

  it("uses today's Avg 7 and Avg 30 values for the chart", () => {
    expect(popularityTodayAverage(
      [{ avg7: 2.59 }, { avg7: 2.14 }],
      "avg7",
      2.14,
    )).toBe(2.14);
    expect(popularityTodayAverage(
      [{ avg30: 2.82 }, { avg30: 2.76 }],
      "avg30",
      null,
    )).toBe(2.76);
  });

  it("uses one to three flames for the visible popularity ratings", () => {
    expect(popularityFlameCount({ tier: "quiet" })).toBe(1);
    expect(popularityFlameCount({ tier: "occasional" })).toBe(1);
    expect(popularityFlameCount({ tier: "active" })).toBe(2);
    expect(popularityFlameCount({ tier: "hot" })).toBe(3);
    expect(popularityFlameCount({ tier: "perfect" })).toBe(3);
    expect(popularityFlameCount({ tier: "none" })).toBe(0);
  });

  it("keeps chart orbs only at the start and end of a flat price run", () => {
    const flat = [
      { avg1: 10, low: 8 },
      { avg1: 10, low: 8 },
      { avg1: 10, low: 8 },
      { avg1: 10, low: 8 },
    ];
    expect(flat.map((_, index) => showChartSeriesOrb(flat, index, "avg1"))).toEqual([
      true, false, false, true,
    ]);
    expect(flat.map((_, index) => showChartSeriesOrb(flat, index, "low"))).toEqual([
      true, false, false, true,
    ]);
    const changed = [
      { avg1: 10, low: 8 },
      { avg1: 10, low: 8 },
      { avg1: 12, low: 8 },
      { avg1: 12, low: 9 },
    ];
    expect(changed.map((_, index) => showChartSeriesOrb(changed, index, "avg1"))).toEqual([
      true, true, true, true,
    ]);
    expect(changed.map((_, index) => showChartSeriesOrb(changed, index, "low"))).toEqual([
      true, false, true, true,
    ]);
  });

  it("lists every popularity rating for the display legend", () => {
    expect(POPULARITY_RATING_LEGEND.map((rating) => rating.tier)).toEqual([
      "perfect",
      "hot",
      "active",
      "occasional",
      "quiet",
      "none",
    ]);
  });

  it("describes a perfect streak from the current sale-day run", () => {
    expect(popularityTooltip({
      tier: "perfect",
      saleStreakDays: 7,
      saleCount: 7,
      comparedSyncs: 8,
    })).toContain("Perfect streak · last sync sold, with sales inferred on 7 days in a row");
    expect(showPopularityIcon({ owned: true, popularity: { tier: "perfect" } })).toBe(true);
  });

  it("uses a singular sync label in the detail summary", () => {
    expect(popularityDetailSummary({
      tier: "quiet",
      saleCount: 0,
      comparedSyncs: 1,
    })).toBe("Quiet · sale averages changed on 0 of 1 sync.");
  });
});
