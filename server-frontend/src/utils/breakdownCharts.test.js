import { describe, expect, it } from "vitest";
import {
  normalizeBreakdownCharts,
} from "./breakdownCharts.js";
import {
  HISTORY_TOP_SERIES,
  buildHistoryChartView,
  groupArtStyleSeriesOptions,
  historyCalendarTicks,
  historyDateFraction,
  historyVisibleCalendarTicks,
  historyCopyChangeBreaksLine,
  historyDefaultBaselineIndex,
  historySourceOptions,
  rebaseSeriesValues,
  seriesPickerOptions,
  topArtStyleMoversFromHistory,
  topArtStyleRisersFromHistory,
} from "./breakdownHistory.js";

const points = [
  {
    date: "2026-08-01",
    copies: 10,
    current: 100,
    locations: [
      { id: "storage:general", label: "General", copies: 6, current: 40 },
      { id: "binder:ltr", label: "LTR binder", copies: 4, current: 60 },
    ],
    sets: [
      { id: "LTR", label: "LTR", copies: 8, current: 80 },
      { id: "LTC", label: "LTC", copies: 2, current: 20 },
    ],
    artStyles: [
      { id: "LTR|Showcase", label: "Showcase", copies: 3, current: 50 },
      { id: "MH3|Showcase", label: "Showcase", copies: 1, current: 12 },
    ],
  },
  {
    date: "2026-08-15",
    copies: 12,
    current: 140,
    locations: [
      { id: "storage:general", label: "General", copies: 7, current: 50 },
      { id: "binder:ltr", label: "LTR binder", copies: 5, current: 90 },
    ],
    sets: [
      { id: "LTR", label: "LTR", copies: 9, current: 110 },
      { id: "LTC", label: "LTC", copies: 3, current: 30 },
    ],
    artStyles: [
      { id: "LTR|Showcase", label: "Showcase", copies: 4, current: 70 },
      { id: "MH3|Showcase", label: "Showcase", copies: 1, current: 18 },
    ],
  },
];

describe("normalizeBreakdownCharts", () => {
  const sources = historySourceOptions({ hasArtStyles: true });

  it("always keeps dedicated all, set, art style, and storage charts", () => {
    const charts = normalizeBreakdownCharts(null, { sources });
    expect(charts.map((item) => item.source)).toEqual(["all", "set", "artStyle", "storage"]);
    expect(charts[0]).toMatchObject({ id: "all-value", series: HISTORY_TOP_SERIES });
    expect(charts[1]).toMatchObject({ id: "set-value", series: HISTORY_TOP_SERIES });
    expect(charts[2]).toMatchObject({ id: "art-style-value", series: HISTORY_TOP_SERIES });
    expect(charts[3]).toMatchObject({ id: "storage-value", series: HISTORY_TOP_SERIES });
  });

  it("replaces a saved top series with the first named series", () => {
    const charts = normalizeBreakdownCharts(
      [{ id: "set-value", source: "set", series: HISTORY_TOP_SERIES }],
      { sources, history: { points } },
    );
    expect(charts[1]).toMatchObject({ source: "set", series: "LTR" });
  });

  it("ignores extras and preserves dedicated series", () => {
    const charts = normalizeBreakdownCharts(
      [
        { id: "all-value", source: "all" },
        { id: "storage-value", source: "storage", series: "binder:ltr" },
        { id: "extra-type", source: "type", series: "creature" },
      ],
      { sources },
    );
    expect(charts).toHaveLength(4);
    expect(charts[0]).toMatchObject({ source: "all" });
    expect(charts[3]).toMatchObject({ source: "storage", series: "binder:ltr" });
  });
});

describe("buildHistoryChartView", () => {
  it("plots all storage as one line", () => {
    const view = buildHistoryChartView(points, { source: "all" });
    expect(view.dates).toEqual(["2026-08-01", "2026-08-15"]);
    expect(view.series).toHaveLength(1);
    expect(view.series[0].values).toEqual([100, 140]);
    expect(view.series[0].rawValues).toEqual([100, 140]);
  });

  it("rebases relative prices to the first non-zero value", () => {
    const view = buildHistoryChartView(points, { source: "all", scale: "relative" });
    expect(view.series[0].values).toEqual([100, 140]);
  });

  it("indexes each series to its first non-zero price", () => {
    const view = buildHistoryChartView(points, {
      source: "set",
      series: "LTR",
      scale: "relative",
    });
    expect(view.series[0].values[0]).toBe(100);
    expect(view.series[0].values[1]).toBeCloseTo(137.5);
  });

  it("defaults storage to the highest-value location", () => {
    const view = buildHistoryChartView(points, { source: "storage" });
    expect(view.series.map((item) => item.id)).toEqual(["binder:ltr"]);
    expect(view.series[0].values).toEqual([60, 90]);
  });

  it("can pin one set", () => {
    const view = buildHistoryChartView(points, {
      source: "set",
      series: "LTC",
    });
    expect(view.series).toHaveLength(1);
    expect(view.series[0].values).toEqual([20, 30]);
  });

  it("prefixes art styles with set codes and orders picker options by value", () => {
    const view = buildHistoryChartView(points, { source: "artStyle" });
    expect(view.series.map((item) => item.label)).toEqual([
      "LTR Showcase",
    ]);
    expect(seriesPickerOptions(points, "set").map((item) => item.id)).toEqual([
      "LTR",
      "LTC",
    ]);
    expect(seriesPickerOptions(points, "artStyle")[0]).toMatchObject({
      id: "LTR|Showcase",
      label: "LTR Showcase",
    });
  });

  it("groups art style options by set, highest set first", () => {
    const groupedPoints = [
      {
        date: "2026-08-01",
        sets: [
          { id: "LTR", label: "The Lord of the Rings (LTR)" },
          { id: "MH3", label: "Modern Horizons 3 (MH3)" },
        ],
        artStyles: [
          { id: "LTR|Showcase", label: "Showcase", current: 50 },
          { id: "LTR|Borderless", label: "Borderless", current: 10 },
          { id: "MH3|Showcase", label: "Showcase", current: 40 },
        ],
      },
      {
        date: "2026-08-15",
        sets: [
          { id: "LTR", label: "The Lord of the Rings (LTR)" },
          { id: "MH3", label: "Modern Horizons 3 (MH3)" },
        ],
        artStyles: [
          { id: "LTR|Showcase", label: "Showcase", current: 70 },
          { id: "LTR|Borderless", label: "Borderless", current: 12 },
          { id: "MH3|Showcase", label: "Showcase", current: 80 },
        ],
      },
    ];
    const grouped = groupArtStyleSeriesOptions(groupedPoints);
    expect(grouped.groups.map((group) => group.setCode)).toEqual(["MH3", "LTR"]);
    expect(grouped.groups[0].label).toBe("Modern Horizons 3");
    expect(grouped.groups[1].items.map((item) => item.styleLabel)).toEqual([
      "Showcase",
      "Borderless",
    ]);
  });

  it("orders picker options by relative price instead of euro value", () => {
    expect(seriesPickerOptions(points, "set", {
      metric: "value",
      scale: "relative",
    }).map((item) => item.id)).toEqual([
      "LTC",
      "LTR",
    ]);
  });

  it("plots absolute change as the cumulative euro difference from the first price", () => {
    const view = buildHistoryChartView([
      ...points,
      {
        date: "2026-08-20",
        copies: 12,
        current: 120,
        sets: [
          { id: "LTR", label: "LTR", copies: 9, current: 88 },
          { id: "LTC", label: "LTC", copies: 3, current: 32 },
        ],
      },
    ], {
      source: "set",
      series: "LTR",
      metric: "change",
      scale: "absolute",
    });
    expect(view.series[0].values).toEqual([0, 0, -22]);
  });

  it("plots relative change as the cumulative percent from the first price", () => {
    const view = buildHistoryChartView([
      ...points,
      {
        date: "2026-08-20",
        copies: 12,
        current: 120,
        sets: [
          { id: "LTR", label: "LTR", copies: 9, current: 88 },
          { id: "LTC", label: "LTC", copies: 3, current: 32 },
        ],
      },
    ], {
      source: "set",
      series: "LTR",
      metric: "change",
      scale: "relative",
    });
    expect(view.series[0].values[0]).toBe(0);
    expect(view.series[0].values[1]).toBe(0);
    expect(view.series[0].values[2]).toBeCloseTo(-27.5);
  });

  it("ranks top series by cumulative relative change", () => {
    const view = buildHistoryChartView(points, {
      source: "set",
      metric: "change",
      scale: "relative",
    });
    expect(view.series.map((item) => item.id)).toEqual(["LTC"]);
    expect(view.series[0].values).toEqual([0, 0]);
  });

  it("ignores value jumps on copy-change days when plotting change", () => {
    const view = buildHistoryChartView([
      {
        date: "2026-09-14",
        copies: 10,
        current: 100,
        sets: [{ id: "SLD", label: "Secret Lair Drop", copies: 10, current: 100 }],
      },
      {
        date: "2026-10-11",
        copies: 20,
        current: 250,
        sets: [{ id: "SLD", label: "Secret Lair Drop", copies: 20, current: 250 }],
      },
      {
        date: "2026-10-12",
        copies: 20,
        current: 244,
        sets: [{ id: "SLD", label: "Secret Lair Drop", copies: 20, current: 244 }],
      },
    ], {
      source: "set",
      series: "SLD",
      metric: "change",
      scale: "absolute",
    });
    expect(view.series[0].values).toEqual([0, 0, -6]);
    expect(seriesPickerOptions([
      {
        date: "2026-09-14",
        copies: 10,
        current: 100,
        sets: [{ id: "SLD", label: "Secret Lair Drop", copies: 10, current: 100 }],
      },
      {
        date: "2026-10-11",
        copies: 20,
        current: 250,
        sets: [{ id: "SLD", label: "Secret Lair Drop", copies: 20, current: 250 }],
      },
      {
        date: "2026-10-12",
        copies: 20,
        current: 244,
        sets: [{ id: "SLD", label: "Secret Lair Drop", copies: 20, current: 244 }],
      },
    ], "set", { metric: "change", scale: "absolute" })[0].value).toBe(-6);
  });
});

describe("topArtStyleRisersFromHistory", () => {
  it("returns the top percent gainers versus the previous snapshot", () => {
    const ranked = topArtStyleRisersFromHistory(points, { limit: 3 });
    expect(ranked.map((item) => item.id)).toEqual(["MH3|Showcase", "LTR|Showcase"]);
    expect(ranked[0].percent).toBeCloseTo(50);
    expect(ranked[1].percent).toBeCloseTo(40);
  });

  it("needs two snapshots", () => {
    expect(topArtStyleRisersFromHistory(points.slice(0, 1))).toEqual([]);
  });

  it("can restrict risers to favourite art styles", () => {
    const ranked = topArtStyleRisersFromHistory(points, {
      limit: 3,
      favoriteIds: ["LTR|Showcase"],
    });
    expect(ranked.map((item) => item.id)).toEqual(["LTR|Showcase"]);
    expect(topArtStyleRisersFromHistory(points, { favoriteIds: [] })).toEqual([]);
  });

  it("can restrict risers to art styles from favourite sets", () => {
    const ranked = topArtStyleRisersFromHistory(points, {
      limit: 3,
      favoriteSetCodes: ["LTR"],
    });
    expect(ranked.map((item) => item.id)).toEqual(["LTR|Showcase"]);
    expect(topArtStyleRisersFromHistory(points, { favoriteSetCodes: [] })).toEqual([]);
  });

  it("returns the top percent losers versus the previous snapshot", () => {
    const fallingPoints = [
      {
        date: "2026-08-01",
        artStyles: [
          { id: "LTR|Showcase", label: "Showcase", current: 50 },
          { id: "MH3|Showcase", label: "Showcase", current: 20 },
        ],
      },
      {
        date: "2026-08-15",
        artStyles: [
          { id: "LTR|Showcase", label: "Showcase", current: 40 },
          { id: "MH3|Showcase", label: "Showcase", current: 10 },
        ],
      },
    ];
    const ranked = topArtStyleMoversFromHistory(fallingPoints, { direction: "down" });
    expect(ranked.map((item) => item.id)).toEqual(["MH3|Showcase", "LTR|Showcase"]);
    expect(ranked[0].percent).toBeCloseTo(-50);
    expect(ranked[1].percent).toBeCloseTo(-20);
  });

  it("can rank by euro change instead of percent", () => {
    const mixed = [
      {
        date: "2026-08-01",
        artStyles: [
          { id: "LTR|A", label: "A", current: 10 },
          { id: "LTR|B", label: "B", current: 100 },
        ],
      },
      {
        date: "2026-08-15",
        artStyles: [
          { id: "LTR|A", label: "A", current: 20 },
          { id: "LTR|B", label: "B", current: 130 },
        ],
      },
    ];
    expect(topArtStyleRisersFromHistory(mixed).map((item) => item.id))
      .toEqual(["LTR|A", "LTR|B"]);
    expect(topArtStyleRisersFromHistory(mixed, { scale: "absolute" }).map((item) => item.id))
      .toEqual(["LTR|B", "LTR|A"]);
  });
});

describe("history calendar axis", () => {
  const prunedDates = [
    "2026-09-14",
    "2026-09-20",
    "2026-12-06",
    "2026-12-07",
    "2026-12-19",
  ];

  it("places a weekly gap wider than a one-day gap", () => {
    const weekly = historyDateFraction(prunedDates, 2) - historyDateFraction(prunedDates, 1);
    const daily = historyDateFraction(prunedDates, 3) - historyDateFraction(prunedDates, 2);
    expect(weekly).toBeGreaterThan(daily * 10);
    expect(historyDateFraction(prunedDates, 0)).toBe(0);
    expect(historyDateFraction(prunedDates, prunedDates.length - 1)).toBe(1);
  });

  it("labels month starts between the first and last snapshot", () => {
    expect(historyCalendarTicks(prunedDates).map((tick) => tick.label)).toEqual([
      "2026-09-14",
      "Nov",
      "2026-12-19",
    ]);
  });

  it("hides month labels that would collide on a narrow plot", () => {
    expect(historyVisibleCalendarTicks(prunedDates, 120, { left: 64 }).map((tick) => tick.label))
      .toEqual(["14 Sep", "19 Dec"]);
    expect(historyVisibleCalendarTicks(prunedDates, 360, { left: 64 }).map((tick) => tick.label))
      .toEqual(["2026-09-14", "Nov", "2026-12-19"]);
  });
});

describe("historyCopyChangeBreaksLine", () => {
  it("keeps one chart line when a copy-count change moves the average card price by less than 50 cents", () => {
    expect(historyCopyChangeBreaksLine([8, 9], [10, 11.2], 1)).toBe(false);
    expect(historyCopyChangeBreaksLine([8, 9], [10, 16], 1)).toBe(true);
    expect(historyCopyChangeBreaksLine([8, 8], [10, 12], 1)).toBe(false);
    expect(historyCopyChangeBreaksLine([7056, 7054], [28694.59, 28639.25], 1)).toBe(false);
  });
});

describe("history baseline selection", () => {
  it("selects the last copy-change snapshot on each graph", () => {
    expect(historyDefaultBaselineIndex([
      { copies: [10, 10, 12, 12, 12] },
      { copies: [4, 5, 5, 5, 5] },
    ], 5)).toBe(2);
    expect(historyDefaultBaselineIndex([{ copies: [8, 8, 8] }], 3)).toBe(0);
    expect(historyDefaultBaselineIndex([{ copies: [8, 8, 9] }], 3)).toBe(2);
  });

  it("rebases change and relative values from the selected snapshot", () => {
    expect(rebaseSeriesValues([100, 120, 150], { metric: "change", scale: "absolute" }, 1))
      .toEqual([-20, 0, 30]);
    const relativeChange = rebaseSeriesValues([100, 120, 150], { metric: "change", scale: "relative" }, 1);
    expect(relativeChange[0]).toBeCloseTo(-100 / 6);
    expect(relativeChange[1]).toBe(0);
    expect(relativeChange[2]).toBe(25);
    expect(rebaseSeriesValues([100, 120, 150], { metric: "value", scale: "relative" }, 1))
      .toEqual([100 / 1.2, 100, 125]);
  });

  it("keeps change near zero across a copy-count jump", () => {
    expect(rebaseSeriesValues(
      [100, 250, 244],
      { metric: "change", scale: "absolute" },
      2,
      [10, 20, 20],
    )).toEqual([6, 6, 0]);
    expect(rebaseSeriesValues(
      [100, 250, 244],
      { metric: "value", scale: "absolute" },
      2,
      [10, 20, 20],
    )).toEqual([100, 250, 244]);
  });
});

describe("historySourceOptions", () => {
  it("always includes all, set, art style, and storage", () => {
    expect(historySourceOptions({ hasArtStyles: false }).map((item) => item.id))
      .toEqual(["all", "set", "artStyle", "storage"]);
    expect(historySourceOptions({ hasArtStyles: true }).map((item) => item.id))
      .toEqual(["all", "set", "artStyle", "storage"]);
  });
});
