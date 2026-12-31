import { describe, expect, it } from "vitest";

import { axisDecimalPlaces, euroChartAxis, formatAxisEuro } from "./chartAxis.js";

function ticksOver(axis, max) {
  return axis.ticks.filter((tick) => tick > max + 1e-9);
}

function ticksUnder(axis, min) {
  return axis.ticks.filter((tick) => tick < min - 1e-9);
}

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

  it("keeps one tick under the lowest value and one over the highest", () => {
    const cheap = euroChartAxis(0.19, 0.067);
    expect(cheap).toMatchObject({ digits: 2 });
    expect(cheap.yMin).toBeLessThan(0.06);
    expect(cheap.ticks.at(-1)).toBe(cheap.yMin);
    expect(ticksUnder(cheap, 0.06)).toHaveLength(1);
    expect(ticksOver(cheap, 0.19)).toHaveLength(1);
    expect(cheap.ticks.length).toBeGreaterThanOrEqual(4);

    const mid = euroChartAxis(38.54, 27.43);
    expect(mid).toMatchObject({ digits: 1 });
    expect(mid.yMin).toBeLessThan(27.4);
    expect(mid.ticks.at(-1)).toBe(mid.yMin);
    expect(ticksUnder(mid, 27.4)).toHaveLength(1);
    expect(ticksOver(mid, 38.54)).toHaveLength(1);
    expect(mid.yMax).toBeGreaterThan(38.54);
    expect(mid.ticks.length).toBeGreaterThanOrEqual(5);

    const foil = euroChartAxis(219.9, 87.98);
    expect(foil.digits).toBe(1);
    expect(ticksUnder(foil, 87.9)).toHaveLength(1);
    expect(ticksOver(foil, 219.9)).toHaveLength(1);
    expect(foil.ticks).not.toContain(287.9);
    expect(foil.yMax).toBeLessThan(287.9);

    const flat = euroChartAxis(10, 10);
    expect(flat.yMin).toBeLessThan(10);
    expect(flat.yMax).toBeGreaterThan(10);
    expect(ticksUnder(flat, 10)).toHaveLength(1);
    expect(ticksOver(flat, 10)).toHaveLength(1);
  });

  it("uses two decimals under €10 and one decimal from €10 up", () => {
    expect(axisDecimalPlaces(9.99)).toBe(2);
    expect(axisDecimalPlaces(10)).toBe(1);
    expect(formatAxisEuro(0, 2)).toBe("€0.00");
    expect(formatAxisEuro(0.1, 2)).toBe("€0.10");
    expect(formatAxisEuro(5, 2)).toBe("€5.00");
    expect(formatAxisEuro(12.34, 1)).toBe("€12.3");
    expect(formatAxisEuro(1200, 1)).toBe("€1,200.0");
    expect(euroChartAxis(9.5, 8.12).ticks.every((tick) => Number(tick.toFixed(2)) === tick)).toBe(true);
    expect(euroChartAxis(219.9, 87.98).ticks.every((tick) => Number(tick.toFixed(1)) === tick)).toBe(true);
  });
});
