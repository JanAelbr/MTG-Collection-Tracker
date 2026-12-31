<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { chartTooltipBox, placeChartTooltip } from "../utils/chartTooltip";
import { formatPercentChange } from "../utils/format";
import {
  formatHistoryAxisValue,
  formatHistoryPlotValue,
  historyBaselineValue,
  historyCopyChangeBreaksLine,
  historyVisibleCalendarTicks,
  historyDateFraction,
  historyDefaultBaselineIndex,
  historyPlotFromZero,
  historySeriesCardScope,
  normalizeHistoryView,
  rebaseSeriesValues,
} from "../utils/breakdownHistory";
import { TYPE_CHART_COLORS } from "../utils/mtgTheme";
import StatsIcon from "./StatsIcon.vue";

const props = defineProps({
  title: { type: String, default: "" },
  showTitle: { type: Boolean, default: true },
  dates: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] },
  source: { type: String, default: "" },
  metric: { type: String, default: "value" },
  scale: { type: String, default: "absolute" },
  emptyLabel: { type: String, default: "No snapshots yet." },
});

const emit = defineEmits(["open-series"]);

const COPY_CHANGE_COLOR = "#ad1457";
const DEFAULT_WIDTH = 640;
const DEFAULT_HEIGHT = 220;
const width = ref(DEFAULT_WIDTH);
const height = ref(DEFAULT_HEIGHT);
const view = computed(() => normalizeHistoryView({ metric: props.metric, scale: props.scale }));
const padding = computed(() => ({
  top: 16,
  right: 16,
  bottom: 36,
  left: view.value.metric === "change" && view.value.scale === "absolute" ? 76 : 64,
}));
const plotWidth = computed(() => Math.max(1, width.value - padding.value.left - padding.value.right));
const plotHeight = computed(() => Math.max(1, height.value - padding.value.top - padding.value.bottom));
const hoveredIndex = ref(null);
const plotRef = ref(null);
const svgRef = ref(null);
const tooltipRef = ref(null);
const tooltipTick = ref(0);
const baselineIndex = ref(0);
const defaultBaselineIndex = computed(() => (
  historyDefaultBaselineIndex(props.series, props.dates.length)
));
let plotObserver = null;

function syncPlotSize() {
  const el = plotRef.value;
  if (!el) {
    return;
  }
  const nextWidth = Math.max(1, Math.round(el.clientWidth));
  const nextHeight = Math.max(1, Math.round(el.clientHeight));
  if (nextWidth !== width.value) {
    width.value = nextWidth;
  }
  if (nextHeight !== height.value) {
    height.value = nextHeight;
  }
}

watch(plotRef, (el) => {
  plotObserver?.disconnect();
  plotObserver = null;
  if (!el) {
    return;
  }
  syncPlotSize();
  if (typeof ResizeObserver === "undefined") {
    return;
  }
  plotObserver = new ResizeObserver(() => syncPlotSize());
  plotObserver.observe(el);
});

function clearHover() {
  hoveredIndex.value = null;
}

function bumpTooltip() {
  tooltipTick.value += 1;
}

watch(hoveredIndex, async (value) => {
  if (value == null) {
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
  plotObserver?.disconnect();
  window.removeEventListener("scroll", clearHover, true);
  window.removeEventListener("resize", bumpTooltip);
});

watch(
  () => [
    props.dates.join("|"),
    props.series.map((item) => `${item.id}:${(item.copies || []).join(",")}`).join("|"),
  ].join("::"),
  () => {
    baselineIndex.value = defaultBaselineIndex.value;
  },
  { immediate: true },
);

const hasPoints = computed(() => props.dates.length > 0 && props.series.some((item) => item.values?.length));
const baselineDate = computed(() => props.dates[baselineIndex.value] || props.dates[0] || "");
const plottedSeries = computed(() => props.series.map((item) => ({
  ...item,
  values: rebaseSeriesValues(
    item.rawValues || item.values || [],
    view.value,
    baselineIndex.value,
    item.copies || [],
  ),
})));

function plotValues() {
  const values = [];
  for (const item of plottedSeries.value) {
    for (const value of item.values || []) {
      values.push(Number(value) || 0);
    }
  }
  return values;
}

function niceStep(span) {
  if (!Number.isFinite(span) || span <= 0) {
    return 1;
  }
  const raw = span / 4;
  const mag = 10 ** Math.floor(Math.log10(raw));
  if (!Number.isFinite(mag) || mag <= 0) {
    return span;
  }
  const norm = raw / mag;
  return (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * mag;
}

const yDomain = computed(() => {
  const values = plotValues().filter((value) => Number.isFinite(value));
  let min = values.length ? Math.min(...values) : 0;
  let max = values.length ? Math.max(...values) : 1;
  if (!Number.isFinite(min) || !Number.isFinite(max)) {
    return { min: 0, max: 1 };
  }
  if (historyPlotFromZero(view.value)) {
    min = Math.min(0, min);
    max = Math.max(0, max, 1);
    return { min, max };
  }
  if (view.value.metric === "change") {
    if (min > 0) {
      min = 0;
    }
    if (max < 0) {
      max = 0;
    }
  }
  if (min === max) {
    const bump = view.value.scale === "relative" ? 5 : Math.max(1, Math.abs(min) * 0.05);
    min -= bump;
    max += bump;
  }
  const pad = (max - min) * 0.08;
  return { min: min - pad, max: max + pad };
});

const yTicks = computed(() => {
  const { min, max } = yDomain.value;
  const span = max - min;
  const step = niceStep(span);
  const start = Math.floor(min / step) * step;
  const ticks = [];
  const limit = 8;
  for (let index = 0; index <= limit; index += 1) {
    const value = Number((start + index * step).toFixed(8));
    if (value > max + step / 2) {
      break;
    }
    ticks.push(value);
  }
  if (min <= 0 && max >= 0 && !ticks.some((tick) => Math.abs(tick) < step / 4)) {
    ticks.push(0);
    ticks.sort((left, right) => left - right);
  }
  return ticks.length ? ticks : [0];
});

const scaleMin = computed(() => Math.min(yDomain.value.min, yTicks.value[0]));
const scaleMax = computed(() => Math.max(
  yDomain.value.max,
  yTicks.value[yTicks.value.length - 1],
  scaleMin.value + 1,
));

function xForFraction(fraction) {
  return padding.value.left + fraction * plotWidth.value;
}

function xFor(index) {
  return xForFraction(historyDateFraction(props.dates, index));
}

const xTicks = computed(() => historyVisibleCalendarTicks(
  props.dates,
  plotWidth.value,
  padding.value,
));

function yFor(value) {
  const amount = Number(value) || 0;
  const range = scaleMax.value - scaleMin.value;
  if (!(range > 0) || !Number.isFinite(range)) {
    return padding.value.top + plotHeight.value;
  }
  return padding.value.top + plotHeight.value - ((amount - scaleMin.value) / range) * plotHeight.value;
}

function linePaths(item) {
  const values = item?.values || [];
  const rawValues = item?.rawValues || values;
  const paths = [];
  let commands = [];
  values.forEach((value, index) => {
    const point = `${xFor(index)} ${yFor(value)}`;
    if (index === 0 || historyCopyChangeBreaksLine(item.copies, rawValues, index)) {
      if (commands.length) {
        paths.push(commands.join(" "));
      }
      commands = [`M ${point}`];
      return;
    }
    commands.push(`L ${point}`);
  });
  if (commands.length) {
    paths.push(commands.join(" "));
  }
  return paths.filter((path) => path.includes("L"));
}

function formatY(value) {
  return formatHistoryAxisValue(value, view.value);
}

function formatPlot(value) {
  return formatHistoryPlotValue(value, view.value);
}

function seriesColor(index) {
  return TYPE_CHART_COLORS[index % TYPE_CHART_COLORS.length];
}

function seriesScope(item) {
  return historySeriesCardScope(props.source, item);
}

function openSeries(item) {
  const scope = seriesScope(item);
  if (scope) {
    emit("open-series", scope);
  }
}

function seriesRawValues(item) {
  return item?.rawValues || item?.values || [];
}

function seriesLegendValue(item) {
  const plotted = rebaseSeriesValues(
    seriesRawValues(item),
    view.value,
    baselineIndex.value,
    item.copies || [],
  );
  return plotted.at(-1);
}

function seriesChange(item) {
  if (view.value.metric === "change" && view.value.scale === "relative") {
    return "";
  }
  const values = seriesRawValues(item);
  if (!values.length) {
    return "";
  }
  const first = historyBaselineValue(values, baselineIndex.value);
  const delta = view.value.metric === "change"
    ? rebaseSeriesValues(
      values,
      { metric: "change", scale: "absolute" },
      baselineIndex.value,
      item.copies || [],
    ).at(-1)
    : (values.at(-1) == null || first == null ? null : Number(values.at(-1)) - Number(first));
  return formatPercentChange(delta, first).trim();
}

function nearestDateIndex(clientX) {
  const svg = svgRef.value;
  const dates = props.dates || [];
  if (!svg || !dates.length) {
    return null;
  }
  const rect = svg.getBoundingClientRect();
  const x = ((clientX - rect.left) / Math.max(rect.width, 1)) * width.value;
  let bestIndex = 0;
  let bestDistance = Math.abs(xFor(0) - x);
  for (let index = 1; index < dates.length; index += 1) {
    const distance = Math.abs(xFor(index) - x);
    if (distance < bestDistance) {
      bestIndex = index;
      bestDistance = distance;
    }
  }
  return bestIndex;
}

function onPlotMove(event) {
  hoveredIndex.value = nearestDateIndex(event.clientX);
}

function selectBaseline(index) {
  if (index == null || index < 0) {
    return;
  }
  baselineIndex.value = baselineIndex.value === index
    ? defaultBaselineIndex.value
    : index;
}

function onPlotClick(event) {
  selectBaseline(nearestDateIndex(event.clientX));
}

function copyDeltaLabel(delta) {
  const amount = Number(delta) || 0;
  if (!amount) {
    return "";
  }
  const noun = Math.abs(amount) === 1 ? "copy" : "copies";
  const sign = amount > 0 ? "+" : "−";
  return `${sign}${Math.abs(amount)} ${noun}`;
}

const dots = computed(() => {
  const items = [];
  plottedSeries.value.forEach((item, seriesIndex) => {
    (item.values || []).forEach((value, index) => {
      const raw = item.rawValues || item.values || [];
      const previousRaw = index > 0 ? raw[index - 1] : null;
      const currentRaw = raw[index];
      const copies = Number(item.copies?.[index]) || 0;
      const previousCopies = index > 0 ? (Number(item.copies?.[index - 1]) || 0) : copies;
      const copyDelta = index > 0 ? copies - previousCopies : 0;
      items.push({
        key: `${item.id}-${index}`,
        index,
        x: xFor(index),
        y: yFor(value),
        color: copyDelta ? COPY_CHANGE_COLOR : seriesColor(seriesIndex),
        date: props.dates[index] || "",
        label: item.label,
        value: Number(value) || 0,
        copies,
        copyDelta,
        copyDeltaLabel: copyDeltaLabel(copyDelta),
        isBaseline: index === baselineIndex.value,
        change: historyPlotFromZero(view.value)
          ? formatPercentChange(
            previousRaw == null ? null : Number(currentRaw) - Number(previousRaw),
            previousRaw,
          ).trim()
          : "",
      });
    });
  });
  return items;
});

const hoveredDay = computed(() => {
  const index = hoveredIndex.value;
  if (index == null || !props.dates[index]) {
    return null;
  }
  const rows = dots.value.filter((dot) => dot.index === index);
  if (!rows.length) {
    return null;
  }
  const y = Math.min(...rows.map((row) => row.y));
  return {
    index,
    x: xFor(index),
    y,
    date: props.dates[index] || "",
    rows,
  };
});

function tooltipPlacement(day) {
  tooltipTick.value;
  const svg = svgRef.value;
  if (!svg || !day) {
    return null;
  }
  const rect = svg.getBoundingClientRect();
  const estimatedHeight = 56 + (day.rows?.length || 1) * 36;
  const placed = placeChartTooltip({
    anchorX: rect.left + (day.x / width.value) * rect.width,
    anchorY: rect.top + (day.y / height.value) * rect.height,
    ...chartTooltipBox(tooltipRef.value, 220, estimatedHeight),
  });
  return {
    left: `${placed.left}px`,
    top: `${placed.top}px`,
    transform: "none",
  };
}

const tooltipStyle = computed(() => {
  if (!hoveredDay.value || !hasPoints.value) {
    return { display: "none" };
  }
  return tooltipPlacement(hoveredDay.value) || { display: "none" };
});
</script>

<template>
  <section class="breakdown-history-chart">
    <h3 v-if="showTitle" class="deck-breakdown-chart-title">{{ title }}</h3>
    <p v-if="!hasPoints" class="deck-breakdown-chart-empty">{{ emptyLabel }}</p>
    <template v-else>
      <div
        ref="plotRef"
        class="breakdown-history-plot"
        @mousemove="onPlotMove"
        @mouseleave="hoveredIndex = null"
        @click="onPlotClick"
      >
        <svg
          ref="svgRef"
          class="breakdown-history-svg"
          :viewBox="`0 0 ${width} ${height}`"
          preserveAspectRatio="xMinYMin meet"
          role="img"
          :aria-label="title"
        >
          <line
            v-for="tick in yTicks"
            :key="`y-${tick}`"
            class="breakdown-history-grid"
            :x1="padding.left"
            :x2="width - padding.right"
            :y1="yFor(tick)"
            :y2="yFor(tick)"
          />
          <line
            v-if="scaleMin < 0 && scaleMax > 0"
            class="breakdown-history-zero"
            :x1="padding.left"
            :x2="width - padding.right"
            :y1="yFor(0)"
            :y2="yFor(0)"
          />
          <line
            v-if="hoveredDay"
            class="breakdown-history-hover-line"
            :x1="hoveredDay.x"
            :x2="hoveredDay.x"
            :y1="padding.top"
            :y2="height - padding.bottom"
          />
          <text
            v-for="tick in yTicks"
            :key="`yl-${tick}`"
            class="breakdown-history-axis"
            :x="padding.left - 8"
            :y="yFor(tick) + 4"
            text-anchor="end"
          >
            {{ formatY(tick) }}
          </text>
          <text
            v-for="tick in xTicks"
            :key="tick.key"
            class="breakdown-history-axis"
            :x="xForFraction(tick.fraction)"
            :y="height - 10"
            :text-anchor="tick.anchor"
          >
            {{ tick.label }}
          </text>
          <template v-for="(item, index) in plottedSeries" :key="item.id">
            <path
              v-for="(path, pathIndex) in linePaths(item)"
              :key="`${item.id}-${pathIndex}`"
              class="breakdown-history-line"
              :d="path"
              fill="none"
              :stroke="seriesColor(index)"
              stroke-width="2.5"
              stroke-linejoin="round"
              stroke-linecap="round"
            />
          </template>
          <g v-for="dot in dots" :key="dot.key">
            <circle
              class="breakdown-history-hit"
              :cx="dot.x"
              :cy="dot.y"
              r="10"
              fill="transparent"
            />
            <circle
              v-if="dot.isBaseline"
              :cx="dot.x"
              :cy="dot.y"
              r="6"
              fill="none"
              :stroke="dot.color"
              stroke-width="1.75"
              pointer-events="none"
            />
            <rect
              v-if="dot.copyDelta"
              :x="dot.x - 4"
              :y="dot.y - 4"
              width="8"
              height="8"
              :fill="dot.color"
              pointer-events="none"
            />
            <circle
              v-else
              :cx="dot.x"
              :cy="dot.y"
              r="3.5"
              :fill="dot.color"
              pointer-events="none"
            />
          </g>
        </svg>
      </div>
      <Teleport to="body">
        <div
          v-if="hoveredDay"
          ref="tooltipRef"
          class="breakdown-history-tooltip"
          :style="tooltipStyle"
        >
          <strong>{{ hoveredDay.date }}</strong>
          <span
            v-for="row in hoveredDay.rows"
            :key="row.key"
            class="breakdown-history-tooltip-row"
          >
            <span class="breakdown-history-tooltip-swatch" :style="{ background: row.color }" />
            <span class="breakdown-history-tooltip-copy">
              <strong>{{ row.label }}</strong>
              <span>
                {{ formatPlot(row.value) }}
                <template v-if="row.change"> {{ row.change }}</template>
              </span>
              <span v-if="row.copies || row.copyDeltaLabel">
                <template v-if="row.copies">{{ row.copies }} {{ row.copies === 1 ? "copy" : "copies" }}</template>
                <template v-if="row.copyDeltaLabel"> · {{ row.copyDeltaLabel }}</template>
              </span>
            </span>
          </span>
          <span class="breakdown-history-tooltip-hint">Click to measure % from here</span>
        </div>
      </Teleport>
      <p v-if="baselineDate" class="breakdown-history-baseline">
        <StatsIcon name="history" />
        % from {{ baselineDate }}
      </p>
      <ul class="breakdown-history-legend">
        <li v-for="(item, index) in series" :key="item.id">
          <span class="breakdown-history-swatch" :style="{ background: seriesColor(index) }" />
          <button
            v-if="seriesScope(item)"
            type="button"
            class="breakdown-history-legend-link"
            @click="openSeries(item)"
          >
            {{ item.label }}
          </button>
          <span v-else>{{ item.label }}</span>
          <strong>
            {{ formatPlot(seriesLegendValue(item)) }}
            <span v-if="seriesChange(item)" class="breakdown-history-change">{{ seriesChange(item) }}</span>
          </strong>
        </li>
      </ul>
    </template>
  </section>
</template>
