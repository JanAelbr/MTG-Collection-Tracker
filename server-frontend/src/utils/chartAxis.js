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

export function axisDecimalPlaces(maxValue) {
  return Math.max(Number(maxValue) || 0, 0) < 10 ? 2 : 1;
}

function axisMaxForStep(padded, max, step) {
  let yMax = Math.ceil((padded - Number.EPSILON) / step) * step;
  if (yMax <= max) {
    yMax += step;
  }
  return yMax;
}

function tickCountForStep(padded, max, step) {
  return Math.round(axisMaxForStep(padded, max, step) / step) + 1;
}

function chooseAxisStep(padded, max) {
  let step = niceStep(padded / 4);
  while (tickCountForStep(padded, max, step) > 7) {
    const next = niceStep(step * 2);
    if (next <= step) {
      break;
    }
    step = next;
  }
  while (tickCountForStep(padded, max, step) < 5) {
    const next = niceStep(step / 2);
    if (next >= step || next < 0.01) {
      break;
    }
    step = next;
  }
  return step;
}

export function euroChartAxis(maxValue) {
  const max = Math.max(Number(maxValue) || 0, 0);
  const digits = axisDecimalPlaces(max);
  const padded = max > 0 ? max * 1.12 : 0.02;
  const step = chooseAxisStep(padded, max);
  const yMax = roundTick(axisMaxForStep(padded, max, step), Math.max(digits, 2));
  const ticks = [];
  for (let value = yMax; value > step / 2; value -= step) {
    ticks.push(roundTick(value, Math.max(digits, 2)));
  }
  ticks.push(0);
  return { yMin: 0, yMax, ticks, digits };
}

export function formatAxisEuro(value, digits = axisDecimalPlaces(value)) {
  const amount = Number(value) || 0;
  const places = Number.isInteger(digits) ? digits : axisDecimalPlaces(amount);
  const fixed = amount.toFixed(places);
  const [whole, fraction] = fixed.split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return fraction != null ? `€${grouped}.${fraction}` : `€${grouped}`;
}
