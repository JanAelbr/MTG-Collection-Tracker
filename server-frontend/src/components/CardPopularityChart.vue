<script setup>
import { computed, ref } from "vue";
import { euroChartAxis, formatAxisEuro } from "../utils/chartAxis";
import { formatEuro, formatSyncDate } from "../utils/format";

const props = defineProps({
  points: { type: Array, default: () => [] },
  purchaseValue: { type: [Number, String], default: null },
});

const width = 400;
const height = 204;
const padding = { top: 14, right: 12, bottom: 28, left: 52 };
const hovered = ref(null);
const plotRef = ref(null);
const hiddenSeries = ref({
  avg1: false,
  low: false,
  trend: false,
  purchase: false,
});

function metricValue(value) {
  return value == null || Number.isNaN(Number(value)) ? null : Number(value);
}

const plotted = computed(() =>
  props.points
    .map((point) => ({
      ...point,
      avg1: metricValue(point.avg1 ?? point.value),
      low: metricValue(point.low),
      trend: metricValue(point.trend),
    }))
    .filter((point) => point.avg1 != null || point.low != null || point.trend != null),
);

const boughtValue = computed(() => {
  const amount = metricValue(props.purchaseValue);
  return amount != null && amount > 0 ? amount : null;
});

function lineFrom(coords, key) {
  return coords
    .filter((point) => point[key] != null)
    .map((point) => `${point.x},${point[`${key}Y`]}`)
    .join(" ");
}

function seriesVisible(key) {
  return !hiddenSeries.value[key];
}

function toggleSeries(key) {
  hiddenSeries.value = {
    ...hiddenSeries.value,
    [key]: !hiddenSeries.value[key],
  };
}

const chart = computed(() => {
  const values = [];
  for (const point of plotted.value) {
    if (seriesVisible("avg1") && point.avg1 != null) {
      values.push(point.avg1);
    }
    if (seriesVisible("low") && point.low != null) {
      values.push(point.low);
    }
    if (seriesVisible("trend") && point.trend != null) {
      values.push(point.trend);
    }
  }
  if (!plotted.value.length) {
    return null;
  }
  if (seriesVisible("purchase") && boughtValue.value != null) {
    values.push(boughtValue.value);
  }
  if (!values.length) {
    values.push(0);
  }
  const max = Math.max(...values);
  const min = Math.min(...values);
  const { yMin, yMax, ticks: yTicks, digits } = euroChartAxis(max, min);
  const yLabels = yTicks.map((tick) => formatAxisEuro(tick, digits));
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
    const avg1Y = point.avg1 == null ? null : yFor(point.avg1);
    const lowY = point.low == null ? null : yFor(point.low);
    const trendY = point.trend == null ? null : yFor(point.trend);
    return {
      ...point,
      x,
      avg1Y,
      lowY,
      trendY,
      y: (seriesVisible("avg1") ? avg1Y : null)
        ?? (seriesVisible("low") ? lowY : null)
        ?? (seriesVisible("trend") ? trendY : null)
        ?? (seriesVisible("purchase") && boughtValue.value != null ? yFor(boughtValue.value) : null)
        ?? avg1Y
        ?? lowY
        ?? trendY,
    };
  });
  const midIndex = coords.length > 2 ? Math.round((coords.length - 1) / 2) : -1;
  const trendLine = lineFrom(coords, "trend");
  return {
    coords,
    avg1Line: lineFrom(coords, "avg1"),
    lowLine: lineFrom(coords, "low"),
    trendLine,
    hasTrend: Boolean(trendLine),
    purchaseValue: boughtValue.value,
    purchaseY: boughtValue.value == null ? null : yFor(boughtValue.value),
    left,
    yTicks: yTicks.map((tick) => ({
      value: tick,
      y: yFor(tick),
      label: formatAxisEuro(tick, digits),
    })),
    firstLabel: formatSyncDate(coords[0]?.syncedAt, { compact: true }),
    midLabel: midIndex >= 0 ? formatSyncDate(coords[midIndex]?.syncedAt, { compact: true }) : "",
    midX: midIndex >= 0 ? coords[midIndex].x : 0,
    lastLabel: formatSyncDate(coords[coords.length - 1]?.syncedAt, { compact: true }),
  };
});

function nearestPoint(clientX) {
  const plot = plotRef.value;
  const coords = chart.value?.coords || [];
  if (!plot || !coords.length) {
    return null;
  }
  const rect = plot.getBoundingClientRect();
  const x = ((clientX - rect.left) / Math.max(rect.width, 1)) * width;
  return coords.reduce((best, point) => (
    Math.abs(point.x - x) < Math.abs(best.x - x) ? point : best
  ));
}

function onPlotMove(event) {
  hovered.value = nearestPoint(event.clientX);
}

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
      @mousemove="onPlotMove"
      @mouseleave="hovered = null"
    >
      <svg
        class="card-popularity-chart-svg"
        :viewBox="`0 0 ${width} ${height}`"
        role="img"
        :aria-label="chart.hasTrend || chart.purchaseY != null
          ? 'Avg 1 day, Low, Trend, and purchase price across recent price syncs'
          : 'Avg 1 day and Low across recent price syncs'"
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
          v-if="chart.trendLine && seriesVisible('trend')"
          class="card-popularity-chart-trend-line"
          fill="none"
          :points="chart.trendLine"
        />
        <line
          v-if="chart.purchaseY != null && seriesVisible('purchase')"
          class="card-popularity-chart-purchase-line"
          :x1="chart.left"
          :x2="width - padding.right"
          :y1="chart.purchaseY"
          :y2="chart.purchaseY"
        />
        <polyline
          v-if="chart.lowLine && seriesVisible('low')"
          class="card-popularity-chart-line is-low"
          fill="none"
          :points="chart.lowLine"
        />
        <polyline
          v-if="chart.avg1Line && seriesVisible('avg1')"
          class="card-popularity-chart-line"
          fill="none"
          :points="chart.avg1Line"
        />
        <line
          v-if="hovered"
          class="card-popularity-chart-hover-line"
          :x1="hovered.x"
          :x2="hovered.x"
          :y1="padding.top"
          :y2="height - padding.bottom"
        />
        <g
          v-for="point in chart.coords"
          :key="point.syncedAt"
        >
          <circle
            v-if="point.lowY != null && seriesVisible('low')"
            class="card-popularity-chart-point is-low"
            :cx="point.x"
            :cy="point.lowY"
            r="3"
          />
          <circle
            v-if="point.avg1Y != null && seriesVisible('avg1')"
            class="card-popularity-chart-point"
            :class="{ 'is-sale': point.saleInferred }"
            :cx="point.x"
            :cy="point.avg1Y"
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
        <strong v-if="seriesVisible('avg1') && hovered.avg1 != null">Avg 1 day {{ formatEuro(hovered.avg1) }}</strong>
        <span v-if="seriesVisible('low') && hovered.low != null">Low {{ formatEuro(hovered.low) }}</span>
        <span v-if="seriesVisible('trend') && hovered.trend != null">Trend {{ formatEuro(hovered.trend) }}</span>
        <span v-if="seriesVisible('purchase') && chart.purchaseValue != null">Bought {{ formatEuro(chart.purchaseValue) }}</span>
        <span>{{ formatSyncDate(hovered.syncedAt) }}</span>
        <span v-if="seriesVisible('avg1') && hovered.saleInferred">Sale inferred</span>
      </div>
    </div>
    <div
      v-else
      class="card-popularity-chart-plot card-popularity-chart-empty"
    >
      <p class="card-detail-empty">
        No Avg 1 day history for these syncs yet.
      </p>
    </div>
    <div
      v-if="chart"
      class="card-popularity-chart-legend"
    >
      <button
        type="button"
        class="card-popularity-chart-legend-item"
        :class="{ 'is-hidden': !seriesVisible('avg1') }"
        :aria-pressed="seriesVisible('avg1') ? 'true' : 'false'"
        @click="toggleSeries('avg1')"
      >
        <span class="card-popularity-chart-swatch" />
        Avg 1 day
      </button>
      <button
        type="button"
        class="card-popularity-chart-legend-item"
        :class="{ 'is-hidden': !seriesVisible('low') }"
        :aria-pressed="seriesVisible('low') ? 'true' : 'false'"
        @click="toggleSeries('low')"
      >
        <span class="card-popularity-chart-swatch is-low" />
        Low
      </button>
      <button
        v-if="chart.hasTrend"
        type="button"
        class="card-popularity-chart-legend-item"
        :class="{ 'is-hidden': !seriesVisible('trend') }"
        :aria-pressed="seriesVisible('trend') ? 'true' : 'false'"
        @click="toggleSeries('trend')"
      >
        <span class="card-popularity-chart-swatch is-trend" />
        Trend
      </button>
      <button
        v-if="chart.purchaseY != null"
        type="button"
        class="card-popularity-chart-legend-item"
        :class="{ 'is-hidden': !seriesVisible('purchase') }"
        :aria-pressed="seriesVisible('purchase') ? 'true' : 'false'"
        @click="toggleSeries('purchase')"
      >
        <span class="card-popularity-chart-swatch is-purchase" />
        Bought
      </button>
    </div>
  </div>
</template>
