import { formatEuro } from "./format";

const TIER_LABELS = {
  perfect: "Perfect streak",
  hot: "Hot",
  active: "Active",
  occasional: "Occasional",
  quiet: "Quiet",
  none: "No data",
};

export const POPULARITY_RATING_LEGEND = [
  {
    tier: "perfect",
    label: TIER_LABELS.perfect,
    detail: "The last sync inferred a sale, and sales were inferred on 7 or more days in a row.",
  },
  {
    tier: "hot",
    label: TIER_LABELS.hot,
    detail: "Sale averages changed on at least 3 syncs, and on at least half of the compared syncs.",
  },
  {
    tier: "active",
    label: TIER_LABELS.active,
    detail: "Sale averages changed on at least 2 syncs, and on at least 20% of the compared syncs.",
  },
  {
    tier: "occasional",
    label: TIER_LABELS.occasional,
    detail: "At least one inferred sale, below the Active threshold.",
  },
  {
    tier: "quiet",
    label: TIER_LABELS.quiet,
    detail: "Compared syncs exist, but no sale-average change was inferred.",
  },
  {
    tier: "none",
    label: TIER_LABELS.none,
    detail: "Fewer than two price syncs, so sales cannot be inferred yet. No flame is shown.",
  },
];

export function popularityTier(cardOrPopularity) {
  const popularity = cardOrPopularity?.popularity ?? cardOrPopularity;
  const tier = String(popularity?.tier || "").trim().toLowerCase();
  return TIER_LABELS[tier] ? tier : "";
}

export function popularityTierLabel(cardOrPopularity) {
  const tier = popularityTier(cardOrPopularity);
  return TIER_LABELS[tier] || "";
}

export function popularityFlameCount(cardOrPopularity) {
  const tier = popularityTier(cardOrPopularity);
  if (tier === "perfect" || tier === "hot") {
    return 3;
  }
  if (tier === "active") {
    return 2;
  }
  if (tier === "occasional" || tier === "quiet") {
    return 1;
  }
  return 0;
}

function cardIsOwned(card) {
  if (card?.owned) {
    return true;
  }
  return Boolean(
    card?.ownedNonfoil
    || card?.ownedFoil
    || card?.ownedEtched
    || Number(card?.ownedCountNonfoil) > 0
    || Number(card?.ownedCountFoil) > 0
    || Number(card?.ownedCountEtched) > 0,
  );
}

export function showPopularityIcon(card) {
  if (!cardIsOwned(card)) {
    return false;
  }
  const tier = popularityTier(card);
  return Boolean(tier) && tier !== "none";
}

export function popularityTooltip(cardOrPopularity) {
  const popularity = cardOrPopularity?.popularity ?? cardOrPopularity;
  const tier = popularityTier(popularity);
  if (!tier) {
    return "";
  }
  const label = TIER_LABELS[tier];
  if (tier === "none") {
    return `${label} · need two Cardmarket price syncs to infer sales.`;
  }
  if (tier === "perfect") {
    const streak = Number(popularity?.saleStreakDays) || 0;
    const dayWord = streak === 1 ? "day" : "days";
    return `${label} · last sync sold, with sales inferred on ${streak} ${dayWord} in a row. Inferred from Cardmarket; sales volume is not published.`;
  }
  const saleCount = Number(popularity?.saleCount) || 0;
  const compared = Number(popularity?.comparedSyncs) || 0;
  const syncWord = compared === 1 ? "sync" : "syncs";
  return `${label} · sale averages changed on ${saleCount} of ${compared} ${syncWord}. Inferred from Cardmarket; sales volume is not published.`;
}

export function formatPopularityAverageChange(previous, current) {
  const previousNumber = Number(previous);
  const currentNumber = Number(current);
  const hasPrevious = previous != null && Number.isFinite(previousNumber);
  const hasCurrent = current != null && Number.isFinite(currentNumber);
  if (!hasPrevious && !hasCurrent) {
    return "—";
  }
  if (!hasPrevious) {
    return formatEuro(currentNumber);
  }
  if (!hasCurrent) {
    return formatEuro(previousNumber);
  }
  if (Math.abs(previousNumber - currentNumber) < 0.005) {
    return formatEuro(currentNumber);
  }
  return `${formatEuro(previousNumber)} → ${formatEuro(currentNumber)}`;
}

export function popularityChangeLabel(change) {
  return change?.saleInferred ? "Sale" : "Unchanged";
}

function localDayKey(syncedAt) {
  const date = new Date(syncedAt);
  if (Number.isNaN(date.getTime())) {
    return String(syncedAt || "");
  }
  return `${date.getFullYear()}-${date.getMonth() + 1}-${date.getDate()}`;
}

function sameChartValue(left, right) {
  if (left == null && right == null) {
    return true;
  }
  if (left == null || right == null) {
    return false;
  }
  return Math.abs(Number(left) - Number(right)) < 0.005;
}

function chartSeriesValue(point, key) {
  if (key === "avg1") {
    return chartMetric(point?.avg1 ?? point?.value);
  }
  return chartMetric(point?.[key]);
}

/** Keep orbs at the start and end of a flat run; hide unchanged in-between days. */
export function showChartSeriesOrb(points, index, key) {
  const list = Array.isArray(points) ? points : [];
  const value = chartSeriesValue(list[index], key);
  if (value == null) {
    return false;
  }
  let previous = null;
  for (let cursor = index - 1; cursor >= 0; cursor -= 1) {
    previous = chartSeriesValue(list[cursor], key);
    if (previous != null) {
      break;
    }
  }
  let next = null;
  for (let cursor = index + 1; cursor < list.length; cursor += 1) {
    next = chartSeriesValue(list[cursor], key);
    if (next != null) {
      break;
    }
  }
  if (previous == null || next == null) {
    return true;
  }
  return !sameChartValue(value, previous) || !sameChartValue(value, next);
}

function chartMetric(value) {
  if (value == null || Number.isNaN(Number(value))) {
    return null;
  }
  return Number(value);
}

export function popularityHistoryPoints(history) {
  const mapped = (Array.isArray(history) ? history : []).map((point) => {
    const avg1 = chartMetric(point?.avg1);
    return {
      syncedAt: point?.syncedAt,
      saleInferred: Boolean(point?.saleInferred),
      avg1,
      avg7: chartMetric(point?.avg7),
      avg30: chartMetric(point?.avg30),
      low: chartMetric(point?.low),
      trend: chartMetric(point?.trend),
      value: avg1,
    };
  });
  const collapsed = [];
  for (const point of mapped) {
    const previous = collapsed[collapsed.length - 1];
    if (
      previous
      && localDayKey(previous.syncedAt) === localDayKey(point.syncedAt)
      && sameChartValue(previous.avg1, point.avg1)
      && sameChartValue(previous.low, point.low)
      && sameChartValue(previous.trend, point.trend)
      && previous.saleInferred === point.saleInferred
    ) {
      collapsed[collapsed.length - 1] = point;
      continue;
    }
    collapsed.push(point);
  }
  return collapsed;
}

export function popularityChartStartIndex(points, startIndex) {
  const length = Array.isArray(points) ? points.length : 0;
  if (!length) {
    return 0;
  }
  const index = Number(startIndex);
  if (!Number.isInteger(index) || index < 0) {
    return 0;
  }
  return Math.min(index, length - 1);
}

export function popularityPointsFrom(points, startIndex) {
  const list = Array.isArray(points) ? points : [];
  return list.slice(popularityChartStartIndex(list, startIndex));
}

export function nextPopularityChartStart(points, currentStart, clickedIndex) {
  const length = Array.isArray(points) ? points.length : 0;
  if (!length) {
    return 0;
  }
  const clicked = Number(clickedIndex);
  const start = popularityChartStartIndex(points, currentStart);
  if (!Number.isInteger(clicked) || clicked < 0 || clicked >= length) {
    return start;
  }
  if (clicked === start && start > 0) {
    return 0;
  }
  return clicked;
}

export function popularityTodayAverage(points, key, latestValue) {
  const latest = chartMetric(latestValue);
  if (latest != null) {
    return latest;
  }
  const list = Array.isArray(points) ? points : [];
  for (let index = list.length - 1; index >= 0; index -= 1) {
    const value = chartMetric(list[index]?.[key]);
    if (value != null) {
      return value;
    }
  }
  return null;
}

export function popularityDetailSummary(popularity) {
  const tier = popularityTier(popularity);
  if (!tier || tier === "none") {
    return "Need two Cardmarket price syncs before sales can be inferred.";
  }
  if (tier === "perfect") {
    const streak = Number(popularity?.saleStreakDays) || 0;
    const dayWord = streak === 1 ? "day" : "days";
    return `${TIER_LABELS[tier]} · last sync sold, with sales inferred on ${streak} ${dayWord} in a row.`;
  }
  const saleCount = Number(popularity?.saleCount) || 0;
  const compared = Number(popularity?.comparedSyncs) || 0;
  const syncWord = compared === 1 ? "sync" : "syncs";
  return `${TIER_LABELS[tier]} · sale averages changed on ${saleCount} of ${compared} ${syncWord}.`;
}
