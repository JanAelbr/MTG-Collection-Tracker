<script setup>
import "../styles/decks.css";
import { computed, nextTick, onActivated, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import DeckCardGrid from "../components/DeckCardGrid.vue";
import DeckCardStacks from "../components/DeckCardStacks.vue";
import DeckCardsTable from "../components/DeckCardsTable.vue";
import DeckOverview from "../components/DeckOverview.vue";
import DeckSwapCardModal from "../components/DeckSwapCardModal.vue";
import DeckCsvImportModal from "../components/DeckCsvImportModal.vue";
import DeckCommanderPane from "../components/DeckCommanderPane.vue";
import CollectionGalleryScaleControl from "../components/CollectionGalleryScaleControl.vue";
import ManaSymbols from "../components/ManaSymbols.vue";
import { api, clearClientCache } from "../api";
import { cacheKeyFor, getCachedEntry } from "../apiCache";
import LoadingIndicator from "../components/LoadingIndicator.vue";
import { useAsyncLoad } from "../composables/useAsyncLoad";
import { usePricingSettings } from "../composables/pricingSettings";
import {
  mergeOwnershipPatchesIntoPages,
  ownershipRevision,
} from "../composables/cardContextMenu";
import {
  DECK_CARD_SCALE_OPTIONS,
  getStoredDeckCardScale,
  setStoredDeckCardScale,
} from "../utils/deckBrowse";
import { useDeckCardsView } from "../composables/deckCardsView";
import { useDeckRename } from "../composables/useDeckRename";
import {
  buildDeckCardGroups,
  buildEmptyDeckCardGroups,
  commanderColorIdentity,
  DECK_COLOR_ORDER,
  filterDeckCards,
  sortDeckCards,
  splitCommanderCards,
} from "../utils/deckCards";
import { cardFinish } from "../utils/finishes";
import { colorIdentityBackgroundStyle } from "../utils/mtgTheme";

defineOptions({ name: "DecksView" });

const route = useRoute();
const router = useRouter();

const deckId = computed(() => String(route.params.deckId || "").trim());
const browseIndex = ref(null);
const { deckCardsView, setDeckCardsView } = useDeckCardsView();
const deckSearchQuery = ref("");
const deckOwnershipFilter = ref("all");
const deckColorFilters = ref([]);
const deckCardSort = ref("name");
const deckCardSortDir = ref("asc");
/** Collapsed type-group keys shared across Images / Stacks / Table. */
const collapsedDeckTypeKeys = ref(new Set());
const csvImportOpen = ref(false);
const storagePickModal = ref({
  open: false,
  mode: "add",
  card: null,
  section: "main",
  cardType: "",
  typeLabel: "",
});
const refreshingUnpricedMetadata = ref(false);
const unpricedMetadataMessage = ref("");
const unpricedMetadataError = ref("");
const loadingDeckCards = ref(false);
const hasMounted = ref(false);

const { loading: loadingBrowse, run: runBrowseLoad } = useAsyncLoad();
const {
  settings: pricingSettings,
  fetchPricingSettings,
} = usePricingSettings();

const deckImagesCardScale = ref(getStoredDeckCardScale("images"));
const deckStacksCardScale = ref(getStoredDeckCardScale("stacks"));

const showCardScaleControl = computed(
  () => deckCardsView.value === "images" || deckCardsView.value === "stacks",
);

const activeDeckCardScale = computed(() =>
  (deckCardsView.value === "stacks" ? deckStacksCardScale.value : deckImagesCardScale.value),
);

const deckCardScaleStyle = computed(() => (
  showCardScaleControl.value
    ? { "--collection-card-scale": String(activeDeckCardScale.value / 100) }
    : undefined
));

function setDeckCardScale(scale) {
  const value = Number(scale);
  const normalized = DECK_CARD_SCALE_OPTIONS.includes(value) ? value : 100;
  if (deckCardsView.value === "stacks") {
    deckStacksCardScale.value = normalized;
    setStoredDeckCardScale("stacks", normalized);
    return;
  }
  deckImagesCardScale.value = normalized;
  setStoredDeckCardScale("images", normalized);
}

const decks = computed(() => browseIndex.value?.decks || []);
const browsePages = computed(() => browseIndex.value?.pages || {});
const browseStats = computed(() => browsePages.value[String(deckId.value)] || null);
const activeBrowseDeck = computed(
  () => decks.value.find((deck) => String(deck.id) === String(deckId.value)) || null,
);

const activeDeckDisplayName = computed(() =>
  String(activeBrowseDeck.value?.name || activeBrowseDeck.value?.label || "").trim() || "Deck",
);

const {
  renaming: stickyRenaming,
  draft: stickyRenameDraft,
  error: stickyRenameError,
  saving: stickyRenameSaving,
  inputRef: stickyRenameInputRef,
  startRename: startStickyRename,
  cancelRename: cancelStickyRename,
  onRenameBlur: onStickyRenameBlur,
  saveRename: saveStickyRename,
} = useDeckRename(
  () => deckId.value,
  () => activeBrowseDeck.value?.name || "",
  (updatedDeck) => onDeckRenamed(updatedDeck),
);

watch(deckId, () => {
  cancelStickyRename();
  collapsedDeckTypeKeys.value = new Set();
  deckSearchQuery.value = "";
});

const commanderCards = computed(() => {
  const source = Array.isArray(browseStats.value?.cards)
    ? browseStats.value.cards
    : (browseStats.value?.previewCards || []);
  const { commanders } = splitCommanderCards(source);
  return sortDeckCards(commanders, "name");
});

const deckColorIdentity = computed(() => commanderColorIdentity(commanderCards.value));

const activeDeckIdentityStyle = computed(() =>
  colorIdentityBackgroundStyle(deckColorIdentity.value, { angle: 160 }),
);

const mainDeckCards = computed(() => {
  const { deckCards } = splitCommanderCards(browseStats.value?.cards || []);
  return deckCards;
});

const deckCardsReady = computed(() => Array.isArray(browseStats.value?.cards));

const isDeckEmpty = computed(() => {
  if (!deckCardsReady.value) {
    return Number(browseStats.value?.deckSize || 0) === 0;
  }
  return mainDeckCards.value.length === 0;
});

const showDeckCardsLoading = computed(() => (
  Boolean(deckId.value)
  && (loadingDeckCards.value || (!deckCardsReady.value && Number(browseStats.value?.deckSize || 0) > 0))
));

const filteredDeckCards = computed(() =>
  filterDeckCards(mainDeckCards.value, {
    searchQuery: deckSearchQuery.value,
    colorFilters: deckColorFilters.value,
    ownershipFilter: deckOwnershipFilter.value,
  }),
);

const filteredAllDeckCards = computed(() =>
  filterDeckCards(browseStats.value?.cards || [], {
    searchQuery: deckSearchQuery.value,
    colorFilters: deckColorFilters.value,
    ownershipFilter: deckOwnershipFilter.value,
  }),
);

const activeFilteredCards = computed(() => {
  if (deckCardsView.value === "stacks" || deckCardsView.value === "table") {
    return filteredAllDeckCards.value;
  }
  if (deckCardsView.value === "overview") {
    return browseStats.value?.cards || [];
  }
  return filteredDeckCards.value;
});

const isFilterEmpty = computed(
  () => !isDeckEmpty.value && activeFilteredCards.value.length === 0,
);

const powerRefreshKey = computed(() =>
  (browseStats.value?.cards || [])
    .map((card) => `${card.cardName || card.name || ""}:${card.qty || 1}`)
    .join("|"),
);

const groupedBrowseCards = computed(() => {
  if (isDeckEmpty.value) {
    return buildEmptyDeckCardGroups();
  }
  return buildDeckCardGroups(filteredDeckCards.value, deckCardSort.value, deckCardSortDir.value);
});

const groupedStackCards = computed(() => {
  if (!(browseStats.value?.cards || []).length) {
    return buildEmptyDeckCardGroups();
  }
  return buildDeckCardGroups(filteredAllDeckCards.value, deckCardSort.value, deckCardSortDir.value);
});

const groupedTableCards = computed(() => {
  const allCards = browseStats.value?.cards || [];
  if (!allCards.length) {
    return buildEmptyDeckCardGroups();
  }
  return buildDeckCardGroups(filteredAllDeckCards.value, deckCardSort.value, deckCardSortDir.value);
});

const isTableBrowser = computed(
  () => deckCardsView.value === "table" && Boolean(activeBrowseDeck.value),
);

const activeTypeGroupKeys = computed(() => {
  const groups = deckCardsView.value === "stacks"
    ? groupedStackCards.value
    : deckCardsView.value === "table"
      ? groupedTableCards.value
      : groupedBrowseCards.value;
  return (groups || []).filter((group) => group.kind === "type").map((group) => group.key);
});

const anyDeckTypeCollapsed = computed(() =>
  activeTypeGroupKeys.value.some((key) => collapsedDeckTypeKeys.value.has(key)),
);

function isDeckTypeExpanded(key) {
  return !collapsedDeckTypeKeys.value.has(key);
}

function toggleDeckTypeCollapsed(key) {
  if (!key) {
    return;
  }
  const next = new Set(collapsedDeckTypeKeys.value);
  if (next.has(key)) {
    next.delete(key);
  } else {
    next.add(key);
  }
  collapsedDeckTypeKeys.value = next;
}

function expandAllDeckTypes() {
  collapsedDeckTypeKeys.value = new Set();
}

function collapseAllDeckTypes() {
  collapsedDeckTypeKeys.value = new Set(activeTypeGroupKeys.value);
}

function openEmptyDeckAdd() {
  storagePickModal.value = {
    open: true,
    mode: "add",
    card: null,
    section: "main",
    cardType: "",
    typeLabel: "",
  };
}

function openTableTypeAdd(group) {
  storagePickModal.value = {
    open: true,
    mode: "add",
    card: null,
    section: group.section || "main",
    cardType: group.type || "",
    typeLabel: group.label || "",
  };
}

function closeStoragePickModal() {
  storagePickModal.value = {
    open: false,
    mode: "add",
    card: null,
    section: "main",
    cardType: "",
    typeLabel: "",
  };
}

function openCsvImport() {
  csvImportOpen.value = true;
}

function closeCsvImport() {
  csvImportOpen.value = false;
}

function openSwapModal(card) {
  if (!card || !deckId.value) {
    return;
  }
  storagePickModal.value = {
    open: true,
    mode: "swap",
    card,
    section: String(card.section || "main").trim().toLowerCase() || "main",
    cardType: "",
    typeLabel: "",
  };
}

async function onDeckCardSwapped(result) {
  closeStoragePickModal();
  await refreshDeckPage(result?.deckId || deckId.value);
}

function toggleColorFilter(color) {
  if (deckColorFilters.value.includes(color)) {
    deckColorFilters.value = deckColorFilters.value.filter((item) => item !== color);
    return;
  }
  deckColorFilters.value = [...deckColorFilters.value, color];
}

function clearColorFilters() {
  deckColorFilters.value = [];
}

async function loadBrowseIndex() {
  await runBrowseLoad(async () => {
    browseIndex.value = await api.getDeckBrowseIndex();
    mergeOwnershipPatchesIntoPages(browseIndex.value?.pages);
  });
}

function browseIndexCacheFresh() {
  return Boolean(getCachedEntry(cacheKeyFor("GET", "/decks/browse-index")));
}

function deckPageHasFullCards(deckKey = deckId.value) {
  const page = browseIndex.value?.pages?.[String(deckKey)];
  return Array.isArray(page?.cards);
}

const deckCardsLoadPromises = new Map();

async function ensureActiveDeckCardsLoaded({ force = false } = {}) {
  const key = String(deckId.value || "");
  if (!key || !browseIndex.value) {
    return;
  }
  if (!force && deckPageHasFullCards(key)) {
    return;
  }
  if (!force && deckCardsLoadPromises.has(key)) {
    return deckCardsLoadPromises.get(key);
  }
  loadingDeckCards.value = true;
  const promise = refreshDeckPage(key).finally(() => {
    deckCardsLoadPromises.delete(key);
    if (String(deckId.value) === key) {
      loadingDeckCards.value = false;
    }
  });
  deckCardsLoadPromises.set(key, promise);
  await promise;
}

function restoreScrollPosition(scrollY) {
  if (scrollY == null) {
    return;
  }
  nextTick(() => {
    requestAnimationFrame(() => {
      window.scrollTo(0, scrollY);
    });
  });
}

function applyDeckPageStats(deckKey, stats, { preserveScroll = true } = {}) {
  if (!browseIndex.value || !stats) {
    return;
  }
  const scrollY = preserveScroll ? window.scrollY : null;
  browseIndex.value = {
    ...browseIndex.value,
    pages: {
      ...browseIndex.value.pages,
      [String(deckKey)]: stats,
    },
  };
  mergeOwnershipPatchesIntoPages(browseIndex.value.pages);
  restoreScrollPosition(scrollY);
}

function patchDeckFromMutation(result) {
  if (!result?.card || !browseIndex.value?.pages) {
    return;
  }
  const deckKey = String(result.deckId || deckId.value);
  const page = browseIndex.value.pages[deckKey];
  if (!page?.cards) {
    return;
  }

  const matchesCard = (card) =>
    card.setCode === result.card.setCode
    && String(card.collectorNumber) === String(result.card.collectorNumber)
    && cardFinish(card) === cardFinish(result.card)
    && (!result.section || card.section === result.section);

  let cards = page.cards;
  if (result.removed || result.qty === 0) {
    cards = cards.filter((card) => !matchesCard(card));
  } else {
    const index = cards.findIndex(matchesCard);
    if (index >= 0) {
      cards = cards.map((card, cardIndex) => (
        cardIndex === index
          ? {
              ...card,
              qty: result.qty,
              ownedQty: result.ownedQty ?? card.ownedQty,
            }
          : card
      ));
    }
  }

  const deckSize = cards.reduce((sum, card) => sum + (Number(card.qty) || 0), 0);
  const ownedQty = cards.reduce((sum, card) => sum + (Number(card.ownedQty) || 0), 0);
  applyDeckPageStats(deckKey, {
    ...page,
    cards,
    deckSize,
    ownedQty,
    missingQty: Math.max(deckSize - ownedQty, 0),
    ownedCoverage: deckSize ? Math.round((ownedQty / deckSize) * 1000) / 10 : page.ownedCoverage,
  });
}

async function refreshDeckPage(deckKey = deckId.value) {
  if (!deckKey || !browseIndex.value) {
    return;
  }
  try {
    const payload = await api.getDeckBrowse(deckKey);
    applyDeckPageStats(deckKey, payload.stats);
  } catch {
    // Keep optimistic/local state if the silent refresh fails.
  }
}

async function onDeckCardAdded() {
  await refreshDeckPage();
}

function onDeckCardRemoved(result) {
  patchDeckFromMutation(result);
  void refreshDeckPage(result?.deckId);
}

function onDeckCardChanged(result) {
  patchDeckFromMutation(result);
  void refreshDeckPage(result?.deckId);
}

async function onDeckRenamed(updatedDeck) {
  if (updatedDeck && browseIndex.value?.decks) {
    browseIndex.value = {
      ...browseIndex.value,
      decks: browseIndex.value.decks.map((deck) =>
        String(deck.id) === String(updatedDeck.id) ? { ...deck, ...updatedDeck } : deck,
      ),
    };
  }
}

async function refreshUnpricedMetadata() {
  if (!deckId.value || refreshingUnpricedMetadata.value) {
    return;
  }
  unpricedMetadataMessage.value = "";
  unpricedMetadataError.value = "";
  refreshingUnpricedMetadata.value = true;
  try {
    const result = await api.refreshDeckUnpricedMetadata(deckId.value);
    clearClientCache();
    unpricedMetadataMessage.value = result.message || "Set metadata refreshed.";
    await Promise.all([loadBrowseIndex(), refreshDeckPage()]);
    await ensureActiveDeckCardsLoaded({ force: true });
  } catch (error) {
    unpricedMetadataError.value = error?.message || "Could not refresh set metadata.";
  } finally {
    refreshingUnpricedMetadata.value = false;
  }
}

watch(deckId, () => {
  unpricedMetadataMessage.value = "";
  unpricedMetadataError.value = "";
});

function isOnDeckDetailRoute() {
  return route.name === "deck-detail";
}

function goToDecksBrowser() {
  router.push({ name: "decks" });
}

function changeDeckCardsView(nextView) {
  if (
    nextView !== "table"
    && !["name", "type", "color", "value"].includes(deckCardSort.value)
  ) {
    deckCardSort.value = "name";
    deckCardSortDir.value = "asc";
  }
  setDeckCardsView(nextView);
}

function toggleDeckTableSort(field) {
  if (!field) {
    return;
  }
  if (deckCardSort.value === field) {
    deckCardSortDir.value = deckCardSortDir.value === "asc" ? "desc" : "asc";
    return;
  }
  deckCardSort.value = field;
  deckCardSortDir.value = ["value", "unitValue", "qty", "owned", "profit", "bought"].includes(field)
    ? "desc"
    : "asc";
}

watch(deckId, () => {
  deckSearchQuery.value = "";
  deckColorFilters.value = [];
  void ensureActiveDeckCardsLoaded();
});

watch(ownershipRevision, () => {
  mergeOwnershipPatchesIntoPages(browseIndex.value?.pages);
});

onMounted(async () => {
  await Promise.all([loadBrowseIndex(), fetchPricingSettings()]);
  await ensureActiveDeckCardsLoaded();
  hasMounted.value = true;
});

onActivated(async () => {
  if (!hasMounted.value) {
    return;
  }
  if (!browseIndex.value || !browseIndexCacheFresh()) {
    await loadBrowseIndex();
  }
  if (isOnDeckDetailRoute()) {
    await ensureActiveDeckCardsLoaded();
  }
});
</script>

<template>
  <div class="decks-page is-deck-detail" :class="{ 'is-table-browser': isTableBrowser }">
    <div v-if="loadingBrowse && !browseIndex" class="storage-empty">
      <LoadingIndicator label="Loading decks…" />
    </div>

    <template v-else-if="browseIndex">
      <div
        v-if="browseStats && activeBrowseDeck"
        class="deck-detail"
        :class="{ 'is-table-browser': isTableBrowser }"
      >
        <section
          class="table-panel deck-cards-panel"
          :class="{ 'is-table-browser': isTableBrowser }"
          :style="activeDeckIdentityStyle"
        >
          <div class="deck-cards-sticky">
            <div class="deck-cards-sticky-head">
              <div class="deck-rename-wrap deck-cards-sticky-title-wrap">
                <button
                  type="button"
                  class="deck-detail-back"
                  @click="goToDecksBrowser"
                >
                  ← All decks
                </button>
                <div v-if="stickyRenaming" class="deck-rename-title-row">
                  <input
                    ref="stickyRenameInputRef"
                    v-model="stickyRenameDraft"
                    class="deck-cards-sticky-title deck-rename-input"
                    type="text"
                    maxlength="120"
                    :disabled="stickyRenameSaving"
                    aria-label="Deck name"
                    @keydown.enter.prevent="saveStickyRename"
                    @keydown.esc.prevent="cancelStickyRename"
                    @blur="onStickyRenameBlur"
                  >
                </div>
                <div v-else class="deck-rename-title-row">
                  <h2 class="deck-cards-sticky-title" :title="activeDeckDisplayName">
                    {{ activeDeckDisplayName }}
                  </h2>
                  <button
                    type="button"
                    class="deck-rename-edit-button"
                    title="Rename deck"
                    aria-label="Rename deck"
                    @click="startStickyRename"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                      <path
                        fill="currentColor"
                        d="M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zm2.92 2.83H5v-.92l9.06-9.06.92.92L5.92 20.08zM20.71 7.04a1 1 0 0 0 0-1.41l-2.34-2.34a1 1 0 0 0-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z"
                      />
                    </svg>
                  </button>
                </div>
                <p v-if="stickyRenameError" class="deck-rename-error">{{ stickyRenameError }}</p>
              </div>
              <div class="deck-cards-sticky-actions">
                <div class="button-group deck-cards-view-group">
                <button
                  type="button"
                  class="filter-button"
                  :class="{ active: deckCardsView === 'overview' }"
                  @click="changeDeckCardsView('overview')"
                >
                  Overview
                </button>
                <button
                  type="button"
                  class="filter-button"
                  :class="{ active: deckCardsView === 'images' }"
                  @click="changeDeckCardsView('images')"
                >
                  Images
                </button>
                <button
                  type="button"
                  class="filter-button"
                  :class="{ active: deckCardsView === 'stacks' }"
                  @click="changeDeckCardsView('stacks')"
                >
                  Stacks
                </button>
                <button
                  type="button"
                  class="filter-button"
                  :class="{ active: deckCardsView === 'table' }"
                  @click="changeDeckCardsView('table')"
                >
                  Table
                </button>
              </div>
              <button
                type="button"
                class="btn btn-secondary btn-small deck-csv-import-trigger"
                @click="openCsvImport"
              >
                Quick import
              </button>
              <CollectionGalleryScaleControl
                v-if="showCardScaleControl"
                :model-value="activeDeckCardScale"
                :options="pricingSettings?.collectionCardScaleOptions ?? DECK_CARD_SCALE_OPTIONS"
                @update:model-value="setDeckCardScale"
              />
              </div>
            </div>

            <div
              v-if="deckCardsView !== 'overview'"
              class="deck-cards-toolbar-compact"
            >
              <label class="manager-filter deck-cards-search-filter">
                <span class="deck-cards-filter-label">Search</span>
                <input
                  v-model="deckSearchQuery"
                  type="search"
                  class="deck-cards-search-input"
                  placeholder="Card name, type, set…"
                  autocomplete="off"
                  spellcheck="false"
                >
              </label>

              <button
                v-if="activeTypeGroupKeys.length"
                type="button"
                class="filter-button deck-cards-type-collapse-all"
                @click="anyDeckTypeCollapsed ? expandAllDeckTypes() : collapseAllDeckTypes()"
              >
                {{ anyDeckTypeCollapsed ? "Expand all" : "Collapse all" }}
              </button>

              <div class="deck-cards-filter-group-compact">
                <span class="deck-cards-filter-label">Color</span>
                <div class="button-group deck-cards-filter-group deck-color-filter-group">
                  <button
                    v-for="color in DECK_COLOR_ORDER"
                    :key="color"
                    type="button"
                    class="filter-button deck-color-filter"
                    :class="{ active: deckColorFilters.includes(color) }"
                    :title="color === 'C' ? 'Colorless' : color"
                    @click="toggleColorFilter(color)"
                  >
                    <ManaSymbols :colors="color === 'C' ? [] : [color]" :size="18" />
                  </button>
                  <button
                    v-if="deckColorFilters.length"
                    type="button"
                    class="filter-button"
                    @click="clearColorFilters"
                  >
                    Clear
                  </button>
                </div>
              </div>

              <div class="deck-cards-filter-group-compact">
                <span class="deck-cards-filter-label">Ownership</span>
                <div class="button-group deck-cards-filter-group">
                  <button
                    type="button"
                    class="filter-button"
                    :class="{ active: deckOwnershipFilter === 'all' }"
                    @click="deckOwnershipFilter = 'all'"
                  >
                    All
                  </button>
                  <button
                    type="button"
                    class="filter-button"
                    :class="{ active: deckOwnershipFilter === 'missing' }"
                    @click="deckOwnershipFilter = 'missing'"
                  >
                    Missing
                  </button>
                  <button
                    type="button"
                    class="filter-button"
                    :class="{ active: deckOwnershipFilter === 'owned' }"
                    @click="deckOwnershipFilter = 'owned'"
                  >
                    Owned
                  </button>
                </div>
              </div>

              <div
                v-if="!isTableBrowser"
                class="deck-cards-filter-group-compact"
              >
                <span class="deck-cards-filter-label">Sort</span>
                <div class="button-group deck-cards-filter-group">
                  <button
                    type="button"
                    class="filter-button"
                    :class="{ active: deckCardSort === 'name' }"
                    @click="deckCardSort = 'name'; deckCardSortDir = 'asc'"
                  >
                    Name
                  </button>
                  <button
                    type="button"
                    class="filter-button"
                    :class="{ active: deckCardSort === 'type' }"
                    @click="deckCardSort = 'type'; deckCardSortDir = 'asc'"
                  >
                    Type
                  </button>
                  <button
                    type="button"
                    class="filter-button"
                    :class="{ active: deckCardSort === 'color' }"
                    @click="deckCardSort = 'color'; deckCardSortDir = 'asc'"
                  >
                    Color
                  </button>
                  <button
                    type="button"
                    class="filter-button"
                    :class="{ active: deckCardSort === 'value' }"
                    @click="deckCardSort = 'value'; deckCardSortDir = 'desc'"
                  >
                    Value
                  </button>
                </div>
              </div>
            </div>
          </div>

          <div
            class="deck-cards-layout"
            :class="{
              'has-commander': commanderCards.length && !['stacks', 'overview', 'table'].includes(deckCardsView),
              'is-stacks-view': deckCardsView === 'stacks',
              'is-overview-view': deckCardsView === 'overview',
              'is-table-browser': isTableBrowser,
            }"
          >
              <div v-if="showDeckCardsLoading" class="storage-empty deck-cards-loading">
                <LoadingIndicator label="Loading deck cards…" />
              </div>
              <template v-else>
              <DeckCommanderPane
                v-if="!['stacks', 'overview', 'table'].includes(deckCardsView)"
                :cards="commanderCards"
                :default-deck-id="deckId"
                :show-deck-remove="true"
                :deck-name="activeBrowseDeck?.label || activeBrowseDeck?.name || ''"
                @deck-removed="onDeckCardRemoved"
                @deck-changed="onDeckCardChanged"
                @deck-swap="openSwapModal"
              />

              <div class="deck-cards-main-pane" :style="deckCardScaleStyle">
                <p
                  v-if="isFilterEmpty && !isTableBrowser"
                  class="storage-empty deck-cards-filter-empty"
                >
                  No other cards match the current filters.
                </p>

                <DeckCardGrid
                  v-else-if="deckCardsView === 'images'"
                  :groups="groupedBrowseCards"
                  :default-deck-id="deckId"
                  :show-deck-remove="true"
                  :deck-name="activeBrowseDeck?.label || activeBrowseDeck?.name || ''"
                  :color-identity="deckColorIdentity"
                  :is-type-expanded="isDeckTypeExpanded"
                  @toggle-type="toggleDeckTypeCollapsed"
                  @deck-added="onDeckCardAdded"
                  @deck-removed="onDeckCardRemoved"
                  @deck-changed="onDeckCardChanged"
                  @deck-swap="openSwapModal"
                />

                <DeckOverview
                  v-else-if="deckCardsView === 'overview'"
                  :cards="browseStats?.cards || []"
                  :stats="browseStats"
                  :deck-id="deckId"
                  :refresh-key="powerRefreshKey"
                  :refreshing-unpriced="refreshingUnpricedMetadata"
                  :unpriced-message="unpricedMetadataMessage"
                  :unpriced-error="unpricedMetadataError"
                  @refresh-unpriced="refreshUnpricedMetadata"
                />

                <DeckCardStacks
                  v-else-if="deckCardsView === 'stacks'"
                  :groups="groupedStackCards"
                  :default-deck-id="deckId"
                  :show-deck-remove="true"
                  :deck-name="activeBrowseDeck?.label || activeBrowseDeck?.name || ''"
                  :color-identity="deckColorIdentity"
                  :is-type-expanded="isDeckTypeExpanded"
                  @toggle-type="toggleDeckTypeCollapsed"
                  @deck-added="onDeckCardAdded"
                  @deck-removed="onDeckCardRemoved"
                  @deck-changed="onDeckCardChanged"
                />

                <DeckCardsTable
                  v-else-if="deckCardsView === 'table'"
                  :groups="groupedTableCards"
                  :deck-id="deckId"
                  :deck-name="activeBrowseDeck?.label || activeBrowseDeck?.name || ''"
                  :is-empty="!(browseStats?.cards || []).length"
                  :is-type-expanded="isDeckTypeExpanded"
                  :sort-field="deckCardSort"
                  :sort-dir="deckCardSortDir"
                  @toggle-type="toggleDeckTypeCollapsed"
                  @toggle-sort="toggleDeckTableSort"
                  @add-empty="openEmptyDeckAdd"
                  @add-type="openTableTypeAdd"
                  @swap="openSwapModal"
                  @changed="onDeckCardChanged"
                  @removed="onDeckCardRemoved"
                />
              </div>
              </template>
            </div>
        </section>
      </div>
    </template>

    <DeckSwapCardModal
      v-if="deckId"
      :open="storagePickModal.open"
      :mode="storagePickModal.mode"
      :deck-id="deckId"
      :deck-name="activeBrowseDeck?.label || activeBrowseDeck?.name || ''"
      :card="storagePickModal.card"
      :section="storagePickModal.section"
      :card-type="storagePickModal.cardType"
      :type-label="storagePickModal.typeLabel"
      :color-identity="deckColorIdentity"
      @close="closeStoragePickModal"
      @added="onDeckCardAdded"
      @swapped="onDeckCardSwapped"
    />

    <DeckCsvImportModal
      v-if="deckId"
      :open="csvImportOpen"
      :deck-id="deckId"
      :deck-name="activeBrowseDeck?.label || activeBrowseDeck?.name || ''"
      :deck-cards="browseStats?.cards || []"
      @close="closeCsvImport"
      @applied="onDeckCardAdded"
    />

    <div v-else-if="browseIndex && deckId && !activeBrowseDeck" class="storage-empty">
      <p>Deck not found.</p>
      <button type="button" class="btn btn-secondary" @click="goToDecksBrowser">
        Back to decks
      </button>
    </div>
  </div>
</template>
