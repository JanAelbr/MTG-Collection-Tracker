function niceStep(rawStep) {
  const safe = Math.max(Number(rawStep) || 0, 0.01);
  const magnitude = 10 ** Math.floor(Math.log10(safe));
  const residual = safe / magnitude;
  let nice = 10;
  if (residual <= 1) {
    nice = 1;
  } else if (residual <= 2) {
    nice = 2;
  } else if (residual <= 2.5 && magnitude >= 1) {
    nice = 2.5;
  } else if (residual <= 5) {
    nice = 5;
  }
  return nice * magnitude;
}

function roundTick(value, digits) {
  return Number(Number(value).toFixed(digits));
}

function floorTick(value, digits) {
  const factor = 10 ** digits;
  return roundTick(Math.floor((Number(value) + 1e-10) * factor) / factor, digits);
}

export function axisDecimalPlaces(maxValue) {
  return Math.max(Number(maxValue) || 0, 0) < 10 ? 2 : 1;
}

function minStepForDigits(digits) {
  return 10 ** -digits;
}

function axisBounds(max, anchorMin, step, digits) {
  const yMin = anchorMin > 0
    ? Math.max(0, roundTick(anchorMin - step, Math.max(digits, 2)))
    : 0;
  let yMax = yMin + Math.ceil(((max - yMin) - Number.EPSILON) / step) * step;
  if (yMax <= max) {
    yMax += step;
  }
  return {
    yMin: roundTick(yMin, Math.max(digits, 2)),
    yMax: roundTick(yMax, Math.max(digits, 2)),
  };
}

function tickCountForStep(max, anchorMin, step, digits) {
  const { yMin, yMax } = axisBounds(max, anchorMin, step, digits);
  return Math.round((yMax - yMin) / step) + 1;
}

function chooseAxisStep(max, anchorMin, digits) {
  const minStep = minStepForDigits(digits);
  const span = Math.max(max - anchorMin, minStep);
  let step = Math.max(niceStep(span / 4), minStep);
  while (tickCountForStep(max, anchorMin, step, digits) > 7) {
    const next = niceStep(step * 2);
    if (next <= step) {
      break;
    }
    step = next;
  }
  while (tickCountForStep(max, anchorMin, step, digits) < 5) {
    let next = Math.max(niceStep(step / 2), minStep);
    if (next >= step) {
      next = Math.max(floorTick(step / 2, digits), minStep);
    }
    if (next >= step) {
      break;
    }
    step = next;
  }
  return step;
}

export function euroChartAxis(maxValue, minValue = 0) {
  const max = Math.max(Number(maxValue) || 0, 0);
  const rawMin = Math.max(Number(minValue) || 0, 0);
  const digits = axisDecimalPlaces(max);
  const dataMin = rawMin > 0 ? Math.min(rawMin, max || rawMin) : 0;
  const anchorMin = dataMin > 0 ? floorTick(dataMin, digits) : 0;
  const step = chooseAxisStep(max, anchorMin, digits);
  const { yMin, yMax } = axisBounds(max, anchorMin, step, digits);
  const ticks = [];
  for (let value = yMax; value > yMin + step / 2; value -= step) {
    ticks.push(roundTick(value, Math.max(digits, 2)));
  }
  ticks.push(yMin);
  return { yMin, yMax, ticks, digits };
}

export function formatAxisEuro(value, digits = axisDecimalPlaces(value)) {
  const amount = Number(value) || 0;
  const places = Number.isInteger(digits) ? digits : axisDecimalPlaces(amount);
  const fixed = amount.toFixed(places);
  const [whole, fraction] = fixed.split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return fraction != null ? `€${grouped}.${fraction}` : `€${grouped}`;
}
