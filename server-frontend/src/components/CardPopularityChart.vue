<script setup>
import { computed } from "vue";
import { formatEuro, formatSyncStamp } from "../utils/format";

const props = defineProps({
  points: { type: Array, default: () => [] },
  strategyLabel: { type: String, default: "Trend" },
});

const width = 400;
const height = 132;
const padding = { top: 12, right: 10, bottom: 28, left: 46 };

const plotted = computed(() =>
  props.points
    .map((point) => ({
      ...point,
      value: point.value == null || Number.isNaN(Number(point.value)) ? null : Number(point.value),
    }))
    .filter((point) => point.value != null),
);

const chart = computed(() => {
  const values = plotted.value.map((point) => point.value);
  if (!values.length) {
    return null;
  }
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min;
  const pad = range > 0 ? range * 0.15 : Math.max(Math.abs(max) * 0.08, 0.02);
  const yMin = Math.max(0, min - pad);
  const yMax = max + pad;
  const yMinLabel = formatEuro(yMin);
  const yMaxLabel = formatEuro(yMax);
  const left = Math.max(
    padding.left,
    12 + Math.max(yMinLabel.length, yMaxLabel.length) * 6.2,
  );
  const plotWidth = width - left - padding.right;
  const plotHeight = height - padding.top - padding.bottom;
  const lastIndex = Math.max(plotted.value.length - 1, 1);
  const coords = plotted.value.map((point, index) => {
    const x = left + (index / lastIndex) * plotWidth;
    const y = padding.top + ((yMax - point.value) / (yMax - yMin || 1)) * plotHeight;
    return { ...point, x, y };
  });
  return {
    coords,
    line: coords.map((point) => `${point.x},${point.y}`).join(" "),
    left,
    yMin,
    yMax,
    yMinLabel,
    yMaxLabel,
    firstLabel: formatSyncStamp(coords[0]?.syncedAt, { compact: true }),
    lastLabel: formatSyncStamp(coords[coords.length - 1]?.syncedAt, { compact: true }),
  };
});
</script>

<template>
  <div class="card-popularity-chart">
    <svg
      v-if="chart"
      class="card-popularity-chart-svg"
      :viewBox="`0 0 ${width} ${height}`"
      role="img"
      :aria-label="`${strategyLabel} across recent price syncs`"
    >
      <line
        class="card-popularity-chart-axis"
        :x1="chart.left"
        :y1="padding.top"
        :x2="chart.left"
        :y2="height - padding.bottom"
      />
      <line
        class="card-popularity-chart-axis"
        :x1="chart.left"
        :y1="height - padding.bottom"
        :x2="width - padding.right"
        :y2="height - padding.bottom"
      />
      <text
        class="card-popularity-chart-label"
        :x="chart.left - 6"
        :y="padding.top + 4"
        text-anchor="end"
      >
        {{ chart.yMaxLabel }}
      </text>
      <text
        class="card-popularity-chart-label"
        :x="chart.left - 6"
        :y="height - padding.bottom"
        text-anchor="end"
      >
        {{ chart.yMinLabel }}
      </text>
      <polyline
        class="card-popularity-chart-line"
        fill="none"
        :points="chart.line"
      />
      <circle
        v-for="point in chart.coords"
        :key="point.syncedAt"
        class="card-popularity-chart-point"
        :class="{ 'is-sale': point.saleInferred }"
        :cx="point.x"
        :cy="point.y"
        r="3.5"
      >
        <title>{{ formatSyncStamp(point.syncedAt) }} · {{ formatEuro(point.value) }}{{ point.saleInferred ? " · sale inferred" : "" }}</title>
      </circle>
      <text
        class="card-popularity-chart-label"
        :x="chart.left"
        :y="height - 8"
      >
        {{ chart.firstLabel }}
      </text>
      <text
        class="card-popularity-chart-label"
        :x="width - padding.right"
        :y="height - 8"
        text-anchor="end"
      >
        {{ chart.lastLabel }}
      </text>
    </svg>
    <p v-else class="card-detail-empty">
      No {{ strategyLabel.toLowerCase() }} history for these syncs yet.
    </p>
  </div>
</template>
