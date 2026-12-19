import {
  historySourceOptions,
  HISTORY_TOP_SERIES,
  seriesPickerOptions,
} from "./breakdownHistory.js";
import { profileLocalStorage } from "./profileStorage.js";

export const DEDICATED_BREAKDOWN_CHARTS = [
  { id: "all-value", source: "all" },
  { id: "set-value", source: "set" },
  { id: "art-style-value", source: "artStyle" },
  { id: "storage-value", source: "storage" },
];

function defaultSeriesId(source, history) {
  if (source === "all") {
    return HISTORY_TOP_SERIES;
  }
  return seriesPickerOptions(history?.points || [], source)[0]?.id || HISTORY_TOP_SERIES;
}

export function normalizeBreakdownChart(raw, { sources = [], defaults = {}, history } = {}) {
  const sourceIds = sources.map((source) => source.id);
  const fallbackSource = defaults.source || sourceIds[0] || "set";
  const source = sourceIds.includes(raw?.source) ? raw.source : fallbackSource;
  const requested = String(raw?.series || defaults.series || "").trim();
  const fallbackSeries = defaultSeriesId(source, history);
  const series = !requested || requested === HISTORY_TOP_SERIES
    ? fallbackSeries
    : requested;
  const id = String(raw?.id || defaults.id || "").trim() || fallbackSource;
  return { id, source, series };
}

function savedForDedicated(incoming, dedicated) {
  return incoming.find((item) => item?.id === dedicated.id)
    || incoming.find((item) => item?.source === dedicated.source)
    || {};
}

export function normalizeBreakdownCharts(raw, options = {}) {
  const sources = options.sources || historySourceOptions(options.history);
  const incoming = Array.isArray(raw) ? raw.filter(Boolean) : [];
  return DEDICATED_BREAKDOWN_CHARTS.map((item) => normalizeBreakdownChart(
    {
      ...savedForDedicated(incoming, item),
      id: item.id,
      source: item.source,
    },
    { sources, defaults: item, history: options.history },
  ));
}

export function loadBreakdownCharts(storageKey, options = {}) {
  if (!storageKey || typeof localStorage === "undefined") {
    return normalizeBreakdownCharts(null, options);
  }
  try {
    const parsed = JSON.parse(profileLocalStorage.getItem(storageKey) || "null");
    return normalizeBreakdownCharts(parsed, options);
  } catch {
    return normalizeBreakdownCharts(null, options);
  }
}

export function saveBreakdownCharts(storageKey, charts, options = {}) {
  if (!storageKey || typeof localStorage === "undefined") {
    return;
  }
  profileLocalStorage.setItem(
    storageKey,
    JSON.stringify(normalizeBreakdownCharts(charts, options)),
  );
}
