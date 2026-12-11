<script setup>
import "../styles/decks.css";
import { computed, onActivated, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api, clearClientCache } from "../api";
import { cacheKeyFor, getCachedEntry } from "../apiCache";
import CreateDeckModal from "../components/CreateDeckModal.vue";
import GalleryLoadingOverlay from "../components/GalleryLoadingOverlay.vue";
import LoadingIndicator from "../components/LoadingIndicator.vue";
import ManaSymbols from "../components/ManaSymbols.vue";
import { useAsyncLoad } from "../composables/useAsyncLoad";
import { useDeckGalleryFilter } from "../composables/deckGalleryFilter";
import { useDeckRename } from "../composables/useDeckRename";
import {
  buildDeckBrowserSections,
  deckCardImageUri,
  deckColorIdentityFromPages,
  deckCommandersFromPages,
  deckDetailRoute,
  getStoredDeckBrowserGroupBy,
  getStoredDeckBrowserSortBy,
  setStoredDeckBrowserGroupBy,
  setStoredDeckBrowserSortBy,
} from "../utils/deckBrowse";
import { cardDisplayName } from "../utils/finishes";
import { formatDeckOwned, formatEuro } from "../utils/format";
import { colorIdentityBackgroundStyle } from "../utils/mtgTheme";
import { scryfallSmallImageUri } from "../utils/scryfall";

defineOptions({ name: "DecksBrowserView" });

const router = useRouter();
const { deckGalleryFilter } = useDeckGalleryFilter();

const browseIndex = ref(null);
const createDeckOpen = ref(false);
const favoritingId = ref("");
const deleting = ref(false);
const deleteDialog = ref(null);
const renameTargetId = ref("");
const hasMounted = ref(false);
const groupBy = ref(getStoredDeckBrowserGroupBy());
const sortBy = ref(getStoredDeckBrowserSortBy());

const { loading: loadingBrowse, run: runBrowseLoad } = useAsyncLoad();

const decks = computed(() => browseIndex.value?.decks || []);
const browsePages = computed(() => browseIndex.value?.pages || {});
const sections = computed(() =>
  buildDeckBrowserSections(decks.value, browsePages.value, deckGalleryFilter.value, {
    groupBy: groupBy.value,
    sortBy: sortBy.value,
  }),
);
const deckCount = computed(() => decks.value.length);
const filteredDeckCount = computed(() =>
  sections.value.reduce((sum, section) => sum + section.decks.length, 0),
);
const showSectionHeads = computed(
  () => groupBy.value !== "none" || sections.value.length > 1,
);

function setGroupBy(next) {
  groupBy.value = setStoredDeckBrowserGroupBy(next);
}

function setSortBy(next) {
  sortBy.value = setStoredDeckBrowserSortBy(next);
}

const renameDeck = computed(
  () => decks.value.find((deck) => String(deck.id) === String(renameTargetId.value)) || null,
);

const {
  renaming,
  draft: renameDraft,
  error: renameError,
  saving: renameSaving,
  inputRef: renameInputRef,
  startRename,
  cancelRename,
  onRenameBlur,
  saveRename,
} = useDeckRename(
  () => renameTargetId.value,
  () => renameDeck.value?.name || "",
  async (updatedDeck) => {
    await onDeckRenamed(updatedDeck);
    renameTargetId.value = "";
  },
);

async function loadBrowseIndex() {
  await runBrowseLoad(async () => {
    browseIndex.value = await api.getDeckBrowseIndex();
  });
}

function browseIndexCacheFresh() {
  return Boolean(getCachedEntry(cacheKeyFor("GET", "/decks/browse-index")));
}

function deckStats(deck) {
  return browsePages.value[String(deck?.id)] || {};
}

function commandersFor(deck) {
  return deckCommandersFromPages(deck, browsePages.value).slice(0, 2);
}

function primaryCommander(deck) {
  return commandersFor(deck)[0] || null;
}

function deckDisplayName(deck) {
  return String(deck?.name || deck?.label || "").trim() || "Deck";
}

function deckIdentityStyle(deck) {
  return colorIdentityBackgroundStyle(deckColorIdentityFromPages(deck, browsePages.value));
}

function deckValueLabel(deck) {
  const stats = deckStats(deck);
  if (stats.ownedCurrent != null) {
    return formatEuro(stats.ownedCurrent);
  }
  return formatEuro(stats.current);
}

function deckOwnedLabel(deck) {
  const stats = deckStats(deck);
  return formatDeckOwned(stats.ownedQty, stats.deckSize);
}

function deckCommanderLabel(deck) {
  return commandersFor(deck)
    .map((card) => cardDisplayName(card) || card.cardName || card.name)
    .filter(Boolean)
    .join(" / ");
}

function openDeck(deckId) {
  router.push(deckDetailRoute(deckId));
}

function openCreateDeck() {
  createDeckOpen.value = true;
}

async function onDeckCreated(deck) {
  createDeckOpen.value = false;
  if (!deck?.id) {
    await loadBrowseIndex();
    return;
  }
  clearClientCache();
  await loadBrowseIndex();
  router.push(deckDetailRoute(deck.id));
}

async function onDeckRenamed(updatedDeck) {
  if (!updatedDeck || !browseIndex.value?.decks) {
    return;
  }
  browseIndex.value = {
    ...browseIndex.value,
    decks: browseIndex.value.decks.map((deck) =>
      String(deck.id) === String(updatedDeck.id) ? { ...deck, ...updatedDeck } : deck,
    ),
  };
}

async function onDeckFavorited(updatedDeck) {
  if (!updatedDeck || !browseIndex.value?.decks) {
    return;
  }
  browseIndex.value = {
    ...browseIndex.value,
    decks: browseIndex.value.decks.map((deck) =>
      String(deck.id) === String(updatedDeck.id) ? { ...deck, ...updatedDeck } : deck,
    ),
  };
}

async function toggleFavorite(deck) {
  if (!deck?.id || favoritingId.value) {
    return;
  }
  favoritingId.value = String(deck.id);
  try {
    const result = await api.toggleDeckFavorite(deck.id);
    clearClientCache();
    await onDeckFavorited(result?.deck || { ...deck, favorite: result?.favorite });
  } catch (err) {
    window.alert(err?.message || "Could not update favourite deck.");
  } finally {
    favoritingId.value = "";
  }
}

function beginRename(deck) {
  if (!deck?.id) {
    return;
  }
  renameTargetId.value = String(deck.id);
  startRename();
}

function deckOwnedCopies(deck) {
  const owned = Number(deckStats(deck)?.ownedQty);
  return Number.isFinite(owned) && owned > 0 ? owned : 0;
}

function openDeleteDialog(deck) {
  if (!deck?.id || deleting.value) {
    return;
  }
  deleteDialog.value = {
    id: deck.id,
    name: deckDisplayName(deck),
    ownedCopies: deckOwnedCopies(deck),
    removeStorageItems: false,
  };
}

function closeDeleteDialog() {
  if (deleting.value) {
    return;
  }
  deleteDialog.value = null;
}

async function confirmDeleteDialog() {
  const dialog = deleteDialog.value;
  if (!dialog || deleting.value) {
    return;
  }
  deleting.value = true;
  try {
    await api.deleteDeck(dialog.id, {
      removeStorageItems: dialog.removeStorageItems,
    });
    deleteDialog.value = null;
    clearClientCache();
    if (browseIndex.value) {
      const pages = { ...(browseIndex.value.pages || {}) };
      delete pages[String(dialog.id)];
      browseIndex.value = {
        ...browseIndex.value,
        decks: (browseIndex.value.decks || []).filter(
          (deck) => String(deck.id) !== String(dialog.id),
        ),
        pages,
      };
    }
  } catch (err) {
    window.alert(err?.message || "Could not delete deck.");
  } finally {
    deleting.value = false;
  }
}

onMounted(async () => {
  await loadBrowseIndex();
  hasMounted.value = true;
});

onActivated(async () => {
  if (!hasMounted.value) {
    return;
  }
  if (!browseIndex.value || !browseIndexCacheFresh()) {
    await loadBrowseIndex();
  }
});
</script>

<template>
  <div class="decks-browser-page">
    <header class="decks-browser-header">
      <div class="decks-browser-title-block">
        <h1 class="decks-browser-title">Decks</h1>
        <p class="decks-browser-subtitle">
          <template v-if="deckGalleryFilter.trim()">
            {{ filteredDeckCount }} of {{ deckCount }}
            deck{{ deckCount === 1 ? "" : "s" }}
          </template>
          <template v-else>
            {{ deckCount }} deck{{ deckCount === 1 ? "" : "s" }}
          </template>
        </p>
      </div>
      <div class="decks-browser-header-actions">
        <div class="decks-browser-toolbar">
          <div class="decks-browser-filter-group">
            <span class="decks-browser-filter-label">Group</span>
            <div class="button-group">
              <button
                type="button"
                class="filter-button"
                :class="{ active: groupBy === 'color' }"
                @click="setGroupBy('color')"
              >
                Color
              </button>
              <button
                type="button"
                class="filter-button"
                :class="{ active: groupBy === 'none' }"
                @click="setGroupBy('none')"
              >
                None
              </button>
            </div>
          </div>
          <div class="decks-browser-filter-group">
            <span class="decks-browser-filter-label">Sort</span>
            <div class="button-group">
              <button
                type="button"
                class="filter-button"
                :class="{ active: sortBy === 'color' }"
                @click="setSortBy('color')"
              >
                Color
              </button>
              <button
                type="button"
                class="filter-button"
                :class="{ active: sortBy === 'name' }"
                @click="setSortBy('name')"
              >
                Name
              </button>
              <button
                type="button"
                class="filter-button"
                :class="{ active: sortBy === 'value' }"
                @click="setSortBy('value')"
              >
                Value
              </button>
              <button
                type="button"
                class="filter-button"
                :class="{ active: sortBy === 'owned' }"
                @click="setSortBy('owned')"
              >
                Owned
              </button>
              <button
                type="button"
                class="filter-button"
                :class="{ active: sortBy === 'year' }"
                @click="setSortBy('year')"
              >
                Year
              </button>
            </div>
          </div>
        </div>
        <button
          type="button"
          class="btn btn-primary"
          @click="openCreateDeck"
        >
          New deck
        </button>
      </div>
    </header>

    <div v-if="loadingBrowse && !browseIndex" class="storage-empty decks-browser-empty">
      <LoadingIndicator label="Loading decks…" />
    </div>

    <div v-else-if="browseIndex" class="decks-browser-scroll">
      <GalleryLoadingOverlay
        :loading="loadingBrowse && !!browseIndex"
        label="Refreshing decks…"
      >
        <div v-if="!deckCount" class="storage-empty decks-browser-empty">
          <p>No decks yet.</p>
          <button type="button" class="btn btn-primary" @click="openCreateDeck">
            Create your first deck
          </button>
        </div>

        <div v-else-if="!filteredDeckCount" class="storage-empty decks-browser-empty">
          <p>No decks match “{{ deckGalleryFilter.trim() }}”.</p>
        </div>

        <div v-else class="decks-browser-sections">
          <section
            v-for="section in sections"
            :key="section.key"
            class="decks-browser-section"
          >
            <header
              v-if="showSectionHeads && section.key !== 'all'"
              class="decks-browser-section-head"
            >
              <ManaSymbols
                v-if="section.colors?.length"
                :colors="section.colors"
                :size="18"
              />
              <span
                v-else-if="section.key === 'favorites'"
                class="decks-browser-section-star"
                aria-hidden="true"
              >★</span>
              <h2>{{ section.label }}</h2>
              <span class="decks-browser-section-count">{{ section.decks.length }}</span>
            </header>

            <div class="decks-browser-grid">
              <article
                v-for="deck in section.decks"
                :key="deck.id"
                class="decks-browser-card"
                :style="deckIdentityStyle(deck)"
              >
                <button
                  type="button"
                  class="decks-browser-card-main"
                  :aria-label="`Open ${deckDisplayName(deck)}`"
                  @click="openDeck(deck.id)"
                >
                  <div class="decks-browser-card-art-wrap">
                    <img
                      v-if="deckCardImageUri(primaryCommander(deck))"
                      class="decks-browser-card-art"
                      :src="scryfallSmallImageUri(deckCardImageUri(primaryCommander(deck)))"
                      alt=""
                      loading="lazy"
                    >
                    <div v-else class="decks-browser-card-art is-empty" aria-hidden="true">?</div>
                    <span
                      v-if="deck.favorite"
                      class="decks-browser-card-star"
                      aria-label="Favourite deck"
                    >★</span>
                  </div>

                  <div class="decks-browser-card-body">
                    <div
                      v-if="String(renameTargetId) === String(deck.id) && renaming"
                      class="deck-rename-wrap"
                      @click.stop
                    >
                      <input
                        ref="renameInputRef"
                        v-model="renameDraft"
                        class="decks-browser-rename-input deck-rename-input"
                        type="text"
                        maxlength="120"
                        :disabled="renameSaving"
                        aria-label="Deck name"
                        @keydown.enter.prevent="saveRename"
                        @keydown.esc.prevent="cancelRename(); renameTargetId = ''"
                        @blur="onRenameBlur"
                        @click.stop
                      >
                      <p v-if="renameError" class="deck-rename-error">{{ renameError }}</p>
                    </div>
                    <template v-else>
                      <h3 class="decks-browser-card-name" :title="deckDisplayName(deck)">
                        {{ deckDisplayName(deck) }}
                      </h3>
                      <p
                        v-if="deckCommanderLabel(deck)"
                        class="decks-browser-card-commanders"
                        :title="deckCommanderLabel(deck)"
                      >
                        {{ deckCommanderLabel(deck) }}
                      </p>
                    </template>

                    <div class="decks-browser-card-meta">
                      <ManaSymbols
                        :colors="deckColorIdentityFromPages(deck, browsePages)"
                        :size="16"
                      />
                      <span v-if="deckValueLabel(deck)" class="decks-browser-card-value">
                        {{ deckValueLabel(deck) }}
                      </span>
                      <span v-if="deckOwnedLabel(deck)" class="decks-browser-card-owned">
                        {{ deckOwnedLabel(deck) }} owned
                      </span>
                    </div>
                  </div>
                </button>

                <div class="decks-browser-card-actions">
                  <button
                    type="button"
                    class="decks-browser-action"
                    :disabled="Boolean(favoritingId)"
                    :title="deck.favorite ? 'Unfavourite' : 'Favourite'"
                    @click.stop="toggleFavorite(deck)"
                  >
                    {{ deck.favorite ? "★" : "☆" }}
                  </button>
                  <button
                    type="button"
                    class="decks-browser-action"
                    title="Rename"
                    @click.stop="beginRename(deck)"
                  >
                    Rename
                  </button>
                  <button
                    type="button"
                    class="decks-browser-action is-danger"
                    title="Delete"
                    @click.stop="openDeleteDialog(deck)"
                  >
                    Delete
                  </button>
                </div>
              </article>
            </div>
          </section>
        </div>
      </GalleryLoadingOverlay>
    </div>

    <CreateDeckModal
      :open="createDeckOpen"
      @close="createDeckOpen = false"
      @created="onDeckCreated"
    />

    <div v-if="deleteDialog" class="modal-backdrop" @click.self="closeDeleteDialog">
      <form class="modal-card" @submit.prevent="confirmDeleteDialog">
        <h3>Delete {{ deleteDialog.name }}</h3>
        <p class="storage-delete-lead">
          The deck list is removed.
        </p>
        <label v-if="deleteDialog.ownedCopies" class="storage-delete-choice">
          <input v-model="deleteDialog.removeStorageItems" type="checkbox">
          <span>
            Also remove the {{ deleteDialog.ownedCopies }}
            {{ deleteDialog.ownedCopies === 1 ? "copy" : "copies" }}
            in this deck’s storage from the collection
          </span>
        </label>
        <p v-if="deleteDialog.ownedCopies" class="storage-delete-note">
          {{ deleteDialog.removeStorageItems
            ? "Those copies are removed from the collection."
            : "Those copies move to your default storage." }}
        </p>
        <div class="modal-actions">
          <button type="button" class="btn btn-secondary" :disabled="deleting" @click="closeDeleteDialog">
            Cancel
          </button>
          <button type="submit" class="btn btn-danger" :disabled="deleting">
            {{ deleting ? "Deleting…" : "Delete" }}
          </button>
        </div>
      </form>
    </div>
  </div>
</template>
