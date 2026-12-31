<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, clearClientCache, collectionStatsPath, ignoreAborted, peekCachedGet } from "../api";
import { formatPriceSyncRunningMessage, PRICE_SYNC_POLL_MS, recordCompletedPriceSync } from "../composables/startupPriceSync";
import LoadingIndicator from "../components/LoadingIndicator.vue";
import CollectionAllFilters from "../components/CollectionAllFilters.vue";
import CollectionAllToolbar from "../components/CollectionAllToolbar.vue";
import CollectionMobileFilterSheet from "../components/CollectionMobileFilterSheet.vue";
import VirtualizedCollectionCardGrid from "../components/VirtualizedCollectionCardGrid.vue";
import { groupCatalogCards } from "../utils/catalogGroups";
import GalleryLoadingOverlay from "../components/GalleryLoadingOverlay.vue";
import SetPicker from "../components/SetPicker.vue";
import FilterSidebar from "../components/FilterSidebar.vue";
import ManagerSetTable from "../components/ManagerSetTable.vue";
import ManagerCardStorageModal from "../components/ManagerCardStorageModal.vue";
import ArtStyleRulesPanel from "../components/ArtStyleRulesPanel.vue";
import CollectionStatsPanel from "../components/CollectionStatsPanel.vue";
import "../styles/stats.css";
import { useCollectionBulkSelect } from "../composables/useCollectionBulkSelect";
import { useManagerSetTable } from "../composables/useManagerSetTable";
import { fetchCardCopyState } from "../composables/cardContextMenu";
import { fetchPricingSettings, savePricingSettings, usePricingSettings } from "../composables/pricingSettings";
import { useCatalogChrome } from "../composables/useCatalogChrome";
import { applyGalleryDisplayToCards } from "../utils/priceStrategies";
import { useAsyncLoad } from "../composables/useAsyncLoad";
import { defaultAllCardsSortDir, getStoredAllCardsSort, getStoredCatalogGalleryRollup, getStoredColorFilterMode, storeAllCardsSort, storeCatalogGalleryRollup, storeColorFilterMode, storeFoilFilter } from "../utils/filterStorage";
import ArtStylePicker from "../components/ArtStylePicker.vue";
import { hasSelectableArtStyles } from "../utils/format";
import { cardDisplayName, cardFinish, cardRouteQuery } from "../utils/finishes";
import { parseOptionalNumber } from "../utils/collectionFilters";
import { detectActiveLens, lensDefinition } from "../utils/collectionLenses";
import {
  allCardsFiltersFromRoute,
  allCardsRouteQuery,
  collectionScopeFromRoute,
  collectionScopeToQuery,
  collectionViewModeFromRoute,
  shouldOpenManagerArtStyleEditor,
} from "../utils/setScope";
import {
  applySetCountPatchesToSets,
  mergeOwnershipPatchesIntoCards,
  ownershipRevision,
  reconcileOwnershipPatches,
  reconcileSetCountPatches,
  setCountPatches,
} from "../composables/cardContextMenu";

const route = useRoute();
const router = useRouter();

const meta = ref(null);
const appMeta = ref(null);
const cardsPayload = ref(null);
const accumulatedCards = ref([]);
const scopeStatsData = ref(null);
const allCardsTotalMatches = ref(0);
const allCardsLoadedPages = ref(0);
const loadingMoreCards = ref(false);
let allCardsRequestToken = 0;
const viewType = ref("all");
const setCode = ref("All");
const familyScope = ref(false);
const artStyle = ref("");
const ownedFilter = ref("owned");
const foilFilter = ref("all");
const typeFilter = ref("all");
const colorFilters = ref([]);
const colorMode = ref(getStoredColorFilterMode());
const storageFilters = ref([]);
const searchQuery = ref("");
const rarityFilter = ref("all");
const cmcMin = ref("");
const cmcMax = ref("");
const priceMin = ref("");
const priceMax = ref("");
const powerMin = ref("");
const toughnessMin = ref("");
const activeLens = ref("");
const mobileFiltersOpen = ref(false);
const virtualGridRef = ref(null);
const allCardsSort = ref("value");
const allCardsSortDir = ref("desc");
const catalogGalleryRollup = ref(getStoredCatalogGalleryRollup());
const { catalogChromeExpanded } = useCatalogChrome();
const { pageSize, collectionCardScale, collectionPriceTileTint, settings: pricingSettings } = usePricingSettings();
const syncStatus = ref(null);
const syncMessage = ref("");
const syncRunning = ref(false);
let pollTimer = null;
const { loading: loadingCards, run: runCardsLoad } = useAsyncLoad();
const { loading: loadingStats, run: runStatsLoad } = useAsyncLoad();
const statsPayload = ref(null);
const routeSyncReady = ref(false);
const applyingRouteQuery = ref(false);
const routeQuerySyncInFlight = ref(false);
const collectionHydrated = ref(false);
const collectionViewMode = ref("gallery");
const artStyleRulesOpen = ref(false);
const priceIssuesOnly = ref(false);
let suppressPageRouteRead = false;
let searchDebounceTimer = null;
let tableSearchDebounceTimer = null;

const {
  bulkSelectMode,
  selectedKeys,
  bulkBusy,
  focusedIndex,
  toggleBulkMode,
  toggleCardSelection,
  clearSelection,
  selectedCardsFrom,
} = useCollectionBulkSelect();

const sets = computed(() => meta.value?.sets || []);
const patchedSets = computed(() => {
  ownershipRevision.value;
  setCountPatches.value;
  return applySetCountPatchesToSets(sets.value);
});
const selectableSets = computed(() => {
  if (!isAllView.value) {
    return patchedSets.value;
  }
  return patchedSets.value.filter((set) => !isAllSetsCode(set.setCode));
});
const artStyles = computed(() => cardsPayload.value?.artStyles || []);
const tableModeAvailable = computed(
  () => isAllView.value && !isAllSetsView.value && !familyScope.value,
);
const statsModeAvailable = computed(
  () => isAllView.value && !isAllSetsView.value,
);
const isTableView = computed(() =>
  tableModeAvailable.value && collectionViewMode.value === "table",
);
const isStatsView = computed(() =>
  statsModeAvailable.value && collectionViewMode.value === "stats",
);

const managerTable = useManagerSetTable(() => ({
  setCode: isTableView.value ? setCode.value : "",
  artStyle: artStyle.value,
  search: searchQuery.value.trim(),
  foilFilter: foilFilter.value,
  priceIssuesOnly: priceIssuesOnly.value,
  storageFilters: storageFilters.value,
  ownedFilter: ownedFilter.value,
  pageSize: pageSize.value,
  sort: allCardsSort.value,
  sortDir: allCardsSortDir.value,
  priceStrategy: "trend",
}));

const storageModalOpen = ref(false);
const storageModalCard = ref(null);
const storageModalFinish = ref(0);

const displayArtStyles = computed(() => {
  if (isTableView.value && managerTable.artStyles.value.length) {
    return managerTable.artStyles.value;
  }
  if (isStatsView.value && statsPayload.value?.artStyles?.length) {
    return statsPayload.value.artStyles;
  }
  return artStyles.value;
});
const showArtStylePicker = computed(() => hasSelectableArtStyles(displayArtStyles.value));
/** Server-side query params for the paginated `/reports/cards?report=all` endpoint. */
function allCardsFilterParams() {
  return {
    setCode: setCode.value,
    family: familyScope.value,
    artStyle: isAllSetsView.value || familyScope.value ? "" : artStyle.value,
    ownedFilter: ownedFilter.value,
    foilFilter: foilFilter.value,
    typeFilter: typeFilter.value,
    colorFilters: colorFilters.value,
    colorMode: colorMode.value,
    storageFilters: storageFilters.value,
    search: searchQuery.value.trim(),
    rarityFilter: rarityFilter.value,
    cmcMin: parseOptionalNumber(cmcMin.value),
    cmcMax: parseOptionalNumber(cmcMax.value),
    priceMin: parseOptionalNumber(priceMin.value),
    priceMax: parseOptionalNumber(priceMax.value),
    powerMin: parseOptionalNumber(powerMin.value),
    toughnessMin: parseOptionalNumber(toughnessMin.value),
    sort: allCardsSort.value,
    sortDir: allCardsSortDir.value,
  };
}
const cards = computed(() => {
  if (isAllView.value) {
    ownershipRevision.value;
    // Filtering/sorting/pagination already happened server-side; relabel
    // currentValue to the gallery display high for totals/tooltips.
    return applyGalleryDisplayToCards(accumulatedCards.value);
  }
  return cardsPayload.value?.cards || [];
});
const scopeStats = computed(() => (isAllView.value ? scopeStatsData.value : null));
const allCardsHasMore = computed(() => {
  if (!isAllView.value) {
    return false;
  }
  const totalPages = cardsPayload.value?.totalPages ?? 1;
  return allCardsLoadedPages.value < totalPages;
});
const resolvedActiveLens = computed(() => detectActiveLens({
  lensId: activeLens.value,
  ownedFilter: ownedFilter.value,
  foilFilter: foilFilter.value,
  sort: allCardsSort.value,
  sortDir: allCardsSortDir.value,
  typeFilter: typeFilter.value,
  colorFilters: colorFilters.value,
  searchQuery: searchQuery.value,
  rarityFilter: rarityFilter.value,
  cmcMin: parseOptionalNumber(cmcMin.value),
  cmcMax: parseOptionalNumber(cmcMax.value),
  priceMin: parseOptionalNumber(priceMin.value),
  priceMax: parseOptionalNumber(priceMax.value),
  powerMin: parseOptionalNumber(powerMin.value),
  toughnessMin: parseOptionalNumber(toughnessMin.value),
}));
const hasAllCardsQuickFilters = computed(() => Boolean(
  searchQuery.value.trim()
  || resolvedActiveLens.value
  || typeFilter.value !== "all"
  || colorFilters.value.length
  || storageFilters.value.length
  || rarityFilter.value !== "all"
  || cmcMin.value.trim()
  || cmcMax.value.trim()
  || priceMin.value.trim()
  || priceMax.value.trim()
  || powerMin.value.trim()
  || toughnessMin.value.trim()
  || ownedFilter.value !== "owned"
  || foilFilter.value !== "all",
));
const strategyCards = computed(() => {
  if (isAllView.value) {
    return cards.value;
  }
  return applyGalleryDisplayToCards(cards.value);
});
const isAllView = computed(() => viewType.value === "all");
const isAllSetsView = computed(() => isAllSetsCode(setCode.value));
const selectedSet = computed(() => {
  const code = String(setCode.value || "").toUpperCase();
  return sets.value.find((set) => String(set.setCode || "").toUpperCase() === code) || null;
});
const showSetPriceSync = computed(
  () => isAllView.value && !isAllSetsView.value && Boolean(selectedSet.value) && !selectedSet.value.favorite,
);

function isAllSetsCode(code) {
  return !code || String(code).toLowerCase() === "all";
}

function invalidateAllViewScope() {
  // Pagination/filtering state now lives entirely on the server; loadCards()
  // always fetches a fresh page 1 and replaces accumulatedCards atomically, so
  // there's no local scope cache left to invalidate here. Kept as a no-op so
  // existing call sites (which always follow up with loadCards()) still work.
}

function defaultSetCode() {
  const favorite = sets.value.find((set) => !isAllSetsCode(set.setCode));
  if (meta.value?.defaultSet && !isAllSetsCode(meta.value.defaultSet)) {
    return meta.value.defaultSet;
  }
  return favorite?.setCode || "LTR";
}

function applyScopeFromRoute() {
  const fromRoute = collectionScopeFromRoute(route);
  if (isAllView.value) {
    if (!isAllSetsCode(fromRoute.setCode)) {
      setCode.value = fromRoute.setCode;
    } else if (isAllSetsCode(setCode.value)) {
      setCode.value = defaultSetCode();
    }
  } else if (!isAllSetsCode(fromRoute.setCode)) {
    setCode.value = fromRoute.setCode;
  } else {
    setCode.value = "All";
  }
  familyScope.value = Boolean(fromRoute.family) && !isAllSetsCode(setCode.value);
  artStyle.value = isAllSetsCode(setCode.value) || familyScope.value
    ? ""
    : fromRoute.artStyle;
}

function applyServerFiltersFromRoute() {
  if (!isAllView.value) {
    return;
  }
  const filters = allCardsFiltersFromRoute(route);
  ownedFilter.value = filters.ownedFilter;
  foilFilter.value = filters.foilFilter;
  typeFilter.value = filters.typeFilter;
  colorFilters.value = [...filters.colorFilters];
  colorMode.value = filters.colorMode || getStoredColorFilterMode();
  storageFilters.value = [...filters.storageFilters];
  searchQuery.value = filters.searchQuery;
  rarityFilter.value = filters.rarityFilter;
  cmcMin.value = filters.cmcMin != null ? String(filters.cmcMin) : "";
  cmcMax.value = filters.cmcMax != null ? String(filters.cmcMax) : "";
  priceMin.value = filters.priceMin != null ? String(filters.priceMin) : "";
  priceMax.value = filters.priceMax != null ? String(filters.priceMax) : "";
  powerMin.value = filters.powerMin != null ? String(filters.powerMin) : "";
  toughnessMin.value = filters.toughnessMin != null ? String(filters.toughnessMin) : "";
  activeLens.value = filters.lens;
}

function applyClientQueryFromRoute() {
  if (!isAllView.value) {
    return;
  }
  const filters = allCardsFiltersFromRoute(route);
  applyingRouteQuery.value = true;
  try {
    allCardsSort.value = filters.sort;
    allCardsSortDir.value = filters.sortDir;
    collectionViewMode.value = filters.viewMode;
    if (filters.openArtStyleEditor) {
      artStyleRulesOpen.value = true;
    }
  } finally {
    applyingRouteQuery.value = false;
  }
}

function hydrateCollectionFromRoute() {
  applyingRouteQuery.value = true;
  try {
    applyScopeFromRoute();
    if (isAllView.value) {
      applyAllCardsFiltersFromRoute();
      applyStoredAllCardsSortIfNeeded();
    }
  } finally {
    applyingRouteQuery.value = false;
  }
}

function applyAllCardsFiltersFromRoute() {
  applyServerFiltersFromRoute();
  applyClientQueryFromRoute();
}

function applyStoredAllCardsSortIfNeeded() {
  if (!isAllView.value || route.query?.sort) {
    return;
  }
  const stored = getStoredAllCardsSort();
  allCardsSort.value = stored.sort;
  allCardsSortDir.value = stored.dir;
}

function routeQueriesMatch(nextQuery) {
  const current = route.query;
  const keys = new Set([...Object.keys(current), ...Object.keys(nextQuery)]);
  for (const key of keys) {
    const left = current[key];
    const right = nextQuery[key];
    if (left == null && right == null) {
      continue;
    }
    if (String(left ?? "") !== String(right ?? "")) {
      return false;
    }
  }
  return true;
}

// Sorting/pagination already happened server-side (see loadCards()/loadMoreAllCards()),
// so this is just the currently-accumulated, strategy-priced card list.
const sortedAllCards = computed(() => (isAllView.value ? strategyCards.value : []));
const catalogGroups = computed(() => {
  if (!isAllView.value || !catalogGalleryRollup.value) {
    return [];
  }
  return groupCatalogCards(sortedAllCards.value, allCardsSort.value, allCardsSortDir.value);
});

const lastPriceUpdate = computed(
  () => syncStatus.value?.lastPriceUpdate || appMeta.value?.lastPriceUpdate || null,
);
const showSyncTile = computed(() => {
  if (syncRunning.value) {
    return true;
  }
  if (syncStatus.value?.status === "failed") {
    return true;
  }
  return false;
});
const showSyncHint = computed(() => {
  if (showSyncTile.value) {
    return false;
  }
  if (syncStatus.value?.pricesOutdated != null) {
    return syncStatus.value.pricesOutdated;
  }
  if (appMeta.value?.pricesOutdated != null) {
    return appMeta.value.pricesOutdated;
  }
  return !lastPriceUpdate.value || lastPriceUpdate.value === "Unknown";
});

async function loadMeta() {
  const next = await ignoreAborted(api.getReportsMeta());
  if (!next) {
    return;
  }
  meta.value = next;
  reconcileSetCountPatches();
}

async function onSetsChanged(event) {
  if (event?.sets) {
    if (meta.value) {
      meta.value = { ...meta.value, sets: event.sets };
    } else {
      meta.value = { sets: event.sets };
    }
    reconcileSetCountPatches();
  } else {
    clearClientCache();
    await loadMeta();
  }
  if (event?.catalogReloaded) {
    clearClientCache();
    invalidateAllViewScope();
    if (isAllView.value || event.setCode === setCode.value) {
      if (isStatsView.value) {
        await loadCollectionStats();
      } else {
        await loadCards();
      }
      if (isTableView.value) {
        await reloadManagerTable();
      }
    }
    return;
  }
  if (isAllView.value) {
    await loadCards();
    if (isTableView.value) {
      await reloadManagerTable();
    }
  }
}

function tableSortNeedsFullSet() {
  return !(allCardsSort.value === "number" && allCardsSortDir.value === "asc");
}

async function ensureManagerTableSortScope() {
  if (!isTableView.value || !tableSortNeedsFullSet()) {
    return;
  }
  await managerTable.loadAllPages();
}

async function reloadManagerTable() {
  if (!isTableView.value) {
    managerTable.resetTableState();
    return;
  }
  await managerTable.loadCards();
  await ensureManagerTableSortScope();
}

function collectionStatsParams() {
  const filters = allCardsFilterParams();
  return {
    setCode: filters.setCode,
    family: filters.family,
    artStyle: filters.artStyle,
    ownedFilter: filters.ownedFilter,
    foilFilter: filters.foilFilter,
    typeFilter: filters.typeFilter,
    colorFilters: filters.colorFilters,
    colorMode: filters.colorMode,
    storageFilters: filters.storageFilters,
    search: filters.search,
    rarityFilter: filters.rarityFilter,
    cmcMin: filters.cmcMin,
    cmcMax: filters.cmcMax,
    priceMin: filters.priceMin,
    priceMax: filters.priceMax,
    powerMin: filters.powerMin,
    toughnessMin: filters.toughnessMin,
  };
}

async function loadCollectionStats() {
  if (!isStatsView.value) {
    return;
  }
  const params = collectionStatsParams();
  const cached = peekCachedGet(collectionStatsPath(params));
  if (cached) {
    statsPayload.value = cached;
    return;
  }
  await runStatsLoad(async () => {
    statsPayload.value = await api.getCollectionStats(params);
  });
}

function setCollectionViewMode(mode) {
  if (mode === "table" && !tableModeAvailable.value) {
    return;
  }
  if (mode === "stats" && !statsModeAvailable.value) {
    return;
  }
  if (collectionViewMode.value === mode) {
    return;
  }
  collectionViewMode.value = mode;
  if (bulkSelectMode.value) {
    toggleBulkMode();
  }
  pushCollectionRoute();
  if (mode === "table") {
    reloadManagerTable();
  } else if (mode === "stats") {
    loadCollectionStats();
  }
}

function onStatsSelectSet(code) {
  if (!code || String(code).toLowerCase() === "all") {
    return;
  }
  familyScope.value = false;
  setCode.value = code;
}

function toggleArtStyleEditor() {
  artStyleRulesOpen.value = !artStyleRulesOpen.value;
  if (artStyleRulesOpen.value) {
    mobileFiltersOpen.value = false;
  }
}

function setPriceIssuesOnly(value) {
  if (priceIssuesOnly.value === value) {
    return;
  }
  priceIssuesOnly.value = value;
  if (isTableView.value) {
    reloadManagerTable();
  }
}

async function onArtStyleRulesSaved(result) {
  clearClientCache();
  if (result?.artStyles) {
    managerTable.updateArtStyles(result.artStyles);
    if (cardsPayload.value) {
      cardsPayload.value = {
        ...cardsPayload.value,
        artStyles: result.artStyles,
      };
    }
  }
  artStyle.value = "";
  invalidateAllViewScope();
  await loadCards();
  if (isTableView.value) {
    await reloadManagerTable();
  }
}

async function onTableSetCopyCount(card, finish, value) {
  try {
    await managerTable.setCopyCount(setCode.value, card, finish, value);
    mergeOwnershipPatchesIntoCards(accumulatedCards.value);
    reconcileOwnershipPatches(accumulatedCards.value);
  } catch (error) {
    window.alert(error.message || "Failed to update copy count.");
  }
}

async function onTableUpdateSingleStorage(card, finish, locationSlug) {
  try {
    await managerTable.updateSingleStorage(setCode.value, card, finish, locationSlug);
    mergeOwnershipPatchesIntoCards(accumulatedCards.value);
    reconcileOwnershipPatches(accumulatedCards.value);
  } catch (error) {
    window.alert(error.message || "Failed to update storage.");
  }
}

function onTableOpenStorageModal(card, finish) {
  storageModalCard.value = card;
  storageModalFinish.value = finish;
  storageModalOpen.value = true;
}

async function onTableStorageModalSaved() {
  if (!storageModalCard.value) {
    return;
  }
  try {
    const finishCard = {
      ...storageModalCard.value,
      finish: storageModalFinish.value,
      foil: storageModalFinish.value,
    };
    const payload = await fetchCardCopyState(finishCard);
    if (payload?.state) {
      await managerTable.applyStorageModalState(
        storageModalCard.value,
        storageModalFinish.value,
        payload.state,
      );
    }
    mergeOwnershipPatchesIntoCards(accumulatedCards.value);
    reconcileOwnershipPatches(accumulatedCards.value);
  } catch (error) {
    window.alert(error.message || "Failed to refresh storage.");
  }
}

function onTableStorageModalClose() {
  storageModalOpen.value = false;
  storageModalCard.value = null;
}

async function onTableAssignStorage(locationSlug) {
  await managerTable.assignSelectedToStorage(locationSlug);
}

async function onTableSelectAll(checked) {
  if (checked) {
    await managerTable.selectAllRows();
    return;
  }
  managerTable.clearRowSelection();
}

async function onTableSelectOwned() {
  await managerTable.selectOwnedRows();
}

async function loadAppMeta() {
  const next = await ignoreAborted(api.getAppMeta());
  if (!next) {
    return;
  }
  appMeta.value = next;
}

async function loadCards() {
  if (!isAllView.value) {
    return;
  }
  const token = ++allCardsRequestToken;
  await runCardsLoad(async (isCurrent) => {
    const payload = await ignoreAborted(api.getReportCards({
      report: "all",
      ...allCardsFilterParams(),
      page: 1,
      pageSize: pageSize.value,
    }));
    if (!payload || !isCurrent() || token !== allCardsRequestToken) {
      return;
    }
    cardsPayload.value = payload;
    accumulatedCards.value = payload.cards || [];
    scopeStatsData.value = payload.scopeStats || null;
    allCardsTotalMatches.value = payload.totalMatches ?? 0;
    allCardsLoadedPages.value = payload.page ?? 1;
    mergeOwnershipPatchesIntoCards(accumulatedCards.value);
    reconcileOwnershipPatches(accumulatedCards.value);
  });
}

async function loadMoreAllCards() {
  if (!isAllView.value || isTableView.value || loadingCards.value || loadingMoreCards.value) {
    return;
  }
  if (!allCardsHasMore.value) {
    return;
  }
  const token = allCardsRequestToken;
  const nextPage = allCardsLoadedPages.value + 1;
  loadingMoreCards.value = true;
  try {
    const payload = await ignoreAborted(api.getReportCards({
      report: "all",
      ...allCardsFilterParams(),
      page: nextPage,
      pageSize: pageSize.value,
    }));
    if (!payload || token !== allCardsRequestToken) {
      return;
    }
    const incoming = payload.cards || [];
    if (!incoming.length) {
      allCardsLoadedPages.value = payload.page ?? nextPage;
      return;
    }
    // Guard against overlapping pages / duplicate appends from rapid scroll.
    const seen = new Set(
      accumulatedCards.value.map(
        (card) => `${card.setCode}|${card.collectorNumber}|${card.finish ?? card.foil ?? 0}`,
      ),
    );
    const unique = incoming.filter((card) => {
      const key = `${card.setCode}|${card.collectorNumber}|${card.finish ?? card.foil ?? 0}`;
      if (seen.has(key)) {
        return false;
      }
      seen.add(key);
      return true;
    });
    if (unique.length) {
      accumulatedCards.value = [...accumulatedCards.value, ...unique];
    }
    cardsPayload.value = payload;
    allCardsTotalMatches.value = payload.totalMatches ?? allCardsTotalMatches.value;
    allCardsLoadedPages.value = payload.page ?? nextPage;
    mergeOwnershipPatchesIntoCards(accumulatedCards.value);
    reconcileOwnershipPatches(accumulatedCards.value);
  } finally {
    loadingMoreCards.value = false;
  }
}

async function refreshSyncStatus() {
  const status = await ignoreAborted(api.getPriceSyncStatus());
  if (!status) {
    return;
  }
  const wasRunning = syncRunning.value;
  syncStatus.value = status;
  syncRunning.value = syncStatus.value.status === "running";
  if (syncStatus.value.lastPriceUpdate) {
    appMeta.value = {
      ...(appMeta.value || {}),
      lastPriceUpdate: syncStatus.value.lastPriceUpdate,
    };
  }
  if (syncStatus.value.status === "completed") {
    if (wasRunning || pollTimer) {
      recordCompletedPriceSync(syncStatus.value);
    }
    syncMessage.value = syncStatus.value.message || "Price sync completed.";
  } else if (syncStatus.value.status === "failed") {
    syncMessage.value = syncStatus.value.error || syncStatus.value.message || "Price sync failed.";
  } else if (syncStatus.value.status === "running") {
    syncMessage.value = formatPriceSyncRunningMessage(
      syncStatus.value,
      "Updating Cardmarket prices…",
    );
  } else {
    syncMessage.value = "";
  }
}

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

function startPolling() {
  stopPolling();
  pollTimer = setInterval(async () => {
    await refreshSyncStatus();
    if (syncStatus.value?.status !== "running") {
      stopPolling();
      if (syncStatus.value?.status === "completed") {
        clearClientCache();
        invalidateAllViewScope();
        await loadMeta();
        await loadCards();
      }
    }
  }, PRICE_SYNC_POLL_MS);
}

async function triggerPriceSync(setCodeToSync = "") {
  syncMessage.value = "Starting price sync…";
  try {
    await api.triggerPriceSync(setCodeToSync ? { setCode: setCodeToSync } : {});
    syncRunning.value = true;
    await refreshSyncStatus();
    startPolling();
  } catch (error) {
    syncMessage.value = error.message || "Could not start price sync.";
    syncRunning.value = false;
  }
}

function triggerSelectedSetPriceSync() {
  if (!setCode.value || isAllSetsCode(setCode.value)) {
    return;
  }
  return triggerPriceSync(setCode.value);
}

function allCardsArtStyleLink(card) {
  if (!card.artStyle) {
    return null;
  }
  return {
    path: "/collection/all",
    query: allCardsRouteQuery({
      setCode: card.setCode,
      artStyle: card.artStyle,
      ownedFilter: ownedFilter.value,
      foilFilter: foilFilter.value,
      typeFilter: typeFilter.value,
      colorFilters: colorFilters.value,
      colorMode: colorMode.value,
      storageFilters: storageFilters.value,
      sort: allCardsSort.value,
      sortDir: allCardsSortDir.value,
      page: 1,
      searchQuery: searchQuery.value,
      rarityFilter: rarityFilter.value,
      cmcMin: parseOptionalNumber(cmcMin.value),
      cmcMax: parseOptionalNumber(cmcMax.value),
      priceMin: parseOptionalNumber(priceMin.value),
      priceMax: parseOptionalNumber(priceMax.value),
      powerMin: parseOptionalNumber(powerMin.value),
      toughnessMin: parseOptionalNumber(toughnessMin.value),
      lens: resolvedActiveLens.value,
    }),
  };
}

function syncViewFromRoute() {
  viewType.value = "all";
  applyAllCardsFiltersFromRoute();
  applyStoredAllCardsSortIfNeeded();
}

function buildCollectionQuery() {
  return allCardsRouteQuery({
    setCode: setCode.value,
    artStyle: familyScope.value ? "" : artStyle.value,
    family: familyScope.value,
    ownedFilter: ownedFilter.value,
    foilFilter: foilFilter.value,
    typeFilter: typeFilter.value,
    colorFilters: colorFilters.value,
    colorMode: colorMode.value,
    storageFilters: storageFilters.value,
    sort: allCardsSort.value,
    sortDir: allCardsSortDir.value,
    page: 1,
    searchQuery: searchQuery.value,
    rarityFilter: rarityFilter.value,
    cmcMin: parseOptionalNumber(cmcMin.value),
    cmcMax: parseOptionalNumber(cmcMax.value),
    priceMin: parseOptionalNumber(priceMin.value),
    priceMax: parseOptionalNumber(priceMax.value),
    powerMin: parseOptionalNumber(powerMin.value),
    toughnessMin: parseOptionalNumber(toughnessMin.value),
    lens: resolvedActiveLens.value,
    viewMode: collectionViewMode.value,
    editArtStyles: artStyleRulesOpen.value,
  });
}

function replaceRouteQuery(query) {
  if (routeQueriesMatch(query)) {
    return Promise.resolve();
  }
  routeQuerySyncInFlight.value = true;
  return router.replace({
    path: route.path,
    query,
  }).finally(() => {
    routeQuerySyncInFlight.value = false;
  });
}

function pushCollectionRoute() {
  if (!isAllView.value) {
    return replaceRouteQuery(
      collectionScopeToQuery(setCode.value, artStyle.value, familyScope.value),
    );
  }
  return replaceRouteQuery(buildCollectionQuery());
}

function resetAllCardsPage() {
  // Pagination is server-driven now; loadCards() atomically replaces
  // accumulatedCards once fresh results arrive. Kept as a no-op so existing
  // call sites (which always follow up with loadCards()) still read naturally.
}

async function setCollectionCardScale(scale) {
  await savePricingSettings({ collectionCardScale: Number(scale) });
}

async function setCollectionPriceTileTint(enabled) {
  await savePricingSettings({ collectionPriceTileTint: Boolean(enabled) });
}

function updateAllCardsSort(event) {
  allCardsSort.value = event.target.value;
  allCardsSortDir.value = defaultAllCardsSortDir(allCardsSort.value);
  storeAllCardsSort(allCardsSort.value, allCardsSortDir.value);
  pushCollectionRoute();
  if (!isTableView.value) {
    loadCards();
  }
}

function toggleAllCardsSortDir() {
  allCardsSortDir.value = allCardsSortDir.value === "asc" ? "desc" : "asc";
  storeAllCardsSort(allCardsSort.value, allCardsSortDir.value);
  pushCollectionRoute();
  if (!isTableView.value) {
    loadCards();
  }
}

function setCatalogGalleryRollup(enabled) {
  catalogGalleryRollup.value = Boolean(enabled);
  storeCatalogGalleryRollup(catalogGalleryRollup.value);
}

function onTableSort(field) {
  if (allCardsSort.value === field) {
    allCardsSortDir.value = allCardsSortDir.value === "asc" ? "desc" : "asc";
  } else {
    allCardsSort.value = field;
    allCardsSortDir.value = defaultAllCardsSortDir(field);
  }
  storeAllCardsSort(allCardsSort.value, allCardsSortDir.value);
  pushCollectionRoute();
  ensureManagerTableSortScope();
}

function setOwnedFilter(value) {
  if (ownedFilter.value === value) {
    return;
  }
  ownedFilter.value = value;
}

function setFoilFilter(value) {
  if (foilFilter.value === value) {
    return;
  }
  foilFilter.value = value;
  storeFoilFilter(value);
  if (isTableView.value) {
    reloadManagerTable();
  }
}

function setTypeFilter(value) {
  const next = value || "all";
  if (typeFilter.value === next) {
    return;
  }
  typeFilter.value = next;
}

function onTypeFilterChange(event) {
  setTypeFilter(event.target.value);
}

function toggleColorFilter(color) {
  if (colorFilters.value.includes(color)) {
    colorFilters.value = colorFilters.value.filter((item) => item !== color);
    return;
  }
  colorFilters.value = [...colorFilters.value, color];
}

function clearColorFilters() {
  colorFilters.value = [];
}

function setColorMode(mode) {
  const next = mode === "includes" ? "includes" : "exact";
  if (colorMode.value === next) {
    return;
  }
  colorMode.value = next;
  storeColorFilterMode(next);
}

function toggleStorageFilter(slug) {
  if (storageFilters.value.includes(slug)) {
    storageFilters.value = storageFilters.value.filter((item) => item !== slug);
    return;
  }
  storageFilters.value = [...storageFilters.value, slug];
}

function clearStorageFilters() {
  storageFilters.value = [];
}

function setStorageFilters(values) {
  storageFilters.value = Array.isArray(values) ? [...values] : [];
}

function setRarityFilter(value) {
  const next = value || "all";
  if (rarityFilter.value === next) {
    return;
  }
  rarityFilter.value = next;
  activeLens.value = "";
}

function updateDetailFilter(field, value) {
  const next = String(value ?? "");
  if (field === "cmcMin" && cmcMin.value === next) return;
  if (field === "cmcMax" && cmcMax.value === next) return;
  if (field === "priceMin" && priceMin.value === next) return;
  if (field === "priceMax" && priceMax.value === next) return;
  if (field === "powerMin" && powerMin.value === next) return;
  if (field === "toughnessMin" && toughnessMin.value === next) return;
  if (field === "cmcMin") cmcMin.value = next;
  if (field === "cmcMax") cmcMax.value = next;
  if (field === "priceMin") priceMin.value = next;
  if (field === "priceMax") priceMax.value = next;
  if (field === "powerMin") powerMin.value = next;
  if (field === "toughnessMin") toughnessMin.value = next;
  activeLens.value = "";
}

function onRarityFilterChange(event) {
  setRarityFilter(event.target.value);
}

function updateSearchQuery(value) {
  searchQuery.value = value;
  activeLens.value = "";
  focusedIndex.value = -1;
  if (searchDebounceTimer) {
    clearTimeout(searchDebounceTimer);
  }
  searchDebounceTimer = setTimeout(() => {
    if (routeSyncReady.value && !applyingRouteQuery.value && isAllView.value && !isTableView.value) {
      pushCollectionRoute();
      if (isStatsView.value) {
        loadCollectionStats();
      } else {
        loadCards();
      }
    }
  }, 250);
  if (tableSearchDebounceTimer) {
    clearTimeout(tableSearchDebounceTimer);
  }
  tableSearchDebounceTimer = setTimeout(() => {
    if (routeSyncReady.value && isTableView.value) {
      reloadManagerTable();
    }
  }, 300);
}

function clearAllCardsQuickFilters() {
  ownedFilter.value = "owned";
  foilFilter.value = "all";
  storeFoilFilter("all");
  typeFilter.value = "all";
  colorFilters.value = [];
  storageFilters.value = [];
  searchQuery.value = "";
  rarityFilter.value = "all";
  cmcMin.value = "";
  cmcMax.value = "";
  priceMin.value = "";
  priceMax.value = "";
  powerMin.value = "";
  toughnessMin.value = "";
  activeLens.value = "";
  allCardsSort.value = "value";
  allCardsSortDir.value = "desc";
  storeAllCardsSort("value", "desc");
  focusedIndex.value = -1;
  pushCollectionRoute();
  if (!isTableView.value) {
    loadCards();
  }
}

function applyCollectionLens(lensId) {
  if (resolvedActiveLens.value === lensId) {
    clearAllCardsQuickFilters();
    return;
  }
  const lens = lensDefinition(lensId);
  if (!lens) {
    return;
  }
  ownedFilter.value = lens.ownedFilter;
  if ("foilFilter" in lens) {
    foilFilter.value = lens.foilFilter || "all";
    storeFoilFilter(foilFilter.value);
  }
  if (lens.sort) {
    allCardsSort.value = lens.sort;
    allCardsSortDir.value = lens.sortDir || defaultAllCardsSortDir(lens.sort);
    storeAllCardsSort(allCardsSort.value, allCardsSortDir.value);
  }
  activeLens.value = lensId;
  typeFilter.value = "all";
  colorFilters.value = [];
  searchQuery.value = "";
  focusedIndex.value = -1;
  pushCollectionRoute();
  if (!isTableView.value) {
    loadCards();
  }
}

function setFocusIndex(index) {
  focusedIndex.value = index;
}

function onCollectionGridKeydown(event) {
  if (!isAllView.value || !sortedAllCards.value.length) {
    return;
  }
  const total = sortedAllCards.value.length;
  let next = focusedIndex.value < 0 ? 0 : focusedIndex.value;

  if (event.key === "ArrowRight") {
    next = Math.min(total - 1, next + 1);
    event.preventDefault();
  } else if (event.key === "ArrowLeft") {
    next = Math.max(0, next - 1);
    event.preventDefault();
  } else if (event.key === "ArrowDown") {
    next = Math.min(total - 1, next + 4);
    event.preventDefault();
  } else if (event.key === "ArrowUp") {
    next = Math.max(0, next - 4);
    event.preventDefault();
  } else if (event.key === " " && bulkSelectMode.value) {
    event.preventDefault();
    toggleCardSelection(sortedAllCards.value[next]);
    return;
  } else if (event.key === "Enter" && next >= 0) {
    const card = sortedAllCards.value[next];
    if (card) {
      router.push({
        name: "card",
        params: { setCode: card.setCode, collectorNumber: card.collectorNumber },
        query: cardRouteQuery(cardFinish(card)),
      });
    }
    return;
  } else {
    return;
  }

  focusedIndex.value = next;
  virtualGridRef.value?.scrollToIndex(next);
}

async function onGalleryOwnershipChanged() {
  mergeOwnershipPatchesIntoCards(accumulatedCards.value);
  reconcileOwnershipPatches(accumulatedCards.value);
}

async function bulkMarkSelectedOwned() {
  const selected = selectedCardsFrom(sortedAllCards.value);
  if (!selected.length || bulkBusy.value) {
    return;
  }
  bulkBusy.value = true;
  try {
    await api.bulkUpdateOwnership({
      setCode: setCode.value,
      items: selected.map((card) => ({
        collectorNumber: card.collectorNumber,
        finish: card.finish ?? card.foil ?? 0,
        owned: true,
      })),
    });
    clearClientCache();
    invalidateAllViewScope();
    clearSelection();
    await loadCards();
  } catch (error) {
    window.alert(error.message || "Could not update ownership.");
  } finally {
    bulkBusy.value = false;
  }
}

function syncCollectionRoute() {
  return pushCollectionRoute();
}

function onCollectionScopeChange() {
  if (
    !routeSyncReady.value
    || applyingRouteQuery.value
    || !collectionHydrated.value
    || suppressPageRouteRead
  ) {
    return;
  }
  if (isAllSetsView.value && artStyle.value) {
    artStyle.value = "";
    return;
  }
  invalidateAllViewScope();
  resetAllCardsPage();
  pushCollectionRoute();
  if (isStatsView.value) {
    loadCollectionStats();
    return;
  }
  loadCards();
}

watch(setCode, (newSet, oldSet) => {
  if (
    !routeSyncReady.value
    || applyingRouteQuery.value
    || !collectionHydrated.value
    || suppressPageRouteRead
    || newSet === oldSet
  ) {
    return;
  }
  if (artStyle.value) {
    artStyle.value = "";
    return;
  }
  onCollectionScopeChange();
});

watch(familyScope, (newFamily, oldFamily) => {
  if (newFamily && artStyleRulesOpen.value) {
    artStyleRulesOpen.value = false;
  }
  if (newFamily && collectionViewMode.value === "table") {
    collectionViewMode.value = "gallery";
  }
  if (
    !routeSyncReady.value
    || applyingRouteQuery.value
    || !collectionHydrated.value
    || suppressPageRouteRead
    || newFamily === oldFamily
  ) {
    return;
  }
  if (newFamily && artStyle.value) {
    artStyle.value = "";
  }
  onCollectionScopeChange();
});

watch(artStyle, () => {
  onCollectionScopeChange();
});

watch(displayArtStyles, (styles) => {
  if (!hasSelectableArtStyles(styles) && artStyle.value) {
    artStyle.value = "";
  }
});

watch([ownedFilter, foilFilter, typeFilter, colorFilters, colorMode, storageFilters, rarityFilter, cmcMin, cmcMax, priceMin, priceMax, powerMin, toughnessMin], () => {
  if (
    !routeSyncReady.value
    || applyingRouteQuery.value
    || !collectionHydrated.value
    || suppressPageRouteRead
    || !isAllView.value
  ) {
    return;
  }
  activeLens.value = resolvedActiveLens.value;
  focusedIndex.value = -1;
  pushCollectionRoute();
  if (isStatsView.value) {
    loadCollectionStats();
    return;
  }
  if (!isTableView.value) {
    loadCards();
  }
});

watch(pageSize, () => {
  if (
    !routeSyncReady.value
    || applyingRouteQuery.value
    || !collectionHydrated.value
    || suppressPageRouteRead
  ) {
    return;
  }
  pushCollectionRoute();
  if (!isTableView.value) {
    loadCards();
  }
});

watch(
  () => [
    route.query.set,
    route.query.family,
    route.query.art,
    route.query.owned,
    route.query.finish,
    route.query.type,
    route.query.colors,
    route.query.colorMode,
    route.query.q,
    route.query.lens,
  ],
  () => {
    if (!routeSyncReady.value || suppressPageRouteRead) {
      return;
    }
    const prevSet = setCode.value;
    const prevFamily = familyScope.value;
    const prevArt = artStyle.value;
    const prevOwned = ownedFilter.value;
    const prevFinish = foilFilter.value;
    const prevType = typeFilter.value;
    const prevColors = colorFilters.value.join(",");
    const prevColorMode = colorMode.value;
    const prevSearch = searchQuery.value;
    const prevLens = activeLens.value;
    applyingRouteQuery.value = true;
    try {
      applyScopeFromRoute();
      if (isAllView.value) {
        applyServerFiltersFromRoute();
      }
    } finally {
      applyingRouteQuery.value = false;
    }
    const changed = setCode.value !== prevSet
      || familyScope.value !== prevFamily
      || artStyle.value !== prevArt
      || (isAllView.value && (
        ownedFilter.value !== prevOwned
        || foilFilter.value !== prevFinish
        || typeFilter.value !== prevType
        || colorFilters.value.join(",") !== prevColors
        || colorMode.value !== prevColorMode
        || searchQuery.value !== prevSearch
        || activeLens.value !== prevLens
      ));
    if (changed) {
      const scopeChanged = setCode.value !== prevSet
        || familyScope.value !== prevFamily
        || artStyle.value !== prevArt;
      if (isAllView.value) {
        pushCollectionRoute();
        if (isStatsView.value) {
          loadCollectionStats();
        } else {
          loadCards();
        }
      } else {
        if (scopeChanged) {
          pushCollectionRoute();
        }
        loadCards();
      }
    }
  },
);

watch(
  () => route.query.sort,
  () => {
    if (!routeSyncReady.value || !isAllView.value || routeQuerySyncInFlight.value) {
      return;
    }
    const prevSort = allCardsSort.value;
    applyingRouteQuery.value = true;
    try {
      allCardsSort.value = allCardsFiltersFromRoute(route).sort;
    } finally {
      applyingRouteQuery.value = false;
    }
    if (allCardsSort.value !== prevSort && !isTableView.value) {
      loadCards();
    } else if (isTableView.value) {
      ensureManagerTableSortScope();
    }
  },
);

watch(
  () => route.query.dir,
  () => {
    if (!routeSyncReady.value || !isAllView.value || routeQuerySyncInFlight.value) {
      return;
    }
    const prevDir = allCardsSortDir.value;
    applyingRouteQuery.value = true;
    try {
      allCardsSortDir.value = allCardsFiltersFromRoute(route).sortDir;
    } finally {
      applyingRouteQuery.value = false;
    }
    if (allCardsSortDir.value !== prevDir && !isTableView.value) {
      loadCards();
    } else if (isTableView.value) {
      ensureManagerTableSortScope();
    }
  },
);

watch(
  () => route.query.view,
  () => {
    if (!routeSyncReady.value || !isAllView.value || routeQuerySyncInFlight.value) {
      return;
    }
    const nextMode = collectionViewModeFromRoute(route);
    if (collectionViewMode.value === nextMode) {
      return;
    }
    collectionViewMode.value = nextMode;
    if (nextMode === "table") {
      reloadManagerTable();
    } else if (nextMode === "stats") {
      loadCollectionStats();
    }
  },
);

watch(
  () => route.query.editArtStyles,
  () => {
    if (!routeSyncReady.value || !isAllView.value) {
      return;
    }
    artStyleRulesOpen.value = shouldOpenManagerArtStyleEditor(route);
  },
);

watch(isAllSetsView, (allSets) => {
  if (allSets && artStyleRulesOpen.value) {
    artStyleRulesOpen.value = false;
  }
  if (!allSets || (collectionViewMode.value !== "table" && collectionViewMode.value !== "stats")) {
    return;
  }
  collectionViewMode.value = "gallery";
  if (routeSyncReady.value && isAllView.value) {
    pushCollectionRoute();
  }
});

watch(artStyleRulesOpen, (open, wasOpen) => {
  if (!routeSyncReady.value || !isAllView.value || applyingRouteQuery.value || open === wasOpen) {
    return;
  }
  pushCollectionRoute();
});

watch(catalogChromeExpanded, (expanded) => {
  if (expanded) {
    artStyleRulesOpen.value = false;
  }
});

watch([isTableView, artStyle, pageSize], () => {
  if (!collectionHydrated.value || !routeSyncReady.value) {
    return;
  }
  reloadManagerTable();
});

watch(
  () => `${ownedFilter.value}|${storageFilters.value.join(",")}`,
  () => {
    if (
      !routeSyncReady.value
      || applyingRouteQuery.value
      || !collectionHydrated.value
      || suppressPageRouteRead
      || !isTableView.value
    ) {
      return;
    }
    reloadManagerTable();
  },
);

onMounted(async () => {
  syncViewFromRoute();
  await Promise.all([fetchPricingSettings(), loadMeta(), loadAppMeta(), refreshSyncStatus()]);
  hydrateCollectionFromRoute();
  if (shouldOpenManagerArtStyleEditor(route)) {
    artStyleRulesOpen.value = true;
  }
  routeSyncReady.value = true;
  if (isStatsView.value) {
    await loadCollectionStats();
  } else {
    await loadCards();
    if (isTableView.value) {
      await reloadManagerTable();
    }
  }
  collectionHydrated.value = true;
  if (syncStatus.value?.status === "running") {
    startPolling();
  }
});

onUnmounted(stopPolling);
</script>

<template>
  <div
    class="reports-page collection-page"
    :class="{ 'collection-page--chrome-expanded': catalogChromeExpanded }"
  >
    <div class="collection-page-scroll">
    <div v-if="showSyncTile" class="collection-status">
      <p v-if="lastPriceUpdate" class="collection-status-meta">
        Last price snapshot: <strong>{{ lastPriceUpdate }}</strong>
      </p>
      <p v-else class="collection-status-meta">No price snapshot recorded yet.</p>
      <div class="collection-status-actions">
        <p
          v-if="syncMessage"
          class="collection-sync-message"
          :class="{ error: syncStatus?.status === 'failed' }"
        >
          {{ syncMessage }}
        </p>
        <button
          type="button"
          class="btn btn-secondary btn-small"
          :disabled="syncRunning"
          @click="triggerPriceSync"
        >
          {{ syncRunning ? "Syncing…" : "Sync prices" }}
        </button>
      </div>
    </div>

    <SetPicker
      v-if="!catalogChromeExpanded"
      v-model="setCode"
      v-model:family="familyScope"
      layout="banner"
      :sets="selectableSets"
      :active-art-style="artStyle"
      @sets-changed="onSetsChanged"
    />

    <div class="page-with-sidebar">
      <FilterSidebar v-if="!catalogChromeExpanded" class="collection-desktop-filters">
        <CollectionAllFilters
          v-if="isAllView"
          :is-all-view="isAllView"
          :is-all-sets-view="isAllSetsView || familyScope"
          :is-table-view="isTableView"
          :art-styles="displayArtStyles"
          :set-code="setCode"
          :art-style="artStyle"
          :owned-filter="ownedFilter"
          :foil-filter="foilFilter"
          :type-filter="typeFilter"
          :color-filters="colorFilters"
          :color-mode="colorMode"
          :storage-filters="storageFilters"
          :rarity-filter="rarityFilter"
          :cmc-min="cmcMin"
          :cmc-max="cmcMax"
          :price-min="priceMin"
          :price-max="priceMax"
          :power-min="powerMin"
          :toughness-min="toughnessMin"
          :all-cards-sort="allCardsSort"
          :all-cards-sort-dir="allCardsSortDir"
          :price-issues-only="priceIssuesOnly"
          :price-issue-count="managerTable.priceIssueCount.value"
          :show-price-health="tableModeAvailable"
          :show-sort="false"
          :show-art-style-section="true"
          :art-style-editing="artStyleRulesOpen"
          :show-art-style-edit="tableModeAvailable"
          @update:art-style="artStyle = $event"
          @set-owned-filter="setOwnedFilter"
          @set-foil-filter="setFoilFilter"
          @type-filter-change="onTypeFilterChange"
          @toggle-color-filter="toggleColorFilter"
          @clear-color-filters="clearColorFilters"
          @update:color-mode="setColorMode"
          @toggle-storage-filter="toggleStorageFilter"
          @clear-storage-filters="clearStorageFilters"
          @set-storage-filters="setStorageFilters"
          @rarity-filter-change="onRarityFilterChange"
          @update:cmc-min="updateDetailFilter('cmcMin', $event)"
          @update:cmc-max="updateDetailFilter('cmcMax', $event)"
          @update:price-min="updateDetailFilter('priceMin', $event)"
          @update:price-max="updateDetailFilter('priceMax', $event)"
          @update:power-min="updateDetailFilter('powerMin', $event)"
          @update:toughness-min="updateDetailFilter('toughnessMin', $event)"
          @update-sort="updateAllCardsSort"
          @toggle-sort-dir="toggleAllCardsSortDir"
          @update:price-issues-only="setPriceIssuesOnly"
          @open-art-style-editor="toggleArtStyleEditor"
        />
        <template v-else>
          <div class="filter-sidebar-section">
            <p class="filter-sidebar-label">Set</p>
            <SetPicker
              v-model="setCode"
              v-model:family="familyScope"
              layout="dropdown"
              :sets="selectableSets"
            />
          </div>
          <div
            v-if="!isAllSetsView && !familyScope"
            class="filter-sidebar-section"
          >
            <p class="filter-sidebar-label">Art style</p>
            <ArtStylePicker
              v-if="showArtStylePicker"
              v-model="artStyle"
              layout="list"
              :set-code="setCode"
              :art-styles="artStyles"
            />
          </div>
        </template>
      </FilterSidebar>

      <aside
        v-if="!catalogChromeExpanded && artStyleRulesOpen && tableModeAvailable && !isAllSetsView && !familyScope"
        class="filter-sidebar art-style-rules-sidebar"
        aria-label="Art style rules"
      >
        <ArtStyleRulesPanel
          :open="artStyleRulesOpen"
          :set-code="setCode"
          @update:open="artStyleRulesOpen = $event"
          @saved="onArtStyleRulesSaved"
        />
      </aside>

      <CollectionMobileFilterSheet
        :open="mobileFiltersOpen"
        @close="mobileFiltersOpen = false"
      >
        <CollectionAllFilters
          v-if="isAllView"
          :is-all-view="isAllView"
          :is-all-sets-view="isAllSetsView || familyScope"
          :is-table-view="isTableView"
          :art-styles="displayArtStyles"
          :set-code="setCode"
          :art-style="artStyle"
          :owned-filter="ownedFilter"
          :foil-filter="foilFilter"
          :type-filter="typeFilter"
          :color-filters="colorFilters"
          :color-mode="colorMode"
          :storage-filters="storageFilters"
          :rarity-filter="rarityFilter"
          :cmc-min="cmcMin"
          :cmc-max="cmcMax"
          :price-min="priceMin"
          :price-max="priceMax"
          :power-min="powerMin"
          :toughness-min="toughnessMin"
          :all-cards-sort="allCardsSort"
          :all-cards-sort-dir="allCardsSortDir"
          :price-issues-only="priceIssuesOnly"
          :price-issue-count="managerTable.priceIssueCount.value"
          :show-price-health="tableModeAvailable"
          :show-sort="false"
          :show-art-style-section="true"
          :art-style-editing="artStyleRulesOpen"
          :show-art-style-edit="tableModeAvailable"
          @update:art-style="artStyle = $event"
          @set-owned-filter="setOwnedFilter"
          @set-foil-filter="setFoilFilter"
          @type-filter-change="onTypeFilterChange"
          @toggle-color-filter="toggleColorFilter"
          @clear-color-filters="clearColorFilters"
          @update:color-mode="setColorMode"
          @toggle-storage-filter="toggleStorageFilter"
          @clear-storage-filters="clearStorageFilters"
          @set-storage-filters="setStorageFilters"
          @rarity-filter-change="onRarityFilterChange"
          @update:cmc-min="updateDetailFilter('cmcMin', $event)"
          @update:cmc-max="updateDetailFilter('cmcMax', $event)"
          @update:price-min="updateDetailFilter('priceMin', $event)"
          @update:price-max="updateDetailFilter('priceMax', $event)"
          @update:power-min="updateDetailFilter('powerMin', $event)"
          @update:toughness-min="updateDetailFilter('toughnessMin', $event)"
          @update-sort="updateAllCardsSort"
          @toggle-sort-dir="toggleAllCardsSortDir"
          @update:price-issues-only="setPriceIssuesOnly"
          @open-art-style-editor="toggleArtStyleEditor"
        />
      </CollectionMobileFilterSheet>

      <div class="page-with-sidebar-main">
        <div v-if="loadingCards && isAllView && !collectionHydrated" class="storage-empty">
          <LoadingIndicator label="Loading cards…" />
        </div>

        <div v-else-if="isAllView" class="table-panel cards-panel reports-cards-panel collection-gallery-panel">
          <CollectionAllToolbar
            :search-query="searchQuery"
            :active-lens="resolvedActiveLens"
            :filtered-count="allCardsTotalMatches"
            :scope-count="scopeStats?.totalCount ?? 0"
            :scope-stats="scopeStats"
            :bulk-select-mode="bulkSelectMode"
            :selected-count="selectedKeys.size"
            :bulk-busy="bulkBusy"
            :card-scale="collectionCardScale"
            :scale-options="pricingSettings?.collectionCardScaleOptions ?? [75, 100, 125, 150, 175, 200, 225, 250]"
            :mobile-filters-open="mobileFiltersOpen"
            :view-mode="collectionViewMode"
            :table-mode-available="tableModeAvailable"
            :stats-mode-available="statsModeAvailable"
            :all-cards-sort="allCardsSort"
            :all-cards-sort-dir="allCardsSortDir"
            :show-bulk="false"
            :show-rollup="true"
            :show-chrome-toggle="true"
            :show-set-price-sync="showSetPriceSync"
            :set-price-sync-busy="syncRunning"
            :rollup="catalogGalleryRollup"
            :price-tile-tint="collectionPriceTileTint"
            @update:search-query="updateSearchQuery"
            @update:view-mode="setCollectionViewMode"
            @select-lens="applyCollectionLens"
            @update:rollup="setCatalogGalleryRollup"
            @update:price-tile-tint="setCollectionPriceTileTint"
            @open-mobile-filters="mobileFiltersOpen = true"
            @update:card-scale="setCollectionCardScale"
            @update-sort="updateAllCardsSort"
            @toggle-sort-dir="toggleAllCardsSortDir"
            @trigger-set-price-sync="triggerSelectedSetPriceSync"
          />
          <p v-if="showSyncHint && !isTableView && !isStatsView" class="collection-sync-hint">
            Prices may be outdated.
            <button type="button" class="collection-sync-hint-btn" @click="triggerPriceSync">
              Sync now
            </button>
          </p>
          <ManagerSetTable
            v-if="isTableView"
            :set-code="setCode"
            :finish-rows="managerTable.finishRows.value"
            :loading="managerTable.loadingCards.value"
            :loading-more="managerTable.loadingMore.value"
            :has-more="managerTable.hasMoreCards.value"
            :total-matches="managerTable.totalMatches.value"
            :all-visible-selected="managerTable.allVisibleSelected.value"
            :is-row-selected="managerTable.isRowSelected"
            :sort-field="allCardsSort"
            :sort-dir="allCardsSortDir"
            :price-strategy="'trend'"
            @update:all-visible-selected="onTableSelectAll"
            @select-owned="onTableSelectOwned"
            @toggle-row="managerTable.toggleRow"
            @set-copy-count="onTableSetCopyCount"
            @update-single-storage="onTableUpdateSingleStorage"
            @open-storage-modal="onTableOpenStorageModal"
            @assign-storage="onTableAssignStorage"
            @load-more="managerTable.loadMoreCards"
            @sort="onTableSort"
          />
          <CollectionStatsPanel
            v-else-if="isStatsView"
            :stats="statsPayload?.stats || null"
            :sets="statsPayload?.sets?.length ? statsPayload.sets : selectableSets"
            :set-code="setCode"
            :family-scope="familyScope"
            :loading="loadingStats"
            @select-set="onStatsSelectSet"
          />
          <template v-else>
          <div v-if="!sortedAllCards.length" class="storage-empty collection-gallery-empty">
            <p>No cards match these filters.</p>
            <button
              v-if="hasAllCardsQuickFilters"
              type="button"
              class="btn btn-secondary btn-small"
              @click="clearAllCardsQuickFilters"
            >
              Clear filters
            </button>
          </div>
          <GalleryLoadingOverlay v-else :loading="loadingCards" label="Updating cards…">
            <VirtualizedCollectionCardGrid
              ref="virtualGridRef"
              :cards="sortedAllCards"
              :groups="catalogGroups"
              :card-scale="collectionCardScale"
              :selectable="bulkSelectMode"
              :selected-keys="selectedKeys"
              :focused-index="focusedIndex"
              :has-more="allCardsHasMore"
              :price-tile-tint="collectionPriceTileTint"
              @toggle-select="toggleCardSelection"
              @focus-index="setFocusIndex"
              @keydown="onCollectionGridKeydown"
              @ownership-changed="onGalleryOwnershipChanged"
              @load-more="loadMoreAllCards"
            />
            <p v-if="loadingMoreCards" class="collection-search-load-more-status">
              <LoadingIndicator label="Loading more cards…" />
            </p>
          </GalleryLoadingOverlay>
          </template>
        </div>
      </div>
    </div>
    </div>

    <ManagerCardStorageModal
      :open="storageModalOpen"
      :card="storageModalCard"
      :finish="storageModalFinish"
      @saved="onTableStorageModalSaved"
      @close="onTableStorageModalClose"
    />
  </div>
</template>
