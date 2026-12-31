import { describe, expect, it } from "vitest";
import {
  formatPopularityAverageChange,
  POPULARITY_RATING_LEGEND,
  popularityChangeLabel,
  popularityDetailSummary,
  popularityFlameCount,
  popularityHistoryPoints,
  popularityTooltip,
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
      { syncedAt: "2026-12-24T08:00:00Z", trend: 10, avg1: 9, low: 7, saleInferred: false },
      { syncedAt: "2026-12-24T09:00:00Z", trend: 11, avg1: 9.5, low: 7.2, saleInferred: true },
    ])).toEqual([
      { syncedAt: "2026-12-24T08:00:00Z", saleInferred: false, avg1: 9, low: 7, trend: 10, value: 9 },
      { syncedAt: "2026-12-24T09:00:00Z", saleInferred: true, avg1: 9.5, low: 7.2, trend: 11, value: 9.5 },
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
      { syncedAt: "2026-12-23T12:00:00Z", saleInferred: false, avg1: 10, low: 8, trend: null, value: 10 },
      { syncedAt: "2026-12-24T11:00:00Z", saleInferred: false, avg1: 10, low: 8, trend: null, value: 10 },
      { syncedAt: "2026-12-24T13:00:00Z", saleInferred: true, avg1: 10.5, low: 8, trend: null, value: 10.5 },
      { syncedAt: "2026-12-24T14:00:00Z", saleInferred: true, avg1: 10.5, low: 7.5, trend: null, value: 10.5 },
      { syncedAt: "2026-12-25T12:00:00Z", saleInferred: false, avg1: 10.5, low: 7.5, trend: null, value: 10.5 },
    ]);
  });

  it("keeps a same-day point when Trend changes", () => {
    expect(popularityHistoryPoints([
      { syncedAt: "2026-12-24T10:00:00Z", avg1: 10, low: 8, trend: 11, saleInferred: false },
      { syncedAt: "2026-12-24T12:00:00Z", avg1: 10, low: 8, trend: 11.4, saleInferred: false },
    ])).toEqual([
      { syncedAt: "2026-12-24T10:00:00Z", saleInferred: false, avg1: 10, low: 8, trend: 11, value: 10 },
      { syncedAt: "2026-12-24T12:00:00Z", saleInferred: false, avg1: 10, low: 8, trend: 11.4, value: 10 },
    ]);
  });

  it("uses one to three flames for the visible popularity ratings", () => {
    expect(popularityFlameCount({ tier: "quiet" })).toBe(1);
    expect(popularityFlameCount({ tier: "occasional" })).toBe(1);
    expect(popularityFlameCount({ tier: "active" })).toBe(2);
    expect(popularityFlameCount({ tier: "hot" })).toBe(3);
    expect(popularityFlameCount({ tier: "none" })).toBe(0);
  });

  it("lists every popularity rating for the display legend", () => {
    expect(POPULARITY_RATING_LEGEND.map((rating) => rating.tier)).toEqual([
      "hot",
      "active",
      "occasional",
      "quiet",
      "none",
    ]);
  });

  it("uses a singular sync label in the detail summary", () => {
    expect(popularityDetailSummary({
      tier: "quiet",
      saleCount: 0,
      comparedSyncs: 1,
    })).toBe("Quiet · sale averages changed on 0 of 1 sync.");
  });
});
