import { describe, expect, it } from "vitest";

import { placeChartTooltip } from "./chartTooltip.js";

describe("chart tooltip placement", () => {
  it("keeps the tooltip above the point when there is room", () => {
    expect(placeChartTooltip({
      anchorX: 200,
      anchorY: 250,
      tipWidth: 140,
      tipHeight: 110,
      viewportWidth: 400,
      viewportHeight: 800,
      minTop: 124,
    })).toEqual({ left: 130, top: 130 });
  });

  it("flips below the point when the sticky header would cover it", () => {
    expect(placeChartTooltip({
      anchorX: 360,
      anchorY: 180,
      tipWidth: 140,
      tipHeight: 116,
      viewportWidth: 430,
      viewportHeight: 800,
      minTop: 124,
    })).toEqual({ left: 282, top: 190 });
  });

  it("clamps the tooltip inside the viewport", () => {
    expect(placeChartTooltip({
      anchorX: 20,
      anchorY: 140,
      tipWidth: 140,
      tipHeight: 116,
      viewportWidth: 320,
      viewportHeight: 180,
      minTop: 124,
    })).toEqual({ left: 8, top: 124 });
  });
});
