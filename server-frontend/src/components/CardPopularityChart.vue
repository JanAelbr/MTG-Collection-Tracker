<script setup>
import { computed, ref } from "vue";
import { formatEuro, formatSyncDate } from "../utils/format";

const props = defineProps({
  points: { type: Array, default: () => [] },
  strategyLabel: { type: String, default: "Trend" },
});

const width = 400;
const height = 148;
const padding = { top: 14, right: 12, bottom: 28, left: 52 };
const hovered = ref(null);
const plotRef = ref(null);

const plotted = computed(() =>
  props.points
    .map((point) => ({
      ...point,
      value: point.value == null || Number.isNaN(Number(point.value)) ? null : Number(point.value),
    }))
    .filter((point) => point.value != null),
);

function uniqueTicks(values) {
  const seen = new Set();
  return values.filter((value) => {
    const key = value.toFixed(4);
    if (seen.has(key)) {
      return false;
    }
    seen.add(key);
    return true;
  });
}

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
  const yTicks = uniqueTicks(range > 0 ? [yMax, (yMin + yMax) / 2, yMin] : [yMax, yMin]);
  const yLabels = yTicks.map((tick) => formatEuro(tick));
  const left = Math.max(
    padding.left,
    12 + Math.max(...yLabels.map((label) => label.length)) * 6.4,
  );
  const plotWidth = width - left - padding.right;
  const plotHeight = height - padding.top - padding.bottom;
  const lastIndex = Math.max(plotted.value.length - 1, 1);
  const yFor = (value) => padding.top + ((yMax - value) / (yMax - yMin || 1)) * plotHeight;
  const coords = plotted.value.map((point, index) => {
    const x = left + (index / lastIndex) * plotWidth;
    const y = yFor(point.value);
    return { ...point, x, y };
  });
  const midIndex = coords.length > 2 ? Math.round((coords.length - 1) / 2) : -1;
  return {
    coords,
    line: coords.map((point) => `${point.x},${point.y}`).join(" "),
    left,
    yTicks: yTicks.map((tick) => ({
      value: tick,
      y: yFor(tick),
      label: formatEuro(tick),
    })),
    firstLabel: formatSyncDate(coords[0]?.syncedAt, { compact: true }),
    midLabel: midIndex >= 0 ? formatSyncDate(coords[midIndex]?.syncedAt, { compact: true }) : "",
    midX: midIndex >= 0 ? coords[midIndex].x : 0,
    lastLabel: formatSyncDate(coords[coords.length - 1]?.syncedAt, { compact: true }),
  };
});

const tooltipStyle = computed(() => {
  if (!hovered.value) {
    return { display: "none" };
  }
  const plotWidth = plotRef.value?.clientWidth || width;
  const tipWidth = 140;
  const xPx = (hovered.value.x / width) * plotWidth;
  const left = `${(hovered.value.x / width) * 100}%`;
  const top = `${(hovered.value.y / height) * 100}%`;
  const preferAbove = hovered.value.y > height * 0.38;
  let translateX = "-50%";
  if (xPx + tipWidth / 2 > plotWidth - 4) {
    translateX = "-100%";
  } else if (xPx - tipWidth / 2 < 4) {
    translateX = "0";
  }
  return {
    left,
    top,
    transform: `translate(${translateX}, ${preferAbove ? "calc(-100% - 8px)" : "10px"})`,
  };
});
</script>

<template>
  <div class="card-popularity-chart">
    <div
      v-if="chart"
      ref="plotRef"
      class="card-popularity-chart-plot"
      @mouseleave="hovered = null"
    >
      <svg
        class="card-popularity-chart-svg"
        :viewBox="`0 0 ${width} ${height}`"
        role="img"
        :aria-label="`${strategyLabel} across recent price syncs`"
      >
        <line
          v-for="tick in chart.yTicks"
          :key="`grid-${tick.value}`"
          class="card-popularity-chart-grid"
          :x1="chart.left"
          :x2="width - padding.right"
          :y1="tick.y"
          :y2="tick.y"
        />
        <text
          v-for="tick in chart.yTicks"
          :key="`label-${tick.value}`"
          class="card-popularity-chart-label"
          :x="chart.left - 8"
          :y="tick.y + 4"
          text-anchor="end"
        >
          {{ tick.label }}
        </text>
        <polyline
          class="card-popularity-chart-line"
          fill="none"
          :points="chart.line"
        />
        <g
          v-for="point in chart.coords"
          :key="point.syncedAt"
        >
          <circle
            class="card-popularity-chart-hit"
            :cx="point.x"
            :cy="point.y"
            r="10"
            @mouseenter="hovered = point"
          />
          <circle
            class="card-popularity-chart-point"
            :class="{ 'is-sale': point.saleInferred }"
            :cx="point.x"
            :cy="point.y"
            r="3.5"
          />
        </g>
        <text
          class="card-popularity-chart-label"
          :x="chart.left"
          :y="height - 8"
        >
          {{ chart.firstLabel }}
        </text>
        <text
          v-if="chart.midLabel && chart.midLabel !== chart.firstLabel && chart.midLabel !== chart.lastLabel"
          class="card-popularity-chart-label"
          :x="chart.midX"
          :y="height - 8"
          text-anchor="middle"
        >
          {{ chart.midLabel }}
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
      <div
        v-if="hovered"
        class="card-popularity-chart-tooltip"
        :style="tooltipStyle"
      >
        <strong>{{ formatEuro(hovered.value) }}</strong>
        <span>{{ formatSyncDate(hovered.syncedAt) }}</span>
        <span v-if="hovered.saleInferred">Sale inferred</span>
      </div>
    </div>
    <p v-else class="card-detail-empty">
      No {{ strategyLabel.toLowerCase() }} history for these syncs yet.
    </p>
  </div>
</template>
