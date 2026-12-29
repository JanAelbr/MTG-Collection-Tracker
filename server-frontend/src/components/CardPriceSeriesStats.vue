<script setup>
import { computed } from "vue";
import { formatEuro, formatProfit } from "../utils/format";
import { priceSeriesStats, priceSeriesTrendLabel } from "../utils/priceSeriesStats";

const props = defineProps({
  points: { type: Array, default: () => [] },
});

const stats = computed(() => priceSeriesStats(props.points));

function formatVariance(value) {
  if (value == null || Number.isNaN(value)) {
    return "—";
  }
  if (value === 0) {
    return "0.00 €²";
  }
  const abs = Math.abs(value);
  const digits = abs >= 1 ? 2 : abs >= 0.01 ? 4 : 6;
  return `${value.toFixed(digits)} €²`;
}

function formatChange(statsValue) {
  if (statsValue?.change == null) {
    return "—";
  }
  const amount = formatProfit(statsValue.change);
  if (statsValue.changePct == null || Number.isNaN(statsValue.changePct)) {
    return amount;
  }
  const pct = `${statsValue.changePct >= 0 ? "+" : "−"}${Math.abs(statsValue.changePct).toFixed(1)}%`;
  return `${amount} (${pct})`;
}

const emptyRows = [
  { label: "Average", value: "—" },
  { label: "Median", value: "—" },
  { label: "Low", value: "—" },
  { label: "High", value: "—" },
  { label: "Range", value: "—" },
  { label: "Std. deviation", value: "—" },
  { label: "Variance", value: "—" },
  { label: "Change", value: "—" },
  { label: "Trend", value: "—" },
  { label: "Moves", value: "—" },
];

const rows = computed(() => {
  if (!stats.value) {
    return emptyRows;
  }
  const current = stats.value;
  return [
    { label: "Average", value: formatEuro(current.mean) },
    { label: "Median", value: formatEuro(current.median) },
    { label: "Low", value: formatEuro(current.min) },
    { label: "High", value: formatEuro(current.max) },
    { label: "Range", value: formatEuro(current.range) },
    { label: "Std. deviation", value: current.stdDev == null ? "—" : formatEuro(current.stdDev) },
    { label: "Variance", value: formatVariance(current.variance) },
    {
      label: "Change",
      value: formatChange(current),
      tone: current.change > 0 ? "is-up" : current.change < 0 ? "is-down" : "",
    },
    {
      label: "Trend",
      value: priceSeriesTrendLabel(current.trend),
      tone: current.trend === "up" ? "is-up" : current.trend === "down" ? "is-down" : "",
    },
    {
      label: "Moves",
      value: `${current.upMoves} up · ${current.downMoves} down`,
    },
  ];
});
</script>

<template>
  <dl class="card-price-series-stats">
    <div
      v-for="row in rows"
      :key="row.label"
      class="card-price-series-stats-item"
    >
      <dt>{{ row.label }}</dt>
      <dd :class="row.tone">{{ row.value }}</dd>
    </div>
  </dl>
</template>
