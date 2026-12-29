import { describe, expect, it } from "vitest";

import { axisDecimalPlaces, euroChartAxis, formatAxisEuro } from "./chartAxis.js";

describe("euro chart axis", () => {
  it("starts at zero and keeps decimal ticks", () => {
    expect(euroChartAxis(0.09)).toMatchObject({ yMin: 0, digits: 2 });
    expect(euroChartAxis(0.09).ticks.at(-1)).toBe(0);
    expect(euroChartAxis(0.09).ticks.length).toBeGreaterThanOrEqual(4);
    expect(euroChartAxis(6.47).digits).toBe(2);
    expect(euroChartAxis(6.47).ticks.length).toBeGreaterThanOrEqual(5);
    expect(euroChartAxis(33).digits).toBe(1);
    expect(euroChartAxis(33).ticks.at(-1)).toBe(0);
    expect(euroChartAxis(33).ticks.length).toBeGreaterThanOrEqual(5);
    expect(euroChartAxis(119.44).ticks.length).toBeGreaterThanOrEqual(5);
  });

  it("uses two decimals under €10 and one decimal from €10 up", () => {
    expect(axisDecimalPlaces(9.99)).toBe(2);
    expect(axisDecimalPlaces(10)).toBe(1);
    expect(formatAxisEuro(0, 2)).toBe("€0.00");
    expect(formatAxisEuro(0.1, 2)).toBe("€0.10");
    expect(formatAxisEuro(5, 2)).toBe("€5.00");
    expect(formatAxisEuro(12.34, 1)).toBe("€12.3");
    expect(formatAxisEuro(1200, 1)).toBe("€1,200.0");
  });
});
