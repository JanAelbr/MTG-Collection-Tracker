<script setup>
import { computed, useId } from "vue";
import {
  popularityFlameCount,
  popularityTier,
  popularityTooltip,
  showPopularityIcon,
} from "../utils/cardPopularity";

const props = defineProps({
  card: { type: Object, default: null },
  popularity: { type: Object, default: null },
  owned: { type: Boolean, default: null },
  decorative: { type: Boolean, default: false },
});

const source = computed(() => {
  if (props.popularity) {
    return {
      owned: props.owned ?? props.card?.owned ?? true,
      popularity: props.popularity,
    };
  }
  return props.card;
});

const visible = computed(() => showPopularityIcon(source.value));
const tier = computed(() => popularityTier(source.value));
const flameCount = computed(() => popularityFlameCount(source.value));
const tooltip = computed(() => popularityTooltip(source.value));
const rainbow = computed(() => tier.value === "perfect");
const gradientId = `popularity-rainbow-${useId()}`;
const flameFill = computed(() => (rainbow.value ? `url(#${gradientId})` : "currentColor"));
</script>

<template>
  <span
    v-if="visible"
    class="card-popularity-badge"
    :class="`is-${tier}`"
    :title="decorative ? undefined : tooltip"
    :aria-label="decorative ? undefined : tooltip"
    :aria-hidden="decorative ? 'true' : undefined"
  >
    <svg
      v-for="index in flameCount"
      :key="index"
      class="card-popularity-badge-icon"
      viewBox="0 0 16 16"
      aria-hidden="true"
    >
      <defs v-if="rainbow && index === 1">
        <linearGradient
          :id="gradientId"
          x1="0"
          y1="0"
          x2="1"
          y2="1"
        >
          <stop offset="0%" stop-color="#ff1744" />
          <stop offset="20%" stop-color="#ff9100" />
          <stop offset="40%" stop-color="#ffea00" />
          <stop offset="60%" stop-color="#00e676" />
          <stop offset="80%" stop-color="#2979ff" />
          <stop offset="100%" stop-color="#d500f9" />
        </linearGradient>
      </defs>
      <path
        d="M8.1 1.2c.3 1.7-.2 2.8-1.1 3.8C5.8 6.3 5 7.4 5 9.1c0 2.3 1.6 3.9 3.6 3.9 2.2 0 3.9-1.7 3.9-4.1 0-1.8-.8-3.2-1.7-4.4-.4 1.1-1.1 1.8-2 2.2.5-1.8.3-3.5-.7-5.5Z"
        :fill="flameFill"
      />
    </svg>
  </span>
</template>
