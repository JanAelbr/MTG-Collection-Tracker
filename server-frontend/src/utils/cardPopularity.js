import { formatEuro } from "./format";

const TIER_LABELS = {
  hot: "Hot",
  active: "Active",
  occasional: "Occasional",
  quiet: "Quiet",
  none: "No data",
};

export const POPULARITY_RATING_LEGEND = [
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
  if (tier === "hot") {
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

export function popularityDetailSummary(popularity) {
  const tier = popularityTier(popularity);
  if (!tier || tier === "none") {
    return "Need two Cardmarket price syncs before sales can be inferred.";
  }
  const saleCount = Number(popularity?.saleCount) || 0;
  const compared = Number(popularity?.comparedSyncs) || 0;
  const syncWord = compared === 1 ? "sync" : "syncs";
  return `${TIER_LABELS[tier]} · sale averages changed on ${saleCount} of ${compared} ${syncWord}.`;
}
