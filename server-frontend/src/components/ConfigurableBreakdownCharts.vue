<script setup>
import "../styles/stats.css";
import { computed, ref, watch } from "vue";
import BreakdownHistoryChart from "./BreakdownHistoryChart.vue";
import CollectionTilesModal from "./CollectionTilesModal.vue";
import StatsIcon from "./StatsIcon.vue";
import StorageLocationIcon from "./StorageLocationIcon.vue";
import {
  DEDICATED_BREAKDOWN_CHARTS,
  loadBreakdownCharts,
  normalizeBreakdownChart,
  saveBreakdownCharts,
} from "../utils/breakdownCharts";
import { STATS_HISTORY_VIEW_KEY, useHistoryView } from "../composables/historyView";
import {
  HISTORY_METRIC_CHANGE,
  HISTORY_METRIC_VALUE,
  HISTORY_SCALE_ABSOLUTE,
  HISTORY_SCALE_RELATIVE,
  HISTORY_TOP_SERIES,
  buildHistoryChartView,
  formatHistoryPlotValue,
  historySourceOptions,
  groupArtStyleSeriesOptions,
  seriesPickerOptions,
} from "../utils/breakdownHistory";
import { scryfallSetIconUri } from "../utils/scryfall";

const props = defineProps({
  history: { type: Object, default: () => ({ points: [], hasArtStyles: false }) },
  storageKey: { type: String, default: STATS_HISTORY_VIEW_KEY },
});

const HISTORY_CHART_DEFAULTS = DEDICATED_BREAKDOWN_CHARTS.map((item) => ({
  ...item,
  series: HISTORY_TOP_SERIES,
}));

const sources = computed(() => historySourceOptions(props.history));
const points = computed(() => props.history?.points || []);
const options = computed(() => ({
  sources: sources.value,
  history: props.history,
  defaults: HISTORY_CHART_DEFAULTS,
}));

const { historyView, setHistoryView } = useHistoryView(props.storageKey);
const charts = ref(loadBreakdownCharts(props.storageKey, options.value));
const tilesModal = ref(null);
const collapsedArtSets = ref({});

watch(
  () => [props.storageKey, sources.value.map((source) => source.id).join("|")],
  () => {
    charts.value = loadBreakdownCharts(props.storageKey, options.value);
  },
);

watch(
  () => points.value.map((point) => point.date).join("|"),
  () => {
    if (!charts.value.some((chart) => !chart.series || chart.series === HISTORY_TOP_SERIES)) {
      return;
    }
    const resolved = loadBreakdownCharts(props.storageKey, options.value);
    charts.value = charts.value.map((chart, index) => (
      chart.series && chart.series !== HISTORY_TOP_SERIES ? chart : (resolved[index] || chart)
    ));
  },
);

function persist() {
  saveBreakdownCharts(props.storageKey, charts.value, options.value);
}

const chartViews = computed(() => charts.value.map((chart) => (
  buildHistoryChartView(points.value, { ...chart, ...historyView.value })
)));

const artStyleGroups = computed(() => (
  groupArtStyleSeriesOptions(points.value, historyView.value)
));

const seriesChoiceLists = computed(() => charts.value.map((chart) => (
  chart.source === "all" || chart.source === "artStyle"
    ? []
    : seriesPickerOptions(points.value, chart.source, historyView.value)
)));

function chartTitle(chart) {
  return sources.value.find((item) => item.id === chart.source)?.label || chart.source;
}

function chartIcon(source) {
  if (source === "set") {
    return "set";
  }
  if (source === "artStyle") {
    return "art";
  }
  if (source === "storage") {
    return "storage";
  }
  return "all";
}

const failedSetIcons = ref({});

function setSeriesIcon(setCode) {
  return scryfallSetIconUri(setCode);
}

function showSetSeriesIcon(setCode) {
  return Boolean(setSeriesIcon(setCode)) && !failedSetIcons.value[setCode];
}

function markSetIconFailed(setCode) {
  const key = String(setCode || "");
  if (!key || failedSetIcons.value[key]) {
    return;
  }
  failedSetIcons.value = { ...failedSetIcons.value, [key]: true };
}

function storageSeriesType(seriesId) {
  const id = String(seriesId || "");
  if (id.startsWith("binder:")) {
    return "binder";
  }
  if (id.startsWith("deck:")) {
    return "deck";
  }
  return "storage";
}

function artSetOpen(setCode) {
  return !collapsedArtSets.value[setCode];
}

function toggleArtSet(setCode) {
  collapsedArtSets.value = {
    ...collapsedArtSets.value,
    [setCode]: artSetOpen(setCode),
  };
}

function seriesValueClass(value) {
  if (historyView.value.metric !== HISTORY_METRIC_CHANGE) {
    return "";
  }
  const amount = Number(value);
  if (!Number.isFinite(amount) || amount === 0) {
    return "";
  }
  return amount > 0 ? "reports-gain" : "reports-loss";
}

function updateChart(index, patch) {
  const current = charts.value[index];
  const next = [...charts.value];
  next[index] = normalizeBreakdownChart(
    { ...current, ...patch, id: current.id, source: current.source },
    options.value,
  );
  charts.value = next;
  persist();
}

function openSeriesTiles(scope) {
  tilesModal.value = scope;
}

function closeSeriesTiles() {
  tilesModal.value = null;
}
</script>

<template>
  <div class="breakdown-charts">
    <div class="breakdown-charts-toolbar">
      <div class="button-group" role="group" aria-label="History metric">
        <button
          type="button"
          class="filter-button"
          :class="{ active: historyView.metric === HISTORY_METRIC_VALUE }"
          :aria-pressed="historyView.metric === HISTORY_METRIC_VALUE"
          @click="setHistoryView({ metric: HISTORY_METRIC_VALUE })"
        >
          <StatsIcon name="price" />
          Price
        </button>
        <button
          type="button"
          class="filter-button"
          :class="{ active: historyView.metric === HISTORY_METRIC_CHANGE }"
          :aria-pressed="historyView.metric === HISTORY_METRIC_CHANGE"
          @click="setHistoryView({ metric: HISTORY_METRIC_CHANGE })"
        >
          <StatsIcon name="change" />
          Change
        </button>
      </div>
      <div class="button-group" role="group" aria-label="History scale">
        <button
          type="button"
          class="filter-button"
          :class="{ active: historyView.scale === HISTORY_SCALE_ABSOLUTE }"
          :aria-pressed="historyView.scale === HISTORY_SCALE_ABSOLUTE"
          @click="setHistoryView({ scale: HISTORY_SCALE_ABSOLUTE })"
        >
          <StatsIcon name="absolute" />
          Absolute
        </button>
        <button
          type="button"
          class="filter-button"
          :class="{ active: historyView.scale === HISTORY_SCALE_RELATIVE }"
          :aria-pressed="historyView.scale === HISTORY_SCALE_RELATIVE"
          @click="setHistoryView({ scale: HISTORY_SCALE_RELATIVE })"
        >
          <StatsIcon name="relative" />
          Relative
        </button>
      </div>
    </div>
    <div class="breakdown-charts-grid">
      <section
        v-for="(chart, index) in charts"
        :key="chart.id"
        class="table-panel breakdown-chart-panel"
        :class="{ 'has-series-list': chart.source !== 'all' }"
      >
        <h3 class="deck-breakdown-chart-title stats-heading-with-icon">
          <StatsIcon :name="chartIcon(chart.source)" />
          {{ chartTitle(chart) }}
        </h3>
        <div class="breakdown-chart-body">
          <nav
            v-if="chart.source !== 'all'"
            class="breakdown-chart-series-list"
            :class="{ 'is-grouped': chart.source === 'artStyle' }"
            :aria-label="`${chartTitle(chart)} series`"
          >
            <template v-if="chart.source === 'artStyle'">
              <section
                v-for="group in artStyleGroups.groups"
                :key="group.setCode || group.label"
                class="breakdown-chart-series-group"
              >
                <button
                  type="button"
                  class="breakdown-chart-series-set"
                  :aria-expanded="artSetOpen(group.setCode)"
                  :title="group.label"
                  @click="toggleArtSet(group.setCode)"
                >
                  <span class="breakdown-chart-series-chevron" aria-hidden="true">
                    <StatsIcon :name="artSetOpen(group.setCode) ? 'chevronDown' : 'chevronRight'" />
                  </span>
                  <img
                    v-if="showSetSeriesIcon(group.setCode)"
                    :src="setSeriesIcon(group.setCode)"
                    alt=""
                    class="stats-set-icon"
                    @error="markSetIconFailed(group.setCode)"
                  >
                  <StatsIcon v-else name="set" />
                  <span class="breakdown-chart-series-label">{{ group.label }}</span>
                </button>
                <div v-show="artSetOpen(group.setCode)" class="breakdown-chart-series-group-items">
                  <button
                    v-for="item in group.items"
                    :key="item.id"
                    type="button"
                    class="breakdown-chart-series-option"
                    :class="{ active: chart.series === item.id }"
                    @click="updateChart(index, { series: item.id })"
                  >
                    <span class="breakdown-chart-series-name">
                      <StatsIcon name="art" />
                      <span class="breakdown-chart-series-label">{{ item.styleLabel }}</span>
                    </span>
                    <span
                      v-if="item.value != null"
                      class="breakdown-chart-series-value"
                      :class="seriesValueClass(item.value)"
                    >
                      {{ formatHistoryPlotValue(item.value, historyView) }}
                    </span>
                  </button>
                </div>
              </section>
            </template>
            <button
              v-for="item in seriesChoiceLists[index]"
              :key="item.id"
              type="button"
              class="breakdown-chart-series-option"
              :class="{ active: chart.series === item.id }"
              @click="updateChart(index, { series: item.id })"
            >
              <span class="breakdown-chart-series-name">
                <img
                  v-if="chart.source === 'set' && showSetSeriesIcon(item.id)"
                  :src="setSeriesIcon(item.id)"
                  alt=""
                  class="stats-set-icon"
                  @error="markSetIconFailed(item.id)"
                >
                <StatsIcon
                  v-else-if="chart.source === 'set'"
                  name="set"
                />
                <StorageLocationIcon
                  v-else-if="chart.source === 'storage'"
                  :type="storageSeriesType(item.id)"
                />
                <span class="breakdown-chart-series-label">{{ item.label }}</span>
              </span>
              <span
                v-if="item.value != null"
                class="breakdown-chart-series-value"
                :class="seriesValueClass(item.value)"
              >
                {{ formatHistoryPlotValue(item.value, historyView) }}
              </span>
            </button>
          </nav>

          <BreakdownHistoryChart
            :title="chartTitle(chart)"
            :show-title="false"
            :dates="chartViews[index].dates"
            :series="chartViews[index].series"
            :source="chart.source"
            :metric="historyView.metric"
            :scale="historyView.scale"
            empty-label="Daily snapshots appear here after the first price sync of the day."
            @open-series="openSeriesTiles"
          />
        </div>
      </section>
    </div>
    <CollectionTilesModal
      :open="Boolean(tilesModal)"
      :title="tilesModal?.label || ''"
      :set-code="tilesModal?.setCode || ''"
      :art-style="tilesModal?.artStyle || ''"
      @close="closeSeriesTiles"
    />
  </div>
</template>
