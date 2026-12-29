const MOVE_EPSILON = 0.005;

function numericValues(points) {
  return (Array.isArray(points) ? points : [])
    .map((point) => (point && typeof point === "object" ? point.value : point))
    .filter((value) => value != null && !Number.isNaN(Number(value)))
    .map(Number);
}

function medianOf(sorted) {
  const mid = Math.floor(sorted.length / 2);
  if (sorted.length % 2) {
    return sorted[mid];
  }
  return (sorted[mid - 1] + sorted[mid]) / 2;
}

function trendFromSlope(values, mean, slope) {
  if (values.length < 2) {
    return "flat";
  }
  const fittedMove = slope * (values.length - 1);
  const threshold = Math.max(0.005, Math.abs(mean) * 0.02);
  if (fittedMove > threshold) {
    return "up";
  }
  if (fittedMove < -threshold) {
    return "down";
  }
  return "flat";
}

export function priceSeriesStats(points) {
  const values = numericValues(points);
  const count = values.length;
  if (!count) {
    return null;
  }

  const sorted = [...values].sort((left, right) => left - right);
  const sum = values.reduce((total, value) => total + value, 0);
  const mean = sum / count;
  const min = sorted[0];
  const max = sorted[count - 1];
  let variance = null;
  let stdDev = null;
  let slope = 0;

  if (count >= 2) {
    const squared = values.reduce((total, value) => total + (value - mean) ** 2, 0);
    variance = squared / (count - 1);
    stdDev = Math.sqrt(variance);

    const xMean = (count - 1) / 2;
    let numerator = 0;
    let denominator = 0;
    for (let index = 0; index < count; index += 1) {
      numerator += (index - xMean) * (values[index] - mean);
      denominator += (index - xMean) ** 2;
    }
    slope = denominator ? numerator / denominator : 0;
  }

  let upMoves = 0;
  let downMoves = 0;
  for (let index = 1; index < count; index += 1) {
    const delta = values[index] - values[index - 1];
    if (delta > MOVE_EPSILON) {
      upMoves += 1;
    } else if (delta < -MOVE_EPSILON) {
      downMoves += 1;
    }
  }

  const first = values[0];
  const last = values[count - 1];
  const change = count >= 2 ? last - first : null;
  const changePct = change != null && first !== 0 ? (change / first) * 100 : null;

  return {
    count,
    mean,
    median: medianOf(sorted),
    min,
    max,
    range: max - min,
    variance,
    stdDev,
    first,
    last,
    change,
    changePct,
    slope,
    trend: trendFromSlope(values, mean, slope),
    upMoves,
    downMoves,
  };
}

export function priceSeriesTrendLabel(trend) {
  if (trend === "up") {
    return "Upward";
  }
  if (trend === "down") {
    return "Downward";
  }
  return "Flat";
}
