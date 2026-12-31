export function placeChartTooltip({
  anchorX,
  anchorY,
  tipWidth,
  tipHeight,
  viewportWidth,
  viewportHeight,
  minTop = 8,
  margin = 8,
  gap = 10,
}) {
  const width = Math.max(Number(tipWidth) || 0, 0);
  const height = Math.max(Number(tipHeight) || 0, 0);
  const maxLeft = Math.max(margin, viewportWidth - width - margin);
  const left = Math.min(Math.max(anchorX - width / 2, margin), maxLeft);

  const aboveTop = anchorY - height - gap;
  const belowTop = anchorY + gap;
  const canPlaceAbove = aboveTop >= minTop;
  const canPlaceBelow = belowTop + height <= viewportHeight - margin;

  let top;
  if (canPlaceAbove) {
    top = aboveTop;
  } else if (canPlaceBelow) {
    top = belowTop;
  } else {
    const maxTop = Math.max(minTop, viewportHeight - height - margin);
    top = Math.min(Math.max(aboveTop, minTop), maxTop);
  }

  return {
    left: Math.round(left),
    top: Math.round(top),
  };
}

export function chartTooltipMinTop(margin = 8) {
  if (typeof document === "undefined") {
    return margin;
  }
  const headerBottom = document.querySelector(".app-chrome")?.getBoundingClientRect().bottom || 0;
  return Math.max(margin, headerBottom + margin);
}

export function chartTooltipBox(tipEl, fallbackWidth = 140, fallbackHeight = 72) {
  return {
    tipWidth: tipEl?.offsetWidth || fallbackWidth,
    tipHeight: tipEl?.offsetHeight || fallbackHeight,
    viewportWidth: typeof window === "undefined" ? 0 : window.innerWidth,
    viewportHeight: typeof window === "undefined" ? 0 : window.innerHeight,
    minTop: chartTooltipMinTop(),
  };
}
