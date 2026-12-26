<script setup>
import "../styles/card-detail.css";
import { computed, nextTick, onMounted, ref, watch } from "vue";
import CollectionSetLink from "./CollectionSetLink.vue";
import EdgeCarousel from "./EdgeCarousel.vue";
import CardFinishBadge from "./CardFinishBadge.vue";
import CardSetSymbol from "./CardSetSymbol.vue";
import { formatEuro } from "../utils/format";
import {
  FINISH_ETCHED,
  FINISH_FOIL,
  FINISH_NONFOIL,
  cardFinishLabel,
  cardRouteQuery,
  hasFinish,
  marketValueForFinish,
  normalizeFinish,
} from "../utils/finishes";

const NEIGHBOR_BATCH = 8;

const props = defineProps({
  title: { type: String, default: "" },
  cards: { type: Array, default: () => [] },
  currentIndex: { type: Number, default: -1 },
  finish: { type: Number, default: 0 },
  showName: { type: Boolean, default: false },
  showArrows: { type: Boolean, default: false },
  centered: { type: Boolean, default: false },
  selectable: { type: Boolean, default: false },
});

const emit = defineEmits(["select"]);

const prevCount = ref(NEIGHBOR_BATCH);
const nextCount = ref(NEIGHBOR_BATCH);
const carouselRef = ref(null);
const loadingMore = ref(false);

const visibleCards = computed(() => {
  if (!props.showArrows || props.currentIndex < 0 || !props.cards.length) {
    return props.cards;
  }
  const start = Math.max(0, props.currentIndex - prevCount.value);
  const end = Math.min(props.cards.length, props.currentIndex + 1 + nextCount.value);
  return props.cards.slice(start, end);
});

const hasMorePrev = computed(
  () => props.showArrows && props.currentIndex - prevCount.value > 0,
);
const hasMoreNext = computed(
  () =>
    props.showArrows
    && props.currentIndex >= 0
    && props.currentIndex + 1 + nextCount.value < props.cards.length,
);

const listClass = computed(() => ({
  "card-variant-list": true,
  "is-edge-carousel-track": true,
  "is-fit-centered": props.centered && !props.showArrows,
}));

function cardRoute(card) {
  return {
    name: "card",
    params: { setCode: card.setCode, collectorNumber: card.collectorNumber },
    query: cardRouteQuery(normalizeFinish(props.finish)),
  };
}

function collectorNumberLabel(card) {
  return `#${String(card.collectorNumber).padStart(3, "0")}`;
}

function scrollingEl() {
  const exposed = carouselRef.value?.scroller;
  if (!exposed) {
    return null;
  }
  return exposed instanceof HTMLElement ? exposed : exposed.value || null;
}

function scrollList(alignment = "center") {
  const list = scrollingEl();
  if (!list) {
    return;
  }
  if (alignment === "start") {
    list.scrollLeft = 0;
    return;
  }
  if (alignment === "end") {
    list.scrollLeft = Math.max(0, list.scrollWidth - list.clientWidth);
    return;
  }
  const current = list.querySelector(".card-variant-current");
  if (!current) {
    return;
  }
  const listRect = list.getBoundingClientRect();
  const currentRect = current.getBoundingClientRect();
  const delta = (currentRect.left + currentRect.width / 2) - (listRect.left + listRect.width / 2);
  list.scrollLeft += delta;
}

function resetWindow() {
  prevCount.value = NEIGHBOR_BATCH;
  nextCount.value = NEIGHBOR_BATCH;
}

async function loadMorePrev({ advance } = {}) {
  if (!hasMorePrev.value || loadingMore.value) {
    return;
  }
  loadingMore.value = true;
  const list = scrollingEl();
  const previousWidth = list?.scrollWidth || 0;
  const previousLeft = list?.scrollLeft || 0;
  prevCount.value += NEIGHBOR_BATCH;
  await nextTick();
  if (list) {
    list.scrollLeft = previousLeft + Math.max(0, list.scrollWidth - previousWidth);
  }
  carouselRef.value?.updateEnds?.();
  loadingMore.value = false;
  if (advance) {
    carouselRef.value?.scrollByDirection?.(-1);
  }
}

async function loadMoreNext({ advance } = {}) {
  if (!hasMoreNext.value || loadingMore.value) {
    return;
  }
  loadingMore.value = true;
  nextCount.value += NEIGHBOR_BATCH;
  await nextTick();
  carouselRef.value?.updateEnds?.();
  loadingMore.value = false;
  if (advance) {
    carouselRef.value?.scrollByDirection?.(1);
  }
}

watch(
  () => [props.cards, props.currentIndex, props.finish],
  async () => {
    resetWindow();
    await nextTick();
    scrollList("center");
    carouselRef.value?.updateEnds?.();
  },
);

watch(visibleCards, async () => {
  await nextTick();
  carouselRef.value?.updateEnds?.();
});

onMounted(() => {
  nextTick(() => scrollList("center"));
});
function onSelect(card) {
  emit("select", card);
}
</script>

<template>
  <section v-if="cards.length" class="card-detail-panel card-detail-gallery">
    <h2>{{ title }}</h2>

    <EdgeCarousel
      ref="carouselRef"
      :label="title || 'cards'"
      :has-more-prev="hasMorePrev"
      :has-more-next="hasMoreNext"
      @need-prev="loadMorePrev"
      @need-next="loadMoreNext"
    >
    <div :class="listClass">
      <template v-for="card in visibleCards" :key="`${card.setCode}-${card.collectorNumber}-${card.artStyle || ''}`">
        <button
          v-if="selectable && !card.isCurrent"
          type="button"
          class="card-variant"
          @click="onSelect(card)"
        >
          <div class="card-variant-body">
            <div class="card-variant-image-wrap">
              <img
                v-if="card.imageUri"
                :src="card.imageUri"
                :alt="card.name"
                class="card-variant-image"
              />
              <div v-else class="card-variant-image card-variant-image-empty" />
            </div>
            <div class="card-variant-overlay">
              <p class="card-variant-caption">
                <CardSetSymbol
                  :set-code="card.setCode"
                  :family-root="card.familyRoot || ''"
                  variant="generic"
                  :size="12"
                />
                <CollectionSetLink :set-code="card.setCode" :art-style="card.artStyle || ''" />
                · {{ collectorNumberLabel(card) }}
              </p>
              <p v-if="showName" class="card-variant-name" :title="card.name">
                <span class="card-variant-name-text">{{ card.name }}</span>
                <CardFinishBadge :card="card" :finish="finish" compact />
              </p>
              <div class="card-variant-prices">
                <template v-for="finishOption in [FINISH_NONFOIL, FINISH_FOIL, FINISH_ETCHED]" :key="finishOption">
                  <div
                    v-if="hasFinish(card, finishOption)"
                    class="card-variant-price-row"
                    :class="{ 'card-variant-price-row-highlight': finishOption !== FINISH_NONFOIL }"
                  >
                    <span class="card-variant-key">{{ cardFinishLabel(card, finishOption) }}</span>
                    <span>{{ formatEuro(marketValueForFinish(card, finishOption)) }}</span>
                  </div>
                </template>
              </div>
            </div>
          </div>
        </button>
        <RouterLink
          v-else-if="!card.isCurrent"
          :to="cardRoute(card)"
          class="card-variant"
        >
          <div class="card-variant-body">
            <div class="card-variant-image-wrap">
              <img
                v-if="card.imageUri"
                :src="card.imageUri"
                :alt="card.name"
                class="card-variant-image"
              />
              <div v-else class="card-variant-image card-variant-image-empty" />
            </div>
            <div class="card-variant-overlay">
              <p class="card-variant-caption">
                <CardSetSymbol
                  :set-code="card.setCode"
                  :family-root="card.familyRoot || ''"
                  variant="generic"
                  :size="12"
                />
                <CollectionSetLink :set-code="card.setCode" :art-style="card.artStyle || ''" />
                · {{ collectorNumberLabel(card) }}
              </p>
              <p v-if="showName" class="card-variant-name" :title="card.name">
                <span class="card-variant-name-text">{{ card.name }}</span>
                <CardFinishBadge :card="card" :finish="finish" compact />
              </p>
              <div class="card-variant-prices">
                <template v-for="finishOption in [FINISH_NONFOIL, FINISH_FOIL, FINISH_ETCHED]" :key="finishOption">
                  <div
                    v-if="hasFinish(card, finishOption)"
                    class="card-variant-price-row"
                    :class="{ 'card-variant-price-row-highlight': finishOption !== FINISH_NONFOIL }"
                  >
                    <span class="card-variant-key">{{ cardFinishLabel(card, finishOption) }}</span>
                    <span>{{ formatEuro(marketValueForFinish(card, finishOption)) }}</span>
                  </div>
                </template>
              </div>
            </div>
          </div>
        </RouterLink>
        <div v-else class="card-variant card-variant-current">
          <div class="card-variant-body">
            <div class="card-variant-image-wrap">
              <img
                v-if="card.imageUri"
                :src="card.imageUri"
                :alt="card.name"
                class="card-variant-image"
              />
              <div v-else class="card-variant-image card-variant-image-empty" />
            </div>
            <div class="card-variant-overlay">
              <p class="card-variant-caption">
                <CardSetSymbol
                  :set-code="card.setCode"
                  :family-root="card.familyRoot || ''"
                  variant="generic"
                  :size="12"
                />
                <CollectionSetLink :set-code="card.setCode" :art-style="card.artStyle || ''" />
                · {{ collectorNumberLabel(card) }}
              </p>
              <p v-if="showName" class="card-variant-name" :title="card.name">
                <span class="card-variant-name-text">{{ card.name }}</span>
                <CardFinishBadge :card="card" :finish="finish" compact />
              </p>
              <div class="card-variant-prices">
                <template v-for="finishOption in [FINISH_NONFOIL, FINISH_FOIL, FINISH_ETCHED]" :key="finishOption">
                  <div
                    v-if="hasFinish(card, finishOption)"
                    class="card-variant-price-row"
                    :class="{ 'card-variant-price-row-highlight': finishOption !== FINISH_NONFOIL }"
                  >
                    <span class="card-variant-key">{{ cardFinishLabel(card, finishOption) }}</span>
                    <span>{{ formatEuro(marketValueForFinish(card, finishOption)) }}</span>
                  </div>
                </template>
              </div>
            </div>
          </div>
        </div>
      </template>
    </div>
    </EdgeCarousel>
  </section>
</template>
