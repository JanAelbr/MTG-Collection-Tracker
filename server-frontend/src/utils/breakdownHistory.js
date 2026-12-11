import { formatEuro, formatProfit, setShortName } from "./format.js";
import { profileLocalStorage } from "./profileStorage.js";

export const HISTORY_TOP_N = 3;
export const HISTORY_TOP_SERIES = "top";
export const HISTORY_METRIC_VALUE = "value";
export const HISTORY_METRIC_CHANGE = "change";
export const HISTORY_SCALE_ABSOLUTE = "absolute";
export const HISTORY_SCALE_RELATIVE = "relative";

export function normalizeHistoryView(raw) {
  return {
    metric: raw?.metric === HISTORY_METRIC_CHANGE
      ? HISTORY_METRIC_CHANGE
      : HISTORY_METRIC_VALUE,
    scale: raw?.scale === HISTORY_SCALE_RELATIVE
      ? HISTORY_SCALE_RELATIVE
      : HISTORY_SCALE_ABSOLUTE,
  };
}

export function loadHistoryView(storageKey) {
  if (!storageKey || typeof localStorage === "undefined") {
    return normalizeHistoryView(null);
  }
  try {
    return normalizeHistoryView(JSON.parse(profileLocalStorage.getItem(`${storageKey}:view`) || "null"));
  } catch {
    return normalizeHistoryView(null);
  }
}

export function saveHistoryView(storageKey, view) {
  if (!storageKey || typeof localStorage === "undefined") {
    return;
  }
  profileLocalStorage.setItem(`${storageKey}:view`, JSON.stringify(normalizeHistoryView(view)));
}

export function rebaseSeriesValues(values, { metric, scale } = normalizeHistoryView(null)) {
  const nums = (values || []).map((value) => Number(value) || 0);
  const { metric: kind, scale: unit } = normalizeHistoryView({ metric, scale });
  if (kind === HISTORY_METRIC_VALUE && unit === HISTORY_SCALE_ABSOLUTE) {
    return nums;
  }
  if (kind === HISTORY_METRIC_VALUE) {
    const base = nums.find((value) => value !== 0);
    if (base == null) {
      return nums.map(() => 0);
    }
    return nums.map((value) => (value / base) * 100);
  }
  const baseIndex = nums.findIndex((value) => value !== 0);
  if (baseIndex < 0) {
    return nums.map(() => 0);
  }
  const base = nums[baseIndex];
  return nums.map((value, index) => {
    if (index < baseIndex) {
      return 0;
    }
    const delta = value - base;
    return unit === HISTORY_SCALE_ABSOLUTE ? delta : (delta / base) * 100;
  });
}

export function formatHistoryPlotValue(value, view) {
  const { metric, scale } = normalizeHistoryView(view);
  if (value == null || Number.isNaN(Number(value))) {
    return "Unknown";
  }
  const amount = Number(value);
  if (scale === HISTORY_SCALE_RELATIVE) {
    const formatted = `${Math.abs(amount).toFixed(1)}%`;
    if (metric === HISTORY_METRIC_CHANGE) {
      if (amount > 0) {
        return `+${formatted}`;
      }
      if (amount < 0) {
        return `−${formatted}`;
      }
    }
    return amount < 0 ? `−${formatted}` : formatted;
  }
  if (metric === HISTORY_METRIC_CHANGE) {
    return amount === 0 ? formatEuro(0) : formatProfit(amount);
  }
  return formatEuro(amount);
}

export function formatHistoryAxisValue(value, view) {
  const { metric, scale } = normalizeHistoryView(view);
  if (value == null || Number.isNaN(Number(value))) {
    return "";
  }
  const amount = Number(value);
  if (scale === HISTORY_SCALE_RELATIVE) {
    const abs = Math.abs(amount);
    const formatted = `${abs >= 100 ? abs.toFixed(0) : abs.toFixed(1)}%`;
    if (metric === HISTORY_METRIC_CHANGE && amount < 0) {
      return `−${formatted}`;
    }
    if (metric === HISTORY_METRIC_CHANGE && amount > 0) {
      return `+${formatted}`;
    }
    return amount < 0 ? `−${formatted}` : formatted;
  }
  if (metric === HISTORY_METRIC_CHANGE) {
    return amount === 0 ? formatEuro(0) : formatProfit(amount);
  }
  return formatEuro(amount);
}

export function historyPlotFromZero(view) {
  const { metric, scale } = normalizeHistoryView(view);
  return metric === HISTORY_METRIC_VALUE && scale === HISTORY_SCALE_ABSOLUTE;
}

export function seriesValue(row) {
  return Number(row?.current) || 0;
}

export function formatArtStyleSeriesLabel(id, label = "") {
  const text = String(label || "").trim();
  const rawId = String(id || "");
  const separator = rawId.indexOf("|");
  if (separator <= 0) {
    return text || rawId;
  }
  const setCode = rawId.slice(0, separator);
  const style = rawId.slice(separator + 1);
  if (text.startsWith(`${setCode} `) || text.startsWith(`${setCode}|`)) {
    return text;
  }
  return `${setCode} ${text || style}`.trim();
}

export function pointMix(point, source) {
  if (source === "storage") {
    return point?.locations || [];
  }
  if (source === "set") {
    return point?.sets || [];
  }
  if (source === "artStyle") {
    return point?.artStyles || [];
  }
  return [];
}

export function historySourceOptions(_history) {
  return [
    { id: "all", label: "All" },
    { id: "set", label: "Set" },
    { id: "artStyle", label: "Art style" },
    { id: "storage", label: "Storage" },
  ];
}

export function collectSeriesMeta(points = [], source) {
  const map = new Map();
  for (const point of points) {
    for (const row of pointMix(point, source)) {
      const id = String(row.id || "");
      if (!id) {
        continue;
      }
      const previous = map.get(id) || { id, label: row.label || id };
      previous.label = source === "artStyle"
        ? formatArtStyleSeriesLabel(id, row.label || previous.label)
        : (row.label || previous.label);
      map.set(id, previous);
    }
  }
  return [...map.values()];
}

/** One id → row map per history point. Later lookups stay O(1) instead of scanning every series. */
export function indexPointMixes(points = [], source) {
  return (points || []).map((point) => {
    const byId = new Map();
    for (const row of pointMix(point, source)) {
      const id = String(row?.id || "");
      if (id && !byId.has(id)) {
        byId.set(id, row);
      }
    }
    return byId;
  });
}

function rawValuesFromIndexes(indexes, seriesId) {
  const id = String(seriesId || "");
  return indexes.map((byId) => seriesValue(byId.get(id)));
}

function plotAmountsFromIndexes(indexes, seriesIds, view) {
  const amounts = new Map();
  for (const seriesId of seriesIds) {
    const id = String(seriesId || "");
    if (amounts.has(id)) {
      continue;
    }
    const values = rebaseSeriesValues(rawValuesFromIndexes(indexes, id), view);
    amounts.set(id, values.length ? values[values.length - 1] : 0);
  }
  return amounts;
}

export function seriesRawValues(points = [], source, seriesId) {
  return rawValuesFromIndexes(indexPointMixes(points, source), seriesId);
}

export function seriesPlotAmounts(points, source, seriesIds, view) {
  return plotAmountsFromIndexes(indexPointMixes(points, source), seriesIds, view);
}

export function seriesPlotAmount(points, source, seriesId, view) {
  const amounts = seriesPlotAmounts(points, source, [seriesId], view);
  return amounts.get(String(seriesId || "")) ?? 0;
}

export function groupArtStyleSeriesOptions(points = [], view) {
  const options = seriesPickerOptions(points, "artStyle", view);
  const setNames = new Map();
  for (const point of points || []) {
    for (const row of point?.sets || []) {
      const id = String(row.id || "");
      if (id && row.label) {
        setNames.set(id, row.label);
      }
    }
  }
  const top = [];
  const groups = new Map();
  for (const item of options) {
    if (item.id === HISTORY_TOP_SERIES) {
      top.push(item);
      continue;
    }
    const parsed = parseArtStyleSeriesId(item.id, item.label);
    const setCode = parsed.setCode || "";
    const bucket = groups.get(setCode) || {
      setCode,
      label: setShortName({
        setCode,
        label: setNames.get(setCode) || setCode || "Other",
      }) || setCode || "Other",
      items: [],
      value: Number.NEGATIVE_INFINITY,
    };
    bucket.items.push({
      ...item,
      styleLabel: parsed.artStyle || item.label,
    });
    const amount = Number(item.value);
    if (Number.isFinite(amount) && amount > bucket.value) {
      bucket.value = amount;
    }
    groups.set(setCode, bucket);
  }
  return {
    top,
    groups: [...groups.values()].sort((left, right) => (
      right.value - left.value || left.label.localeCompare(right.label)
    )),
  };
}

export function seriesPickerOptions(points, source, view) {
  const metas = collectSeriesMeta(points, source);
  const amounts = seriesPlotAmounts(points, source, metas.map((item) => item.id), view);
  const named = metas
    .map((item) => ({
      ...item,
      value: amounts.get(String(item.id)) ?? 0,
    }))
    .sort((left, right) => {
      const delta = right.value - left.value;
      return delta || left.label.localeCompare(right.label);
    });
  return [
    { id: HISTORY_TOP_SERIES, label: `Top ${HISTORY_TOP_N}`, value: null },
    ...named,
  ];
}

export function appendLiveHistoryPoint(points = [], stats) {
  if (!stats) {
    return [...(points || [])];
  }
  return [...(points || []), {
    date: "live",
    copies: Number(stats.ownedCount || stats.copies || 0),
    current: seriesValue(stats),
    sets: (stats.setBreakdown || []).map((row) => ({
      id: String(row.setCode || ""),
      label: row.setCode || row.label || "",
      copies: Number(row.count) || 0,
      current: seriesValue(row),
    })).filter((row) => row.id),
    artStyles: (stats.artStyles || []).map((row) => {
      const setCode = String(row.setCode || "").trim();
      const artStyle = String(row.artStyle || "").trim();
      const id = setCode && artStyle ? `${setCode}|${artStyle}` : artStyle;
      return {
        id,
        label: artStyle || row.label || id,
        copies: Number(row.count) || 0,
        current: seriesValue(row),
      };
    }).filter((row) => row.id),
    locations: [],
  }];
}

function withPlotValues(series, view) {
  const plot = normalizeHistoryView(view);
  return series.map((item) => {
    const rawValues = item.values || [];
    return {
      ...item,
      rawValues,
      values: rebaseSeriesValues(rawValues, plot),
    };
  });
}

export function buildHistoryChartView(
  points = [],
  {
    source = "all",
    series = HISTORY_TOP_SERIES,
    topN = HISTORY_TOP_N,
    metric = HISTORY_METRIC_VALUE,
    scale = HISTORY_SCALE_ABSOLUTE,
  } = {},
) {
  const view = normalizeHistoryView({ metric, scale });
  const dates = points.map((point) => point.date);
  if (source === "all") {
    return {
      dates,
      ...view,
      series: withPlotValues([{
        id: "all",
        label: "All",
        values: points.map((point) => seriesValue(point)),
        copies: points.map((point) => Number(point?.copies) || 0),
      }], view),
    };
  }

  const metas = collectSeriesMeta(points, source);
  const indexes = indexPointMixes(points, source);
  const amounts = plotAmountsFromIndexes(indexes, metas.map((item) => item.id), view);
  let selected;
  if (series && series !== HISTORY_TOP_SERIES && metas.some((item) => item.id === series)) {
    selected = metas.filter((item) => item.id === series);
  } else {
    selected = metas
      .slice()
      .sort((left, right) => {
        const delta = (amounts.get(String(right.id)) ?? 0) - (amounts.get(String(left.id)) ?? 0);
        return delta || left.label.localeCompare(right.label);
      })
      .slice(0, topN);
  }

  return {
    dates,
    ...view,
    series: withPlotValues(selected.map((meta) => {
      const id = String(meta.id);
      return {
        id: meta.id,
        label: source === "artStyle"
          ? formatArtStyleSeriesLabel(meta.id, meta.label)
          : meta.label,
        values: indexes.map((byId) => seriesValue(byId.get(id))),
        copies: indexes.map((byId) => Number(byId.get(id)?.copies) || 0),
      };
    }), view),
  };
}

export function parseArtStyleSeriesId(id, label = "") {
  const rawId = String(id || "");
  const separator = rawId.indexOf("|");
  if (separator <= 0) {
    const artStyle = String(label || rawId).trim();
    return { id: rawId, setCode: "", artStyle };
  }
  return {
    id: rawId,
    setCode: rawId.slice(0, separator),
    artStyle: rawId.slice(separator + 1),
  };
}

export function historySeriesCardScope(source, item) {
  if (source === "set") {
    const setCode = String(item?.id || "").trim().toUpperCase();
    if (!setCode || setCode === "ALL") {
      return null;
    }
    return {
      source,
      setCode,
      artStyle: "",
      label: item?.label || setCode,
    };
  }
  if (source === "artStyle") {
    const parsed = parseArtStyleSeriesId(item?.id, item?.label);
    const artStyle = String(parsed.artStyle || "").trim();
    if (!artStyle) {
      return null;
    }
    return {
      source,
      setCode: String(parsed.setCode || "").trim().toUpperCase(),
      artStyle,
      label: item?.label || artStyle,
    };
  }
  return null;
}

export const MOVER_SCALE_PERCENT = "percent";
export const MOVER_SCALE_ABSOLUTE = "absolute";
const MOVER_SCALE_STORAGE_KEY = "favorites-home:mover-scale";

export function normalizeMoverScale(raw) {
  return raw === MOVER_SCALE_ABSOLUTE ? MOVER_SCALE_ABSOLUTE : MOVER_SCALE_PERCENT;
}

export function loadMoverScale() {
  if (typeof localStorage === "undefined") {
    return MOVER_SCALE_PERCENT;
  }
  try {
    return normalizeMoverScale(localStorage.getItem(MOVER_SCALE_STORAGE_KEY));
  } catch {
    return MOVER_SCALE_PERCENT;
  }
}

export function saveMoverScale(scale) {
  if (typeof localStorage === "undefined") {
    return;
  }
  localStorage.setItem(MOVER_SCALE_STORAGE_KEY, normalizeMoverScale(scale));
}

export function topArtStyleMoversFromHistory(
  points = [],
  { limit = 3, favoriteIds, favoriteSetCodes, direction = "up", scale } = {},
) {
  if (!Array.isArray(points) || points.length < 2) {
    return [];
  }
  const falling = direction === "down";
  const byEuro = normalizeMoverScale(scale) === MOVER_SCALE_ABSOLUTE;
  const allowed = favoriteIds == null
    ? null
    : new Set(
      [...favoriteIds].map((id) => String(id || "").trim()).filter(Boolean),
    );
  const allowedSets = favoriteSetCodes == null
    ? null
    : new Set(
      [...favoriteSetCodes]
        .map((code) => String(code || "").trim().toUpperCase())
        .filter(Boolean),
    );
  if ((allowed && allowed.size === 0) || (allowedSets && allowedSets.size === 0)) {
    return [];
  }
  const currentRows = points[points.length - 1]?.artStyles || [];
  const previousRows = points[points.length - 2]?.artStyles || [];
  const previousById = new Map(
    previousRows.map((row) => [String(row.id || ""), seriesValue(row)]),
  );
  const movers = [];
  for (const row of currentRows) {
    const id = String(row.id || "");
    if (!id || (allowed && !allowed.has(id))) {
      continue;
    }
    const current = seriesValue(row);
    const previous = previousById.get(id);
    if (!(previous > 0)) {
      continue;
    }
    if (falling ? !(current < previous) : !(current > previous)) {
      continue;
    }
    const parsed = parseArtStyleSeriesId(id, row.label);
    if (allowedSets && !allowedSets.has(String(parsed.setCode || "").toUpperCase())) {
      continue;
    }
    movers.push({
      id,
      setCode: parsed.setCode,
      artStyle: parsed.artStyle,
      label: formatArtStyleSeriesLabel(id, row.label),
      current,
      previous,
      delta: current - previous,
      percent: ((current - previous) / previous) * 100,
    });
  }
  movers.sort((left, right) => {
    if (byEuro) {
      return falling
        ? left.delta - right.delta || left.current - right.current
        : right.delta - left.delta || right.current - left.current;
    }
    if (falling) {
      return left.percent - right.percent || left.current - right.current;
    }
    return right.percent - left.percent || right.current - left.current;
  });
  return movers.slice(0, Math.max(0, limit));
}

export function topArtStyleRisersFromHistory(points = [], options = {}) {
  return topArtStyleMoversFromHistory(points, { ...options, direction: "up" });
}
