<script setup>
import { computed, onBeforeUnmount, ref, useId, watch } from "vue";
import { formatEuro, formatProfit } from "../utils/format";

const props = defineProps({
  prices: { type: Object, required: true },
  cardName: { type: String, default: "" },
  ranked: { type: Boolean, default: false },
});

const metrics = computed(() => {
  const metrics = [
    { id: "trend", label: "Trend", shortLabel: "Trend", ...props.prices.trend },
    { id: "avg1", label: "Avg 1 day", shortLabel: "Avg 1d", ...props.prices.avg1 },
  ];
  if (props.ranked && props.prices.primary === "avg1") {
    metrics.reverse();
  }
  return metrics;
});
const rows = computed(() => metrics.value.filter((row) => row.price != null || row.delta));
const syncRows = computed(() => metrics.value.filter((row) => row.delta != null));
const primaryDelta = computed(() => props.prices[props.prices.primary]?.delta ?? 0);
const hasDetails = computed(() => props.prices.gap != null || syncRows.value.length > 0);
const detailId = useId();
const trigger = ref(null);
const details = ref(null);
const expanded = ref(false);
let pinned = false;
let closeTimer;

function showsDelta(row) {
  return row.delta && (row.id === props.prices.primary || Math.sign(row.delta) !== Math.sign(primaryDelta.value));
}

function isOpen() {
  return details.value?.matches(":popover-open");
}

function cancelClose() {
  clearTimeout(closeTimer);
}

function showDetails() {
  cancelClose();
  const popup = details.value;
  if (!popup || !trigger.value || isOpen()) {
    return;
  }
  // The lists scroll independently; the top layer keeps the detail pane from being clipped.
  popup.showPopover();
  positionDetails();
}

function positionDetails() {
  const popup = details.value;
  const anchor = trigger.value.getBoundingClientRect();
  const { offsetWidth: width, offsetHeight: height } = popup;
  const gutter = 8;
  const gap = 4;
  const viewport = document.documentElement;
  const left = Math.max(gutter, Math.min(anchor.right - width, viewport.clientWidth - width - gutter));
  const below = anchor.bottom + gap;
  const top = below + height <= viewport.clientHeight - gutter ? below : anchor.top - height - gap;
  popup.style.left = `${left}px`;
  popup.style.top = `${Math.max(gutter, top)}px`;
}

function onViewportChange() {
  if (!isOpen() || !trigger.value) {
    return;
  }
  const anchor = trigger.value.getBoundingClientRect();
  const hit = document.elementFromPoint(anchor.left + anchor.width / 2, anchor.top + anchor.height / 2);
  if (trigger.value.contains(hit)) {
    positionDetails();
  } else {
    hideDetails();
  }
}

function hideDetails() {
  cancelClose();
  if (isOpen()) {
    details.value.hidePopover();
  }
}

function queueClose() {
  cancelClose();
  closeTimer = setTimeout(() => {
    if (!pinned && !trigger.value?.matches(":hover, :focus-visible") && !details.value?.matches(":hover")) {
      hideDetails();
    }
  }, 160);
}

function onHover(event) {
  if (event.pointerType === "mouse") {
    showDetails();
  }
}

function toggleDetails() {
  if (pinned && isOpen()) {
    hideDetails();
    return;
  }
  showDetails();
  pinned = true;
}

function onKeydown(event) {
  if (event.key === "Escape" && isOpen()) {
    event.preventDefault();
    hideDetails();
  }
}

function removeOpenListeners() {
  window.removeEventListener("scroll", onViewportChange, true);
  window.removeEventListener("resize", onViewportChange);
  window.removeEventListener("keydown", onKeydown);
}

function onToggle(event) {
  expanded.value = event.newState === "open";
  if (expanded.value) {
    window.addEventListener("scroll", onViewportChange, true);
    window.addEventListener("resize", onViewportChange);
    window.addEventListener("keydown", onKeydown);
  } else {
    pinned = false;
    removeOpenListeners();
  }
}

watch(hasDetails, (available) => {
  if (!available) {
    hideDetails();
    expanded.value = false;
    pinned = false;
    removeOpenListeners();
  }
});

onBeforeUnmount(() => {
  cancelClose();
  removeOpenListeners();
});
</script>

<template>
  <span class="home-card-price-metrics">
    <span class="home-card-price-summary">
      <span
        v-for="row in rows"
        :key="row.id"
        class="home-card-price-line"
        :class="{ 'is-leading': row.id === (ranked ? prices.primary : 'trend') }"
      >
        <span>{{ row.shortLabel }} <template v-if="row.price != null">{{ formatEuro(row.price) }}</template></span>
        <strong
          v-if="showsDelta(row)"
          :class="{ [row.delta < 0 ? 'is-down' : 'is-up']: row.id === prices.primary }"
        >{{ formatProfit(row.delta) }}</strong>
      </span>
      <span v-if="!rows.length">
        {{ prices.fallback != null ? `Current ${formatEuro(prices.fallback)}` : "Prices unavailable" }}
      </span>
    </span>
    <template v-if="hasDetails">
      <button
        ref="trigger"
        class="home-card-price-detail-trigger"
        type="button"
        :popovertarget="detailId"
        :aria-expanded="expanded"
        :aria-controls="detailId"
        :aria-label="cardName ? `Price details for ${cardName}` : 'Price details'"
        @click.stop.prevent="toggleDetails"
        @pointerenter="onHover"
        @pointerleave="queueClose"
        @focus="showDetails"
        @blur="queueClose"
      >
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
          <path d="m3 5 3 3 3-3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </button>
      <span
        :id="detailId"
        ref="details"
        class="home-card-price-details"
        popover="auto"
        @click.stop
        @pointerenter="cancelClose"
        @pointerleave="queueClose"
        @toggle="onToggle"
      >
        <span v-if="prices.gap != null" class="home-card-price-gap">
          Avg 1 day {{ prices.gap === 0 ? formatEuro(0) : formatProfit(prices.gap) }} vs Trend
        </span>
        <span v-if="syncRows.length" class="home-card-price-sync-label">Last sync</span>
        <span v-for="row in syncRows" :key="row.id" class="home-card-price-detail-line">
          {{ row.label }} {{ formatEuro(row.previous) }} → {{ row.current == null ? '—' : formatEuro(row.current) }}
          <span v-if="row.delta">({{ formatProfit(row.delta) }})</span>
        </span>
      </span>
    </template>
  </span>
</template>

<style scoped>
.home-card-price-metrics {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  column-gap: 2px;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  line-height: 1.3;
}

.home-card-price-summary {
  display: grid;
  gap: 1px;
  min-width: 0;
  color: #475569;
}

.home-card-price-line {
  display: flex;
  flex-wrap: wrap;
  column-gap: 4px;
}

.home-card-price-line > span,
.home-card-price-line > strong {
  white-space: nowrap;
}

.home-card-price-line > strong {
  display: inline;
  font-size: inherit;
  font-weight: 600;
}

.home-card-price-line.is-leading {
  color: #253247;
}

.home-card-price-line strong.is-up {
  color: #1b5e20;
  font-weight: 750;
}

.home-card-price-line strong.is-down {
  color: #9c2525;
  font-weight: 750;
}

.home-card-price-detail-trigger {
  display: inline-grid;
  place-items: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: #526174;
  cursor: pointer;
}

.home-card-price-detail-trigger:hover,
.home-card-price-detail-trigger[aria-expanded="true"] {
  background: #e2e8f0;
  color: #253247;
}

.home-card-price-detail-trigger[aria-expanded="true"] svg {
  transform: rotate(180deg);
}

.home-card-price-details {
  position: fixed;
  inset: auto;
  box-sizing: border-box;
  max-width: calc(100vw - 16px);
  margin: 0;
  padding: 8px 10px;
  border: 1px solid #d6dee8;
  border-radius: 8px;
  background: #fff;
  color: #253247;
  box-shadow: 0 4px 16px #0f172a26;
  font-size: 12px;
  line-height: 1.4;
  cursor: default;
}

.home-card-price-gap {
  display: block;
  font-weight: 650;
}

.home-card-price-sync-label {
  display: block;
  color: #475569;
  font-size: 11px;
}

.home-card-price-gap + .home-card-price-sync-label {
  margin-top: 4px;
}

.home-card-price-detail-line {
  display: block;
}

@media (pointer: coarse) {
  .home-card-price-detail-trigger {
    width: 28px;
    height: 28px;
  }
}
</style>
