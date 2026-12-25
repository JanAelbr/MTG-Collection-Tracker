import { formatEuro, formatProfit, setShortName } from "./format.js";
import { profileLocalStorage } from "./profileStorage.js";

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

export function historyCopyChangedAt(copies, index) {
  if (index <= 0) {
    return false;
  }
  const current = Number(copies?.[index]) || 0;
  const previous = Number(copies?.[index - 1]) || 0;
  return current !== previous;
}

/** Copy-count days keep one chart line when the average card price moves by under 50 cents. */
export const HISTORY_COPY_CHANGE_LINE_BREAK_MIN = 0.5;

function historyAveragePrice(value, copies) {
  const count = Number(copies) || 0;
  const amount = Number(value);
  if (count <= 0 || !Number.isFinite(amount)) {
    return null;
  }
  return amount / count;
}

export function historyCopyChangeBreaksLine(copies, values, index) {
  if (!historyCopyChangedAt(copies, index)) {
    return false;
  }
  const current = Number(values?.[index]);
  const previous = Number(values?.[index - 1]);
  if (!Number.isFinite(current) || !Number.isFinite(previous)) {
    return true;
  }
  const currentAvg = historyAveragePrice(current, copies?.[index]);
  const previousAvg = historyAveragePrice(previous, copies?.[index - 1]);
  if (currentAvg == null || previousAvg == null) {
    return Math.abs(current - previous) >= HISTORY_COPY_CHANGE_LINE_BREAK_MIN;
  }
  return Math.abs(currentAvg - previousAvg) >= HISTORY_COPY_CHANGE_LINE_BREAK_MIN;
}

/** First snapshot of the current copy-count stretch: the last copy-change marker, or the start. */
export function historyDefaultBaselineIndex(series = [], dateCount = 0) {
  const count = Math.max(Number(dateCount) || 0, 0);
  let lastChange = -1;
  for (const item of series || []) {
    const copies = item?.copies || [];
    const n = count || copies.length;
    for (let index = 1; index < n; index += 1) {
      if (historyCopyChangedAt(copies, index)) {
        lastChange = Math.max(lastChange, index);
      }
    }
  }
  return lastChange < 0 ? 0 : lastChange;
}

export function historyBaselineValue(values, baselineIndex = 0) {
  const nums = values || [];
  if (!nums.length) {
    return null;
  }
  const from = Math.min(Math.max(Number(baselineIndex) || 0, 0), nums.length - 1);
  const found = nums.slice(from).find((value) => value != null && Number(value) !== 0);
  if (found != null) {
    return Number(found);
  }
  const at = nums[from];
  return at == null || Number.isNaN(Number(at)) ? null : Number(at);
}

function historyMarketChangeTotals(values, copies) {
  const totals = [];
  let sum = 0;
  for (let index = 0; index < values.length; index += 1) {
    if (index > 0 && !historyCopyChangedAt(copies, index)) {
      sum += values[index] - values[index - 1];
    }
    totals.push(sum);
  }
  return totals;
}

export function rebaseSeriesValues(
  values,
  { metric, scale } = normalizeHistoryView(null),
  baselineIndex = 0,
  copies = [],
) {
  const nums = (values || []).map((value) => Number(value) || 0);
  const { metric: kind, scale: unit } = normalizeHistoryView({ metric, scale });
  if (kind === HISTORY_METRIC_VALUE && unit === HISTORY_SCALE_ABSOLUTE) {
    return nums;
  }
  const from = nums.length
    ? Math.min(Math.max(Number(baselineIndex) || 0, 0), nums.length - 1)
    : 0;
  if (kind === HISTORY_METRIC_VALUE) {
    const base = nums.slice(from).find((value) => value !== 0) ?? nums.find((value) => value !== 0);
    if (base == null) {
      return nums.map(() => 0);
    }
    return nums.map((value) => (value / base) * 100);
  }
  const relativeBaseIndex = nums.slice(from).findIndex((value) => value !== 0);
  const baseIndex = relativeBaseIndex < 0
    ? nums.findIndex((value) => value !== 0)
    : from + relativeBaseIndex;
  if (baseIndex < 0) {
    return nums.map(() => 0);
  }
  const base = nums[baseIndex];
  const marketTotals = historyMarketChangeTotals(nums, copies);
  const marketBase = marketTotals[baseIndex] || 0;
  return nums.map((_, index) => {
    if (from <= 0 && index < baseIndex) {
      return 0;
    }
    const delta = marketTotals[index] - marketBase;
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

const HISTORY_DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/;
const HISTORY_TICK_EDGE_GAP = 0.2;
const HISTORY_MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function historyDateTime(date) {
  const match = HISTORY_DATE_PATTERN.exec(String(date || "").trim());
  if (!match) {
    return null;
  }
  return Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
}

function historyDateRange(dates) {
  const times = (dates || []).map(historyDateTime);
  const start = times[0];
  const end = times[times.length - 1];
  if (start == null || end == null || end <= start || times.some((time) => time == null)) {
    return null;
  }
  return { times, start, end };
}

/** Position a snapshot on the axis by calendar date, so pruned gaps keep their real width. */
export function historyDateFraction(dates, index) {
  const range = historyDateRange(dates);
  if (!range) {
    const count = Math.max((dates || []).length - 1, 1);
    return index / count;
  }
  const time = range.times[index];
  if (time == null) {
    return 0;
  }
  return (time - range.start) / (range.end - range.start);
}

function monthStartLabel(time, includeYear) {
  const date = new Date(time);
  const month = HISTORY_MONTH_LABELS[date.getUTCMonth()] || "";
  return includeYear ? `${month} ${date.getUTCFullYear()}` : month;
}

export function historyCalendarTicks(dates) {
  const list = dates || [];
  if (!list.length) {
    return [];
  }
  const range = historyDateRange(list);
  if (!range) {
    const last = list.length - 1;
    const indexes = last <= 0 ? [0] : last === 1 ? [0, 1] : [0, Math.floor(last / 2), last];
    return indexes.map((index) => ({
      key: `${list[index]}-${index}`,
      label: list[index],
      fraction: historyDateFraction(list, index),
      anchor: index === 0 ? "start" : index === last ? "end" : "middle",
    }));
  }

  const ticks = [{
    key: `start-${list[0]}`,
    label: list[0],
    fraction: 0,
    anchor: "start",
  }];
  const startDate = new Date(range.start);
  const endDate = new Date(range.end);
  const includeYear = startDate.getUTCFullYear() !== endDate.getUTCFullYear();
  let cursor = Date.UTC(startDate.getUTCFullYear(), startDate.getUTCMonth() + 1, 1);
  while (cursor < range.end) {
    const fraction = (cursor - range.start) / (range.end - range.start);
    if (fraction > HISTORY_TICK_EDGE_GAP && fraction < 1 - HISTORY_TICK_EDGE_GAP) {
      const label = monthStartLabel(cursor, includeYear);
      ticks.push({
        key: `month-${label}-${cursor}`,
        label,
        fraction,
        anchor: "middle",
      });
    }
    const next = new Date(cursor);
    cursor = Date.UTC(next.getUTCFullYear(), next.getUTCMonth() + 1, 1);
  }
  ticks.push({
    key: `end-${list[list.length - 1]}`,
    label: list[list.length - 1],
    fraction: 1,
    anchor: "end",
  });
  return ticks;
}

const HISTORY_TICK_CHAR_PX = 6.2;
const HISTORY_TICK_GAP_PX = 6;

function historyTickSpan(tick, plotWidth, left) {
  const x = left + tick.fraction * plotWidth;
  const width = String(tick.label || "").length * HISTORY_TICK_CHAR_PX;
  if (tick.anchor === "start") {
    return { start: x, end: x + width };
  }
  if (tick.anchor === "end") {
    return { start: x - width, end: x };
  }
  return { start: x - width / 2, end: x + width / 2 };
}

function shortHistoryDateLabel(date) {
  const match = HISTORY_DATE_PATTERN.exec(String(date || "").trim());
  if (!match) {
    return date;
  }
  const month = HISTORY_MONTH_LABELS[Number(match[2]) - 1] || match[2];
  return `${Number(match[3])} ${month}`;
}

/** Drop interior month labels that would collide with the endpoint dates on a narrow plot. */
export function historyVisibleCalendarTicks(dates, plotWidth, padding = {}) {
  const ticks = historyCalendarTicks(dates);
  if (!ticks.length) {
    return ticks;
  }
  const left = Number(padding.left) || 0;
  const width = Math.max(Number(plotWidth) || 0, 1);
  const kept = [ticks[0]];
  const end = ticks[ticks.length - 1];
  if (ticks.length > 2) {
    const endSpan = historyTickSpan(end, width, left);
    for (const tick of ticks.slice(1, -1)) {
      const span = historyTickSpan(tick, width, left);
      const prev = historyTickSpan(kept[kept.length - 1], width, left);
      if (span.start >= prev.end + HISTORY_TICK_GAP_PX && span.end + HISTORY_TICK_GAP_PX <= endSpan.start) {
        kept.push(tick);
      }
    }
  }
  if (ticks.length > 1) {
    kept.push(end);
  }
  const firstSpan = historyTickSpan(kept[0], width, left);
  const lastSpan = historyTickSpan(kept[kept.length - 1], width, left);
  if (kept.length > 1 && firstSpan.end + HISTORY_TICK_GAP_PX > lastSpan.start) {
    return kept.map((tick, index) => (
      index === 0 || index === kept.length - 1
        ? { ...tick, label: shortHistoryDateLabel(tick.label) }
        : tick
    ));
  }
  return kept;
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

function rawCopiesFromIndexes(indexes, seriesId) {
  const id = String(seriesId || "");
  return indexes.map((byId) => Number(byId.get(id)?.copies) || 0);
}

function plotAmountsFromIndexes(indexes, seriesIds, view) {
  const amounts = new Map();
  for (const seriesId of seriesIds) {
    const id = String(seriesId || "");
    if (amounts.has(id)) {
      continue;
    }
    const values = rebaseSeriesValues(
      rawValuesFromIndexes(indexes, id),
      view,
      0,
      rawCopiesFromIndexes(indexes, id),
    );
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
  const groups = new Map();
  for (const item of options) {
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
  return named;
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
      values: rebaseSeriesValues(rawValues, plot, 0, item.copies || []),
    };
  });
}

export function buildHistoryChartView(
  points = [],
  {
    source = "all",
    series = HISTORY_TOP_SERIES,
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
      .slice(0, 1);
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
