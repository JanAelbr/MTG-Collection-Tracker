<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { euroChartAxis, formatAxisEuro } from "../utils/chartAxis";
import { chartTooltipBox, placeChartTooltip } from "../utils/chartTooltip";
import {
  nextPopularityChartStart,
  popularityChartStartIndex,
  showChartSeriesOrb,
} from "../utils/cardPopularity";
import { formatEuro, formatSyncDate } from "../utils/format";

const props = defineProps({
  points: { type: Array, default: () => [] },
  purchaseValue: { type: [Number, String], default: null },
  avg7: { type: [Number, String], default: null },
  avg30: { type: [Number, String], default: null },
  startIndex: { type: Number, default: 0 },
});

const emit = defineEmits(["update:startIndex"]);

const width = 400;
const height = 204;
const padding = { top: 14, right: 12, bottom: 28, left: 52 };
const hovered = ref(null);
const plotRef = ref(null);
const tooltipRef = ref(null);
const tooltipTick = ref(0);
const hiddenSeries = ref({
  avg1: false,
  low: false,
  trend: false,
  avg7: true,
  avg30: true,
  purchase: false,
});

function metricValue(value) {
  return value == null || Number.isNaN(Number(value)) ? null : Number(value);
}

const startIndex = computed(() => popularityChartStartIndex(props.points, props.startIndex));

const plotted = computed(() =>
  props.points
    .map((point, index) => ({
      ...point,
      sourceIndex: index,
      avg1: metricValue(point.avg1 ?? point.value),
      low: metricValue(point.low),
      trend: metricValue(point.trend),
    }))
    .filter((point) => (
      point.sourceIndex >= startIndex.value
      && (point.avg1 != null || point.low != null || point.trend != null)
    )),
);

const boughtValue = computed(() => {
  const amount = metricValue(props.purchaseValue);
  return amount != null && amount > 0 ? amount : null;
});

const todayAvg7 = computed(() => metricValue(props.avg7));
const todayAvg30 = computed(() => metricValue(props.avg30));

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
  if (seriesVisible("avg7") && todayAvg7.value != null) {
    values.push(todayAvg7.value);
  }
  if (seriesVisible("avg30") && todayAvg30.value != null) {
    values.push(todayAvg30.value);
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
        ?? (seriesVisible("avg7") && todayAvg7.value != null ? yFor(todayAvg7.value) : null)
        ?? (seriesVisible("avg30") && todayAvg30.value != null ? yFor(todayAvg30.value) : null)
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
    avg7Value: todayAvg7.value,
    avg7Y: todayAvg7.value == null ? null : yFor(todayAvg7.value),
    avg30Value: todayAvg30.value,
    avg30Y: todayAvg30.value == null ? null : yFor(todayAvg30.value),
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
    fromLabel: startIndex.value > 0 ? formatSyncDate(coords[0]?.syncedAt) : "",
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

function onPlotClick(event) {
  const point = nearestPoint(event.clientX);
  if (!point) {
    return;
  }
  emit(
    "update:startIndex",
    nextPopularityChartStart(props.points, startIndex.value, point.sourceIndex),
  );
}

function clearHover() {
  hovered.value = null;
}

function bumpTooltip() {
  tooltipTick.value += 1;
}

watch(hovered, async (value) => {
  if (!value) {
    return;
  }
  await nextTick();
  bumpTooltip();
});

onMounted(() => {
  window.addEventListener("scroll", clearHover, true);
  window.addEventListener("resize", bumpTooltip);
});

onBeforeUnmount(() => {
  window.removeEventListener("scroll", clearHover, true);
  window.removeEventListener("resize", bumpTooltip);
});

const tooltipStyle = computed(() => {
  tooltipTick.value;
  if (!hovered.value) {
    return { display: "none" };
  }
  const plot = plotRef.value;
  if (!plot) {
    return { display: "none" };
  }
  const rect = plot.getBoundingClientRect();
  const placed = placeChartTooltip({
    anchorX: rect.left + (hovered.value.x / width) * rect.width,
    anchorY: rect.top + (hovered.value.y / height) * rect.height,
    ...chartTooltipBox(tooltipRef.value, 140, 132),
  });
  return {
    left: `${placed.left}px`,
    top: `${placed.top}px`,
    transform: "none",
  };
});

const clickHint = computed(() => {
  if (!hovered.value) {
    return "";
  }
  if (startIndex.value > 0 && hovered.value.sourceIndex === startIndex.value) {
    return "Click to show full history";
  }
  return "Click to recalculate from here";
});
</script>

<template>
  <div class="card-popularity-chart">
    <div
      v-if="chart"
      ref="plotRef"
      class="card-popularity-chart-plot"
      @mousemove="onPlotMove"
      @mouseleave="clearHover"
      @click="onPlotClick"
    >
      <svg
        class="card-popularity-chart-svg"
        :viewBox="`0 0 ${width} ${height}`"
        role="img"
        :aria-label="chart.hasTrend || chart.purchaseY != null || chart.avg7Y != null || chart.avg30Y != null
          ? 'Avg 1 day, Low, Trend, Avg 7, Avg 30, and purchase price across recent price syncs'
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
          v-if="chart.avg7Y != null && seriesVisible('avg7')"
          class="card-popularity-chart-avg7-line"
          :x1="chart.left"
          :x2="width - padding.right"
          :y1="chart.avg7Y"
          :y2="chart.avg7Y"
        />
        <line
          v-if="chart.avg30Y != null && seriesVisible('avg30')"
          class="card-popularity-chart-avg30-line"
          :x1="chart.left"
          :x2="width - padding.right"
          :y1="chart.avg30Y"
          :y2="chart.avg30Y"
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
          v-for="(point, index) in chart.coords"
          :key="point.syncedAt"
        >
          <circle
            v-if="startIndex > 0 && point.sourceIndex === startIndex"
            class="card-popularity-chart-start"
            :cx="point.x"
            :cy="point.y"
            r="6.5"
          />
          <circle
            v-if="point.lowY != null && seriesVisible('low') && showChartSeriesOrb(chart.coords, index, 'low')"
            class="card-popularity-chart-point is-low"
            :cx="point.x"
            :cy="point.lowY"
            r="3"
          />
          <circle
            v-if="point.avg1Y != null && seriesVisible('avg1') && showChartSeriesOrb(chart.coords, index, 'avg1')"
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
      <Teleport to="body">
        <div
          v-if="hovered"
          ref="tooltipRef"
          class="card-popularity-chart-tooltip"
          :style="tooltipStyle"
        >
          <strong v-if="seriesVisible('avg1') && hovered.avg1 != null">Avg 1 day {{ formatEuro(hovered.avg1) }}</strong>
          <span v-if="seriesVisible('low') && hovered.low != null">Low {{ formatEuro(hovered.low) }}</span>
          <span v-if="seriesVisible('trend') && hovered.trend != null">Trend {{ formatEuro(hovered.trend) }}</span>
          <span v-if="seriesVisible('avg7') && chart.avg7Value != null">Avg 7 {{ formatEuro(chart.avg7Value) }}</span>
          <span v-if="seriesVisible('avg30') && chart.avg30Value != null">Avg 30 {{ formatEuro(chart.avg30Value) }}</span>
          <span v-if="seriesVisible('purchase') && chart.purchaseValue != null">Bought {{ formatEuro(chart.purchaseValue) }}</span>
          <span>{{ formatSyncDate(hovered.syncedAt) }}</span>
          <span v-if="seriesVisible('avg1') && hovered.saleInferred">Sale inferred</span>
          <span v-if="clickHint">{{ clickHint }}</span>
        </div>
      </Teleport>
    </div>
    <div
      v-else
      class="card-popularity-chart-plot card-popularity-chart-empty"
    >
      <p class="card-detail-empty">
        No Avg 1 day history for these syncs yet.
      </p>
    </div>
    <p
      v-if="chart?.fromLabel"
      class="card-popularity-chart-from"
    >
      From {{ chart.fromLabel }}
    </p>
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
        v-if="chart.avg7Y != null"
        type="button"
        class="card-popularity-chart-legend-item"
        :class="{ 'is-hidden': !seriesVisible('avg7') }"
        :aria-pressed="seriesVisible('avg7') ? 'true' : 'false'"
        @click="toggleSeries('avg7')"
      >
        <span class="card-popularity-chart-swatch is-avg7" />
        Avg 7
      </button>
      <button
        v-if="chart.avg30Y != null"
        type="button"
        class="card-popularity-chart-legend-item"
        :class="{ 'is-hidden': !seriesVisible('avg30') }"
        :aria-pressed="seriesVisible('avg30') ? 'true' : 'false'"
        @click="toggleSeries('avg30')"
      >
        <span class="card-popularity-chart-swatch is-avg30" />
        Avg 30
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
