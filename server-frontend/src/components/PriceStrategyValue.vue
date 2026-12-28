<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from "vue";
import { fetchPricingSettings, usePricingSettings } from "../composables/pricingSettings";
import { formatEuro } from "../utils/format";
import {
  galleryPricePair,
  hasStrategyPrices,
  LOWEST_STRATEGY_ID,
  strategyPriceRows,
  TREND_STRATEGY_ID,
} from "../utils/priceStrategies";

const props = defineProps({
  card: { type: Object, default: null },
  value: { type: Number, default: null },
  tag: { type: String, default: "span" },
  /** @deprecated Unused — galleries always show lowest + trend. */
  priceStrategy: { type: String, default: "" },
});

const { settings: pricingSettings } = usePricingSettings();

const triggerRef = ref(null);
const tooltipRef = ref(null);
const tooltipOpen = ref(false);
const tooltipStyle = ref({ left: "0px", top: "0px" });

const priceStrategies = computed(
  () => pricingSettings.value?.priceStrategies || [],
);

const purchaseValue = computed(() => {
  const raw = props.card?.purchaseValue ?? props.card?.purchase_value ?? null;
  if (raw == null || Number.isNaN(Number(raw)) || Number(raw) === 0) {
    return null;
  }
  return Number(raw);
});

const displayLabel = computed(() => {
  // Explicit override (e.g. line totals) stays a single price.
  if (props.value != null) {
    return formatEuro(props.value);
  }

  const { low, high } = galleryPricePair(props.card);
  let range = null;
  if (low != null && high != null) {
    range = `${formatEuro(low)} ~ ${formatEuro(high)}`;
  } else if (low != null) {
    range = formatEuro(low);
  } else if (props.card?.currentValue != null) {
    range = formatEuro(props.card.currentValue);
  } else {
    range = formatEuro(null);
  }

  if (purchaseValue.value != null) {
    return `${range} (${formatEuro(purchaseValue.value)})`;
  }
  return range;
});

const showTooltip = computed(
  () => Boolean(props.card) && hasStrategyPrices(props.card) && priceStrategies.value.length > 0,
);

const strategyRows = computed(() => {
  const { high } = galleryPricePair(props.card);
  const rows = strategyPriceRows(props.card, priceStrategies.value, LOWEST_STRATEGY_ID);
  if (high == null) {
    return rows;
  }
  // Highlight lowest and trend when both appear in the gallery pair.
  return rows.map((row) => {
    if (row.id === LOWEST_STRATEGY_ID || row.id === TREND_STRATEGY_ID) {
      return { ...row, isActive: true };
    }
    return { ...row, isActive: false };
  });
});

function hideTooltip() {
  tooltipOpen.value = false;
}

function positionTooltip() {
  const trigger = triggerRef.value;
  const tooltip = tooltipRef.value;
  if (!trigger || !tooltip) {
    return;
  }

  const triggerRect = trigger.getBoundingClientRect();
  const tooltipRect = tooltip.getBoundingClientRect();
  const padding = 8;
  const gap = 6;
  let left = triggerRect.left;
  let top = triggerRect.top - tooltipRect.height - gap;

  if (top < padding) {
    top = triggerRect.bottom + gap;
  }
  if (left + tooltipRect.width + padding > window.innerWidth) {
    left = window.innerWidth - tooltipRect.width - padding;
  }

  left = Math.max(padding, left);
  top = Math.max(
    padding,
    Math.min(top, window.innerHeight - tooltipRect.height - padding),
  );

  tooltipStyle.value = {
    left: `${Math.round(left)}px`,
    top: `${Math.round(top)}px`,
  };
}

async function openTooltip() {
  if (!showTooltip.value) {
    return;
  }
  tooltipOpen.value = true;
  await nextTick();
  positionTooltip();
}

onMounted(() => {
  fetchPricingSettings();
  window.addEventListener("scroll", hideTooltip, true);
  window.addEventListener("resize", hideTooltip);
});

onUnmounted(() => {
  window.removeEventListener("scroll", hideTooltip, true);
  window.removeEventListener("resize", hideTooltip);
});
</script>

<template>
  <component
    :is="tag"
    ref="triggerRef"
    class="price-strategy-value"
    :class="{ 'has-strategy-tooltip': showTooltip }"
    tabindex="0"
    @mouseenter="openTooltip"
    @mouseleave="hideTooltip"
    @focus="openTooltip"
    @blur="hideTooltip"
  >
    <span class="price-strategy-value-main">{{ displayLabel }}</span>
    <Teleport to="body">
      <span
        v-if="showTooltip && tooltipOpen"
        ref="tooltipRef"
        class="price-strategy-tooltip"
        :style="tooltipStyle"
        role="tooltip"
      >
        <span
          v-for="row in strategyRows"
          :key="row.id"
          class="price-strategy-tooltip-row"
          :class="{ 'is-active-strategy': row.isActive }"
          :title="row.description"
        >
          <span class="price-strategy-tooltip-label">{{ row.label }}</span>
          <span class="price-strategy-tooltip-price">{{ formatEuro(row.value) }}</span>
        </span>
        <span
          v-if="purchaseValue != null"
          class="price-strategy-tooltip-row price-strategy-tooltip-purchase"
        >
          <span class="price-strategy-tooltip-label">Bought for</span>
          <span class="price-strategy-tooltip-price">{{ formatEuro(purchaseValue) }}</span>
        </span>
      </span>
    </Teleport>
  </component>
</template>
