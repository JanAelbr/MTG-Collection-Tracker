<script setup>
import "../styles/favorites-home.css";
import { computed, onActivated, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, clearClientCache, ignoreAborted, peekCachedGet } from "../api";
import LoadingIndicator from "../components/LoadingIndicator.vue";
import { syncFavoritesFromPayload, useFavorites } from "../composables/favorites";
import { fetchPricingSettings } from "../composables/pricingSettings";
import { useSetGalleryFilter } from "../composables/setGalleryFilter";
import { collectionRouteForSet } from "../utils/setScope";
import { formatEuro, formatProfit, setShortName } from "../utils/format";
import { MANA_COLOR_HEX } from "../utils/mtgTheme";
import { resolveSetIconUri, scryfallSmallImageUri } from "../utils/scryfall";
import { cardFinish, cardRouteQuery } from "../utils/finishes";
import {
  cardFavoriteKeyFromCard,
  favoriteArtStyleKey,
  favoriteCardKey,
} from "../utils/favorites";
import { applyGalleryDisplayToCards } from "../utils/priceStrategies";
import { filterCollectionCards } from "../utils/collectionFilters";
import CardPreviewDialog from "../components/CardPreviewDialog.vue";
import FavoriteDayChangeTiles from "../components/FavoriteDayChangeTiles.vue";
import ManaSymbols from "../components/ManaSymbols.vue";
import PriceSyncMiniCardList from "../components/PriceSyncMiniCardList.vue";
import PriceSyncMoversPanel from "../components/PriceSyncMoversModal.vue";
import {
  bindHomeChangesNavigation,
  lastPriceSyncOutcome,
  showStoredPriceSyncMovers,
} from "../composables/startupPriceSync";
import { deckDayRows } from "../utils/deckBrowse";
import { homeChangesRoute, homeRouteQueryValue } from "../utils/homeRoutes";
import {
  DAY_CHANGE_METRIC_AVG1,
  DAY_CHANGE_METRIC_TREND,
  HOME_PRICE_TINT_FLOOR,
  cardsForDayMetric,
  compareCardsByCollectorNumber,
  deckPrintKey,
  firstPriceSyncCards,
  favoriteArtStyleDayRows,
  favoriteCardDayRows,
  favoriteSetDayRows,
  favoriteSetsDayTotal,
  homeAvg1DayCards,
  loadDayChangeMetric,
  rankHomeMoverRows,
  saveDayChangeMetric,
  sortRowsByAbsDelta,
  splitFavoriteSets,
} from "../utils/priceSyncMovers";

defineOptions({ name: "FavoritesHomeView" });

const route = useRoute();
const router = useRouter();
const showingDetail = computed(() => Boolean(
  homeRouteQueryValue(route.query.set)
  || homeRouteQueryValue(route.query.art)
  || homeRouteQueryValue(route.query.deck),
));
const dayChangeMetric = ref(loadDayChangeMetric());
watch(dayChangeMetric, (metric) => {
  saveDayChangeMetric(metric);
});
const payload = ref(peekCachedGet("/favorites"));
const deckIndex = ref(peekCachedGet("/decks/browse-index"));
const decksLoaded = ref(Boolean(deckIndex.value));
const loading = ref(!payload.value);
const loadError = ref("");
const dragArtFrom = ref(-1);
const dragArtOver = ref(-1);
const lastPriceSyncStatus = ref(null);
const catalogSetNames = ref(new Map());
const catalogSets = ref([]);
const { showSetBrowserSubsets } = useSetGalleryFilter();
const { toggleArtStyleFavorite, toggleCardFavorite, favoriteArtStyles } = useFavorites();

const sets = computed(() => payload.value?.sets || []);
const artStyles = computed(() => payload.value?.artStyles || []);
const cards = computed(() => payload.value?.cards || []);
const syncCards = computed(() => firstPriceSyncCards(
  lastPriceSyncOutcome.value,
  lastPriceSyncStatus.value,
));
const detailSyncCards = computed(() => cardsForDayMetric(
  syncCards.value,
  dayChangeMetric.value,
));
const avg1SyncCards = computed(() => homeAvg1DayCards(syncCards.value));
const favoriteStyleDayByKey = computed(() => {
  const avg1ById = new Map(favoriteArtStyleDayRows(artStyles.value, avg1SyncCards.value)
    .map((row) => [row.id, row]));
  return new Map(favoriteArtStyleDayRows(artStyles.value, syncCards.value).map((row) => [
    favoriteArtStyleKey(row.setCode, row.artStyle),
    { ...row, avg1: avg1ById.get(row.id) },
  ]));
});
const ownedCards = computed(() => filterCollectionCards(cards.value, {
  ownedFilter: "owned",
}));
function sortChangedFirst(rows) {
  return rows.slice().sort((left, right) => {
    const leftMoved = Number(left.delta) !== 0;
    const rightMoved = Number(right.delta) !== 0;
    if (leftMoved !== rightMoved) {
      return leftMoved ? -1 : 1;
    }
    if (leftMoved) {
      return Math.abs(right.delta) - Math.abs(left.delta);
    }
    return 0;
  });
}

const splitFavoriteSetRows = computed(() =>
  splitFavoriteSets(sets.value, catalogSets.value, {
    includeHiddenSubsets: showSetBrowserSubsets.value,
  }),
);
const favoriteSetDayTiles = computed(() => favoriteSetDayRows(
  splitFavoriteSetRows.value, syncCards.value,
));
const avg1SetDayTiles = computed(() => favoriteSetDayRows(
  splitFavoriteSetRows.value, avg1SyncCards.value,
));
const detailSetDayTiles = computed(() =>
  favoriteSetDayRows(splitFavoriteSetRows.value, detailSyncCards.value),
);
const favoriteSetSummaries = computed(() => {
  const tiles = new Map(favoriteSetDayTiles.value.map((row) => [row.setCode, row]));
  const avg1ByCode = new Map(avg1SetDayTiles.value.map((row) => [row.setCode, row]));
  const rows = splitFavoriteSetRows.value.map((set) => {
    const setCode = String(set.setCode || "").trim().toUpperCase();
    const tile = tiles.get(setCode);
    return {
      ...set,
      setCode,
      memberCodes: [setCode],
      ownedCount: set.ownedCount ?? null,
      catalogCount: set.catalogCount ?? null,
      up: tile?.up || 0,
      down: tile?.down || 0,
      delta: tile?.delta || 0,
      upCount: tile?.upCount || 0,
      downCount: tile?.downCount || 0,
      avg1: avg1ByCode.get(setCode),
    };
  });
  return sortRowsByAbsDelta(rows);
});
const favoriteSetsTotal = computed(() =>
  favoriteSetsDayTotal(favoriteSetDayTiles.value, syncCards.value),
);
const avg1SetsTotal = computed(() =>
  favoriteSetsDayTotal(avg1SetDayTiles.value, avg1SyncCards.value),
);

async function loadLastPriceSync() {
  const status = await ignoreAborted(api.getPriceSyncStatus());
  if (status) {
    lastPriceSyncStatus.value = status;
  }
}

function styleChangesRoute(style) {
  return homeChangesRoute({ setCode: style.setCode, artStyle: style.artStyle });
}

function openLastPriceMovers() {
  showStoredPriceSyncMovers(lastPriceSyncStatus.value || lastPriceSyncOutcome.value);
  if (route.name === "home" && !showingDetail.value) {
    document.getElementById("home-movers")?.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  router.push(homeChangesRoute());
}

function cardRoute(card) {
  return {
    name: "card",
    params: {
      setCode: card.setCode,
      collectorNumber: String(card.collectorNumber),
    },
    query: cardRouteQuery(cardFinish(card)),
  };
}

function favoriteSetOwnedCaption(set) {
  if (set?.ownedCount == null || set?.catalogCount == null) {
    return "";
  }
  return `${set.ownedCount} of ${set.catalogCount} owned`;
}

function openFavoriteCard(row) {
  router.push(cardRoute(row));
}

async function onCardOwnershipChanged() {
  await loadFavorites({ silent: true });
}

const displayCards = computed(() => applyGalleryDisplayToCards(ownedCards.value));
const favoriteCardDayTiles = computed(() =>
  sortChangedFirst(favoriteCardDayRows(displayCards.value, syncCards.value, { dualMetric: true })),
);

const displayArtStyles = computed(() =>
  artStyles.value.map((style) => {
    const cards = applyGalleryDisplayToCards(filterCollectionCards(style.cards || [], {
      ownedFilter: "owned",
    }));
    const tiles = favoriteCardDayRows(cards, syncCards.value, { dualMetric: true });
    return {
      ...style,
      cardTiles: sortChangedFirst(tiles.sort(compareCardsByCollectorNumber)),
      dayChange: favoriteStyleDayByKey.value.get(favoriteArtStyleKey(style.setCode, style.artStyle)),
    };
  }),
);

const gallerySummary = computed(() => {
  const allTiles = [
    ...favoriteCardDayTiles.value,
    ...displayArtStyles.value.flatMap((style) => style.cardTiles),
  ];
  const owned = new Set(allTiles.map((row) => row.id)).size;
  const changed = new Set(allTiles.filter((row) => row.delta).map((row) => row.id)).size;
  return `${owned} owned card${owned === 1 ? "" : "s"} · ${changed} changed`;
});

const homeMoverSections = computed(() => {
  const { risers, fallers } = rankHomeMoverRows(syncCards.value);
  if (!risers.length && !fallers.length) {
    return [];
  }
  return [
    { title: "Risers", side: "up", rows: risers },
    { title: "Fallers", side: "down", rows: fallers },
  ].map((section) => ({
    ...section,
    totals: section.rows.reduce((total, row) => {
      total[row.homePrices.primary] += row.delta;
      return total;
    }, { trend: 0, avg1: 0 }),
  }));
});

const trendDeckRows = computed(() => deckDayRows(
  deckIndex.value?.decks || [],
  deckIndex.value?.pages || {},
  syncCards.value,
));
const avg1DeckById = computed(() => {
  const pages = deckIndex.value?.pages || {};
  const avg1Keys = new Set(avg1SyncCards.value.map(deckPrintKey).filter(Boolean));
  const decks = (deckIndex.value?.decks || []).filter((deck) =>
    (pages[deck.id]?.ownedPrints || []).some((line) => avg1Keys.has(deckPrintKey(line))),
  );
  return new Map(deckDayRows(decks, pages, avg1SyncCards.value).map((row) => [row.id, row]));
});
const homeDeckRows = computed(() => trendDeckRows.value.map((row) => ({
  ...row,
  avg1: avg1DeckById.value.get(row.id),
})));
function deckTotal(rows) {
  return [...rows].reduce((total, row) => ({
    up: total.up + row.up,
    down: total.down + row.down,
    delta: total.delta + row.delta,
  }), { up: 0, down: 0, delta: 0 });
}
const homeDeckTotal = computed(() => deckTotal(trendDeckRows.value));
const avg1DeckTotal = computed(() => deckTotal(avg1DeckById.value.values()));
const isEmpty = computed(
  () => !sets.value.length && !artStyles.value.length && !cards.value.length && !homeDeckRows.value.length,
);

function avg1NetCaption(change) {
  return `Avg 1 day: rose ${formatProfit(change.up)}, fell ${formatProfit(change.down)}, net ${formatProfit(change.delta)}`;
}

function setRoute(set) {
  return collectionRouteForSet(set.setCode);
}

function setChangesRoute(set) {
  return homeChangesRoute({ setCode: set.setCode });
}

function artStyleRoute(style) {
  return collectionRouteForSet(style.setCode, style.artStyle);
}

function setIcon(set) {
  return set.iconUri || resolveSetIconUri(set);
}

function artCountLabel(style) {
  if (style.ownedCount == null || style.catalogCount == null) {
    return "";
  }
  return `${style.ownedCount}/${style.catalogCount}`;
}

function fullSetName(code, label = "") {
  const cleaned = setShortName({
    setCode: code,
    label: label || code,
  });
  const normalized = String(code || "").trim().toUpperCase();
  if (cleaned && cleaned.toUpperCase() !== normalized) {
    return cleaned;
  }
  return "";
}

const setNameByCode = computed(() => {
  const names = new Map();
  const remember = (code, label) => {
    const key = String(code || "").trim().toUpperCase();
    if (!key || names.has(key)) {
      return;
    }
    const name = fullSetName(key, label);
    if (name) {
      names.set(key, name);
    }
  };
  for (const set of sets.value) {
    remember(set.setCode, set.name || set.label);
  }
  for (const card of cards.value) {
    remember(card.setCode, card.setLabel || card.setName);
  }
  for (const style of artStyles.value) {
    remember(style.setCode, style.setName);
    for (const card of style.cards || []) {
      remember(card.setCode, card.setName || card.setLabel);
    }
  }
  return names;
});

function setNameFor(code) {
  const key = String(code || "").trim().toUpperCase();
  return setNameByCode.value.get(key) || catalogSetNames.value.get(key) || key;
}

async function loadCatalogSetNames() {
  const meta = await ignoreAborted(api.getReportsMeta());
  if (!meta) {
    return;
  }
  const next = new Map();
  const visible = [];
  for (const set of meta.sets || []) {
    const code = String(set.setCode || "").trim().toUpperCase();
    if (!code || code === "ALL") {
      continue;
    }
    visible.push(set);
    const name = fullSetName(code, set.name || set.label);
    if (name) {
      next.set(code, name);
    }
  }
  catalogSets.value = visible;
  catalogSetNames.value = next;
}

function artStyleTitle(style) {
  const counts = artCountLabel(style);
  const base = `${setNameFor(style.setCode)} · ${style.artStyle}`;
  return counts ? `${base} (${counts})` : base;
}

async function loadFavorites({ silent = false } = {}) {
  const cached = peekCachedGet("/favorites");
  if (cached) {
    syncFavoritesFromPayload(cached);
    payload.value = cached;
    loading.value = false;
    return;
  }
  if (!silent) {
    loading.value = true;
    loadError.value = "";
  }
  try {
    const next = await ignoreAborted(api.getFavorites());
    if (!next) {
      return;
    }
    syncFavoritesFromPayload(next);
    payload.value = next;
  } catch (error) {
    if (!silent) {
      loadError.value = error.message || "Could not load home.";
    }
  } finally {
    if (!silent) {
      loading.value = false;
    }
  }
}

function syncCardsFromFavoriteList(nextFavorites) {
  if (!payload.value) {
    return;
  }
  const keys = new Set(
    (nextFavorites || []).map((item) =>
      favoriteCardKey(item.setCode, item.collectorNumber, item.finish),
    ),
  );
  payload.value = {
    ...payload.value,
    cards: (payload.value.cards || []).filter((card) =>
      keys.has(cardFavoriteKeyFromCard(card)),
    ),
  };
}

function removeArtStyleFromPayload(setCode, artStyle) {
  if (!payload.value) {
    return;
  }
  const key = favoriteArtStyleKey(setCode, artStyle);
  payload.value = {
    ...payload.value,
    artStyles: (payload.value.artStyles || []).filter(
      (style) => favoriteArtStyleKey(style.setCode, style.artStyle) !== key,
    ),
  };
}

async function onUnfavoriteArtStyle(style) {
  const result = await toggleArtStyleFavorite(style.setCode, style.artStyle);
  if (!result) {
    return;
  }
  removeArtStyleFromPayload(style.setCode, style.artStyle);
}

async function onUnfavoriteCard(card) {
  const result = await toggleCardFavorite(card, cardFinish(card));
  if (!result || result.favorite) {
    return;
  }
  syncCardsFromFavoriteList(result.favoriteCards);
}

function clearArtDrag() {
  dragArtFrom.value = -1;
  dragArtOver.value = -1;
}

function onArtDragStart(index, event) {
  dragArtFrom.value = index;
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", String(index));
  }
}

function onArtDragOver(index, event) {
  if (dragArtFrom.value < 0) {
    return;
  }
  event.preventDefault();
  dragArtOver.value = index;
  if (event.dataTransfer) {
    event.dataTransfer.dropEffect = "move";
  }
}

async function onArtDrop(index, event) {
  event.preventDefault();
  const from = dragArtFrom.value;
  clearArtDrag();
  if (from < 0 || from === index || !payload.value) {
    return;
  }
  const next = artStyles.value.slice();
  const [moved] = next.splice(from, 1);
  next.splice(index, 0, moved);
  payload.value = { ...payload.value, artStyles: next };
  const body = next.map((style) => ({
    setCode: style.setCode,
    artStyle: style.artStyle,
  }));
  try {
    const result = await api.reorderFavoriteArtStyles(body);
    favoriteArtStyles.value = result.favoriteArtStyles || body;
    clearClientCache();
  } catch (error) {
    window.alert(error.message || "Could not reorder favourite art styles.");
    await loadFavorites({ silent: true });
  }
}

let unbindChangesNav = () => {};
let homeReady = false;

async function loadDeckSummaries() {
  const cached = peekCachedGet("/decks/browse-index");
  if (cached) {
    deckIndex.value = cached;
    decksLoaded.value = true;
    return;
  }
  try {
    const next = await ignoreAborted(api.getDeckBrowseIndex());
    if (!next) {
      return;
    }
    deckIndex.value = next;
  } catch {
    // Home still renders without the deck list.
  } finally {
    decksLoaded.value = true;
  }
}

function deckRoute(deck) {
  return homeChangesRoute({ deckId: deck.id });
}

function deckPageRoute(deck) {
  return { name: "deck-detail", params: { deckId: String(deck.id) } };
}

const deckZoom = ref(null);

function openDeckCommander(deck) {
  if (!deck?.imageUri) {
    return;
  }
  deckZoom.value = deck;
}

function refreshHome({ silent = false } = {}) {
  return Promise.all([
    fetchPricingSettings(),
    loadFavorites({ silent }),
    loadLastPriceSync(),
    loadCatalogSetNames(),
    loadDeckSummaries(),
  ]);
}

onMounted(() => {
  unbindChangesNav = bindHomeChangesNavigation(() => {
    openLastPriceMovers();
  });
  refreshHome();
});

onActivated(() => {
  if (!homeReady) {
    homeReady = true;
    return;
  }
  refreshHome({ silent: true });
});

onUnmounted(() => {
  unbindChangesNav();
});
</script>

<template>
  <div class="favorites-home-page collection-page" :class="{ 'is-changes': showingDetail }">
    <header class="favorites-home-header">
      <div class="favorites-home-header-row">
        <h1>Home</h1>
        <div v-if="showingDetail" class="favorites-home-header-controls">
          <div
            class="favorites-home-card-scope"
            role="group"
            aria-label="Day change metric"
          >
            <button
              type="button"
              :class="{ active: dayChangeMetric === DAY_CHANGE_METRIC_TREND }"
              :aria-pressed="dayChangeMetric === DAY_CHANGE_METRIC_TREND"
              @click="dayChangeMetric = DAY_CHANGE_METRIC_TREND"
            >
              Trend
            </button>
            <button
              type="button"
              :class="{ active: dayChangeMetric === DAY_CHANGE_METRIC_AVG1 }"
              :aria-pressed="dayChangeMetric === DAY_CHANGE_METRIC_AVG1"
              @click="dayChangeMetric = DAY_CHANGE_METRIC_AVG1"
            >
              Avg 1 day
            </button>
          </div>
        </div>
      </div>
      <p v-if="!showingDetail" class="favorites-home-intro">
        Open a card’s price details for the gap vs Trend and last-sync breakdown. Drag art-style rows to reorder.
      </p>
    </header>

    <LoadingIndicator v-if="loading" label="Loading home…" />
    <p v-else-if="loadError" class="favorites-home-error">{{ loadError }}</p>
    <template v-else>
      <p v-if="isEmpty && decksLoaded && !showingDetail" class="favorites-home-empty">
        Nothing on Home yet. Star a card tile, an art style in the filter list, or a set in the gallery.
      </p>

      <template v-if="!showingDetail">
      <div
        v-if="cards.length || artStyles.length"
        class="favorites-home-gallery-toolbar"
      >
        <p class="favorites-home-gallery-summary">{{ gallerySummary }}</p>
      </div>

      <div
        v-if="sets.length || homeMoverSections.length || cards.length"
        class="favorites-home-card-row"
      >
        <section v-if="sets.length" class="favorites-home-section home-panel favorites-home-sets-pane">
          <div class="favorites-home-section-header">
            <h2>Favourite sets</h2>
            <p class="favorites-home-set-total">
              <span class="is-up"><span class="favorites-home-figure-label">Rose</span>{{ formatProfit(favoriteSetsTotal.up) }}</span>
              <span class="is-down"><span class="favorites-home-figure-label">Fell</span>{{ formatProfit(favoriteSetsTotal.down) }}</span>
              <span>
                <span class="favorites-home-figure-label">Trend</span>
                <strong :class="favoriteSetsTotal.delta < 0 ? 'is-down' : 'is-up'">{{ formatProfit(favoriteSetsTotal.delta) }}</strong>
              </span>
              <span v-if="avg1SetsTotal.current" :title="avg1NetCaption(avg1SetsTotal)">
                <span class="favorites-home-figure-label">Avg 1 day</span>
                <b :class="avg1SetsTotal.delta < 0 ? 'is-down' : 'is-up'">{{ formatProfit(avg1SetsTotal.delta) }}</b>
              </span>
            </p>
          </div>
          <div class="favorites-home-set-grid">
            <div
              v-for="set in favoriteSetSummaries"
              :key="set.setCode"
              class="favorites-home-set-card"
            >
              <div class="favorites-home-set-main">
                <RouterLink
                  :to="setRoute(set)"
                  class="favorites-home-set-icon-link"
                  :aria-label="`Open ${setNameFor(set.setCode)} in the collection`"
                  title="Open in the collection"
                >
                  <img
                    v-if="setIcon(set)"
                    :src="setIcon(set)"
                    alt=""
                    class="favorites-home-set-icon"
                    loading="lazy"
                  >
                </RouterLink>
                <RouterLink
                  :to="setChangesRoute(set)"
                  class="favorites-home-set-summary"
                  :aria-label="`Open price changes for ${setNameFor(set.setCode)}, ${favoriteSetOwnedCaption(set)}, Trend: ${set.upCount} rose ${formatProfit(set.up)}, ${set.downCount} fell ${formatProfit(set.down)}, net ${formatProfit(set.delta)}${set.avg1?.current ? `; ${avg1NetCaption(set.avg1)}` : ''}`"
                  title="Open price changes"
                >
                  <span class="favorites-home-set-heading">
                    <span class="favorites-home-set-meta">
                      <strong>{{ setNameFor(set.setCode) }}</strong>
                    </span>
                    <span
                      class="favorite-set-delta"
                      :class="set.delta < 0 ? 'is-down' : 'is-up'"
                    >
                      <span class="favorites-home-metric-net">Trend <strong>{{ formatProfit(set.delta) }}</strong></span>
                      <span v-if="set.avg1?.current" class="favorites-home-metric-net" :title="avg1NetCaption(set.avg1)">
                        Avg 1 day <b :class="set.avg1.delta < 0 ? 'is-down' : 'is-up'">{{ formatProfit(set.avg1.delta) }}</b>
                      </span>
                    </span>
                  </span>
                  <span class="favorites-home-set-figures">
                    <span v-if="favoriteSetOwnedCaption(set)" class="favorites-home-set-caption is-owned">
                      {{ favoriteSetOwnedCaption(set) }}
                    </span>
                    <span class="favorites-home-set-moves">
                      <span class="favorites-home-set-figure is-up">
                        <span class="favorites-home-figure-label">Rose</span>
                        <span>{{ formatProfit(set.up) }}</span>
                        <strong>({{ set.upCount }})</strong>
                      </span>
                      <span class="favorites-home-set-figure is-down">
                        <span class="favorites-home-figure-label">Fell</span>
                        <span>{{ formatProfit(set.down) }}</span>
                        <strong>({{ set.downCount }})</strong>
                      </span>
                    </span>
                  </span>
                </RouterLink>
              </div>
            </div>
          </div>
        </section>
        <section v-if="cards.length" class="favorites-home-section home-panel favorites-home-cards-pane">
          <div class="favorites-home-section-header">
            <h2>Favourite cards</h2>
          </div>
          <FavoriteDayChangeTiles
            v-if="favoriteCardDayTiles.length"
            class="favorites-home-card-list"
            variant="list"
            columns
            :background-floor="HOME_PRICE_TINT_FLOOR"
            :items="favoriteCardDayTiles"
            @select="openFavoriteCard"
            @ownership-changed="onCardOwnershipChanged"
          >
            <template #extra="{ item }">
              <button
                type="button"
                class="favorites-home-star is-favorite favorite-day-tile-star"
                aria-label="Unfavourite card"
                title="Unfavourite card"
                @click.stop="onUnfavoriteCard(item)"
              >
                ★
              </button>
            </template>
          </FavoriteDayChangeTiles>
          <p v-else class="favorites-home-muted">
            No owned favourite cards.
          </p>
        </section>
        <div
          v-if="homeMoverSections.length"
          id="home-movers"
          class="favorites-home-mover-pair"
        >
          <section
            v-for="section in homeMoverSections"
            :key="section.side"
            class="favorites-home-section home-panel favorites-home-movers"
          >
            <div class="favorites-home-section-header">
              <h2>{{ section.title }}</h2>
              <p v-if="section.rows.length" class="favorites-home-set-total" title="Totals of the moves used to rank these cards">
                <span v-if="section.totals.trend" :class="`is-${section.side}`">
                  <span class="favorites-home-figure-label">Trend</span>{{ formatProfit(section.totals.trend) }}
                </span>
                <span v-if="section.totals.avg1" :class="`is-${section.side}`">
                  <span class="favorites-home-figure-label">Avg 1 day</span>{{ formatProfit(section.totals.avg1) }}
                </span>
              </p>
            </div>
            <PriceSyncMiniCardList
              v-if="section.rows.length"
              variant="home"
              :rows="section.rows"
              :direction="section.side"
              :source-cards="displayCards"
              :background-floor="HOME_PRICE_TINT_FLOOR"
            />
            <p v-else class="favorites-home-muted">No {{ section.title.toLowerCase() }} this sync.</p>
          </section>
        </div>
      </div>

      <section v-if="artStyles.length" class="favorites-home-section home-panel">
        <div class="favorites-home-section-header">
          <h2>Art styles</h2>
        </div>
        <div class="favorites-home-art-list">
        <div
          v-for="(style, index) in displayArtStyles"
          :key="`${style.setCode}|${style.artStyle}`"
          class="favorites-home-art-row"
          :class="{
            'is-dragging': dragArtFrom === index,
            'is-drop-target': dragArtOver === index && dragArtFrom !== index,
          }"
          @dragover="onArtDragOver(index, $event)"
          @drop="onArtDrop(index, $event)"
          @dragend="clearArtDrag"
        >
          <div class="favorites-home-art-row-header">
            <span
              class="favorites-home-drag-handle"
              draggable="true"
              title="Drag to reorder"
              role="button"
              tabindex="0"
              aria-label="Drag to reorder art style"
              @dragstart="onArtDragStart(index, $event)"
            >⋮⋮</span>
            <RouterLink :to="artStyleRoute(style)" class="favorites-home-art-row-title">
              {{ artStyleTitle(style) }}
            </RouterLink>
            <RouterLink
              v-if="style.dayChange"
              :to="styleChangesRoute(style)"
              class="favorites-home-art-moves"
              :aria-label="`Open price changes for ${artStyleTitle(style)}`"
              :title="`Trend: rose ${formatProfit(style.dayChange.up)}, fell ${formatProfit(style.dayChange.down)}`"
            >
              <span class="favorites-home-metric-net">
                Trend <b :class="style.dayChange.delta < 0 ? 'is-down' : 'is-up'">{{ formatProfit(style.dayChange.delta) }}</b>
              </span>
              <span v-if="style.dayChange.avg1?.current" class="favorites-home-metric-net" :title="avg1NetCaption(style.dayChange.avg1)">
                Avg 1 day <b :class="style.dayChange.avg1.delta < 0 ? 'is-down' : 'is-up'">{{ formatProfit(style.dayChange.avg1.delta) }}</b>
              </span>
            </RouterLink>
            <button
              type="button"
              class="favorites-home-star is-favorite"
              aria-label="Unfavourite art style"
              title="Unfavourite art style"
              @click="onUnfavoriteArtStyle(style)"
            >
              ★
            </button>
          </div>
          <div v-if="style.cardTiles.length" class="favorites-home-art-today">
            <FavoriteDayChangeTiles
              variant="list"
              columns
              :background-floor="HOME_PRICE_TINT_FLOOR"
              :items="style.cardTiles"
              empty-label="No owned cards in this art style."
              @select="openFavoriteCard"
              @ownership-changed="onCardOwnershipChanged"
            />
          </div>
          <p v-else class="favorites-home-muted">
            No owned cards in this art style.
          </p>
        </div>
        </div>
      </section>

      <section v-if="homeDeckRows.length" class="favorites-home-section home-panel">
        <div class="favorites-home-section-header">
          <h2>Decks</h2>
          <p class="favorites-home-set-total">
            <span class="is-up"><span class="favorites-home-figure-label">Rose</span>{{ formatProfit(homeDeckTotal.up) }}</span>
            <span class="is-down"><span class="favorites-home-figure-label">Fell</span>{{ formatProfit(homeDeckTotal.down) }}</span>
            <span>
              <span class="favorites-home-figure-label">Trend</span>
              <strong :class="homeDeckTotal.delta < 0 ? 'is-down' : 'is-up'">{{ formatProfit(homeDeckTotal.delta) }}</strong>
            </span>
            <span v-if="avg1DeckById.size" :title="avg1NetCaption(avg1DeckTotal)">
              <span class="favorites-home-figure-label">Avg 1 day</span>
              <b :class="avg1DeckTotal.delta < 0 ? 'is-down' : 'is-up'">{{ formatProfit(avg1DeckTotal.delta) }}</b>
            </span>
          </p>
        </div>
        <div class="favorites-home-deck-grid">
          <article
            v-for="deck in homeDeckRows"
            :key="deck.id"
            class="favorites-home-deck-card"
            :style="{ '--deck-accent': MANA_COLOR_HEX[deck.colors[0]] || MANA_COLOR_HEX.C }"
          >
            <button
              v-if="deck.imageUri"
              type="button"
              class="favorites-home-deck-art-link"
              :aria-label="`View larger image of ${deck.commanderName || deck.name}`"
              title="View larger image"
              @click="openDeckCommander(deck)"
            >
              <img
                class="favorites-home-deck-art"
                :src="scryfallSmallImageUri(deck.imageUri)"
                alt=""
              >
            </button>
            <span v-else class="favorites-home-deck-art is-empty" aria-hidden="true"></span>
            <RouterLink
              :to="deckPageRoute(deck)"
              class="favorites-home-deck-meta"
              :aria-label="`Open ${deck.name}`"
              title="Open deck"
            >
              <span class="favorites-home-deck-title">
                <strong>{{ deck.name }}</strong>
                <span v-if="deck.favorite" class="favorites-home-deck-star" aria-label="Favourite deck">★</span>
              </span>
              <span class="favorites-home-deck-sub">
                <ManaSymbols :colors="deck.colors" :size="14" />
                <span v-if="deck.commanders">{{ deck.commanders }}</span>
              </span>
            </RouterLink>
            <RouterLink
              :to="deckRoute(deck)"
              class="favorites-home-deck-diff"
              :class="deck.delta < 0 ? 'is-down' : 'is-up'"
              :aria-label="`Open price changes for ${deck.name}, Trend net ${formatProfit(deck.delta)}${deck.avg1 ? `; ${avg1NetCaption(deck.avg1)}` : ''}`"
              title="Open price changes"
            >
              <strong class="favorites-home-deck-pill" :class="deck.delta < 0 ? 'is-down' : 'is-up'">
                Trend {{ formatProfit(deck.delta) }}
              </strong>
              <span class="favorites-home-deck-split">
                <span class="is-up">{{ formatProfit(deck.up) }}</span>
                <span class="is-down">{{ formatProfit(deck.down) }}</span>
              </span>
              <span
                v-if="deck.avg1"
                class="favorites-home-metric-net"
                :title="avg1NetCaption(deck.avg1)"
              >
                Avg 1 day <b :class="deck.avg1.delta < 0 ? 'is-down' : 'is-up'">{{ formatProfit(deck.avg1.delta) }}</b>
              </span>
              <span v-if="deck.current != null" class="favorites-home-deck-owned">{{ formatEuro(deck.current) }}</span>
            </RouterLink>
          </article>
        </div>
        <CardPreviewDialog
          v-if="deckZoom"
          :image-uri="deckZoom.imageUri"
          :alt="deckZoom.commanderName || deckZoom.name"
          :set-code="deckZoom.setCode"
          :collector-number="deckZoom.collectorNumber"
          :finish="deckZoom.finish"
          :seed="deckZoom"
          @close="deckZoom = null"
        />
      </section>
      </template>
      <PriceSyncMoversPanel
        v-else
        :cards="detailSyncCards"
        :movers="lastPriceSyncOutcome?.movers"
        :set-day-tiles="detailSetDayTiles"
        :source-cards="displayCards"
        :decks="deckIndex?.decks || []"
        :deck-pages="deckIndex?.pages || {}"
        :art-styles="artStyles"
      />
    </template>
  </div>
</template>
