<script setup>
import { computed } from "vue";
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
      <path
        d="M8.1 1.2c.3 1.7-.2 2.8-1.1 3.8C5.8 6.3 5 7.4 5 9.1c0 2.3 1.6 3.9 3.6 3.9 2.2 0 3.9-1.7 3.9-4.1 0-1.8-.8-3.2-1.7-4.4-.4 1.1-1.1 1.8-2 2.2.5-1.8.3-3.5-.7-5.5Z"
        fill="currentColor"
      />
    </svg>
  </span>
</template>
