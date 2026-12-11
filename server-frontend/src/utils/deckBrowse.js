import { colorCombinationLabel } from "./deckCards.js";

const GALLERY_COMMANDER_COUNT = 2;
const GALLERY_TOP_CARD_COUNT = 4;

export const HERO_TOP_CARD_COUNT = 5;
export const GALLERY_SORT_KEY = "reportDeckGallerySort";
export const DECK_CARDS_VIEW_KEY = "reportDeckCardsView";
/** Marks that the table browser is the preferred default deck list. */
export const DECK_CARDS_VIEW_TABLE_DEFAULT_KEY = "reportDeckCardsViewTableDefault";
export const DECK_BROWSER_GROUP_KEY = "deckBrowserGroupBy";
export const DECK_BROWSER_SORT_KEY = "deckBrowserSortBy";
export const DECK_IMAGES_CARD_SCALE_KEY = "deckImagesCardScale";
export const DECK_STACKS_CARD_SCALE_KEY = "deckStacksCardScale";
export const DECK_CARD_SCALE_OPTIONS = [75, 100, 125, 150, 175, 200, 225, 250];
export const DECK_COLOR_ORDER = ["W", "U", "B", "R", "G"];
export const DECK_BROWSER_GROUP_OPTIONS = ["color", "none"];
export const DECK_BROWSER_SORT_OPTIONS = ["color", "name", "value", "owned", "year"];

export function getStoredGallerySort() {
  const stored = localStorage.getItem(GALLERY_SORT_KEY);
  return stored === "value" ? "value" : "year";
}

export function getStoredDeckCardsView() {
  // One-time switch: the deck card list is now the full-page table browser.
  if (localStorage.getItem(DECK_CARDS_VIEW_TABLE_DEFAULT_KEY) !== "1") {
    localStorage.setItem(DECK_CARDS_VIEW_TABLE_DEFAULT_KEY, "1");
    localStorage.setItem(DECK_CARDS_VIEW_KEY, "table");
    return "table";
  }
  const stored = localStorage.getItem(DECK_CARDS_VIEW_KEY);
  if (stored === "top" || stored === "power") {
    return "overview";
  }
  if (
    stored === "table"
    || stored === "stacks"
    || stored === "overview"
    || stored === "images"
  ) {
    return stored;
  }
  return "table";
}

function normalizeDeckCardScale(value, fallback = 100) {
  const parsed = Number(value);
  if (DECK_CARD_SCALE_OPTIONS.includes(parsed)) {
    return parsed;
  }
  return fallback;
}

export function getStoredDeckCardScale(view, fallback = 100) {
  const key = view === "stacks" ? DECK_STACKS_CARD_SCALE_KEY : DECK_IMAGES_CARD_SCALE_KEY;
  const stored = localStorage.getItem(key);
  if (stored == null) {
    return fallback;
  }
  return normalizeDeckCardScale(stored, fallback);
}

export function setStoredDeckCardScale(view, scale) {
  const key = view === "stacks" ? DECK_STACKS_CARD_SCALE_KEY : DECK_IMAGES_CARD_SCALE_KEY;
  localStorage.setItem(key, String(normalizeDeckCardScale(scale)));
}

export function deckCardImageUri(card) {
  return card?.imageUri || card?.image_uri || "";
}

export function getCommanderCards(cards) {
  return (cards || []).filter(
    (card) => card.section === "commander" && deckCardImageUri(card),
  );
}

export function getTopValueCards(cards, limit, excludeCommanders = true) {
  let pool = (cards || []).filter(
    (card) => card.inCatalog && deckCardImageUri(card) && card.currentValue != null,
  );
  if (excludeCommanders) {
    pool = pool.filter((card) => card.section !== "commander");
  }
  return [...pool]
    .sort((left, right) => (right.currentValue || 0) - (left.currentValue || 0))
    .slice(0, limit);
}

export function deckPreviewCards(deck, pages) {
  const stats = pages?.[String(deck?.id)] || {};
  if (Array.isArray(stats.cards) && stats.cards.length) {
    return stats.cards;
  }
  return stats.previewCards || [];
}

/** Today's move for each deck, priced from the last sync and multiplied by owned copies. */
export function deckDayRows(decks, pages, syncCards) {
  const deltas = new Map();
  for (const card of syncCards || []) {
    const setCode = String(card?.setCode || "").trim().toUpperCase();
    const collectorNumber = String(card?.collectorNumber || "").trim();
    const finish = Number(card?.finishId ?? card?.finish);
    if (!setCode || !collectorNumber || !Number.isFinite(finish)) {
      continue;
    }
    const raw = Number(card?.delta);
    const delta = Number.isFinite(raw)
      ? raw
      : (Number(card?.current) || 0) - (Number(card?.previous) || 0);
    deltas.set(`${setCode}|${collectorNumber}|${finish}`, delta);
  }

  return (decks || []).map((deck) => {
    const page = pages?.[String(deck.id)] || {};
    let up = 0;
    let down = 0;
    for (const line of page.ownedPrints || []) {
      const key = [
        String(line.setCode || "").trim().toUpperCase(),
        String(line.collectorNumber || "").trim(),
        Number(line.finish) || 0,
      ].join("|");
      const move = (deltas.get(key) || 0) * (Number(line.ownedQty) || 0);
      if (move > 0) {
        up += move;
      } else if (move < 0) {
        down += move;
      }
    }
    const commanderCards = (page.previewCards || []).filter(
      (card) => String(card?.section || "") === "commander",
    );
    const commanders = commanderCards.map((card) => card.cardName).filter(Boolean);
    const art = commanderCards.find((card) => card.imageUri || card.image_uri) || commanderCards[0];
    const current = page.ownedCurrent ?? page.current ?? null;
    return {
      id: deck.id,
      name: String(deck.name || deck.label || "Deck"),
      commanders: commanders.join(" / "),
      commanderName: String(art?.cardName || art?.name || ""),
      imageUri: String(art?.imageUri || art?.image_uri || ""),
      setCode: String(art?.setCode || "").trim().toUpperCase(),
      collectorNumber: String(art?.collectorNumber || "").trim(),
      finish: art?.finish ?? art?.finishId ?? null,
      colors: deckColorIdentityFromPages(deck, pages),
      favorite: Boolean(deck.favorite),
      current,
      up,
      down,
      delta: up + down,
    };
  }).sort((left, right) => {
    if (left.favorite !== right.favorite) {
      return left.favorite ? -1 : 1;
    }
    const identityDiff = compareColorIdentities(left.colors, right.colors);
    if (identityDiff) {
      return identityDiff;
    }
    return left.name.localeCompare(right.name, undefined, { numeric: true });
  });
}

export function deckCommandersFromPages(deck, pages) {
  return (deckPreviewCards(deck, pages) || []).filter(
    (card) => String(card?.section || "") === "commander",
  );
}

/** WUBRG-sorted color identity for a deck's commanders (empty = colorless). */
export function deckColorIdentityFromPages(deck, pages) {
  const order = "WUBRG";
  const colors = new Set();
  for (const card of deckCommandersFromPages(deck, pages)) {
    const identity = card.colorIdentity?.length
      ? card.colorIdentity
      : (card.colors || []);
    for (const color of identity) {
      if (order.includes(color)) {
        colors.add(color);
      }
    }
  }
  return [...colors].sort((a, b) => order.indexOf(a) - order.indexOf(b));
}

/** Primary colour bucket for gallery separators: W/U/B/R/G or C. */
export function deckPrimaryColor(identity) {
  if (!identity?.length) {
    return "C";
  }
  return identity[0];
}

function colorIdentityRank(identity) {
  const colors = identity || [];
  if (!colors.length) {
    // Colorless after all coloured identities.
    return 90000;
  }
  const primary = DECK_COLOR_ORDER.indexOf(colors[0]);
  const mask = colors.reduce((value, color) => {
    const index = DECK_COLOR_ORDER.indexOf(color);
    return index >= 0 ? value | (1 << index) : value;
  }, 0);
  // Mono → dual → triple → …, then WUBRG within each band.
  return colors.length * 10000 + primary * 100 + mask;
}

function compareColorIdentities(left, right) {
  const rankDiff = colorIdentityRank(left) - colorIdentityRank(right);
  if (rankDiff !== 0) {
    return rankDiff;
  }
  return (left || []).join("").localeCompare((right || []).join(""));
}

function deckGalleryColorGroup(identity) {
  const colors = identity || [];
  if (!colors.length) {
    return { key: "C", colors: [] };
  }
  return { key: colors.join(""), colors };
}

function deckPageStats(deck, pages) {
  return pages?.[String(deck?.id)] || {};
}

function deckSortName(deck) {
  return String(deck?.name || deck?.label || "").trim();
}

function deckSortValue(deck, pages) {
  const stats = deckPageStats(deck, pages);
  const value = stats.ownedCurrent ?? stats.current;
  return value == null || Number.isNaN(Number(value)) ? null : Number(value);
}

function deckSortOwnedRatio(deck, pages) {
  const stats = deckPageStats(deck, pages);
  const owned = Number(stats.ownedQty) || 0;
  const size = Number(stats.deckSize) || 0;
  if (size <= 0) {
    return owned > 0 ? 1 : 0;
  }
  return owned / size;
}

function deckSortYear(deck) {
  const year = Number(deck?.releaseYear);
  return Number.isFinite(year) ? year : null;
}

function compareNullableNumbers(left, right, ascending = true) {
  const leftMissing = left == null || Number.isNaN(Number(left));
  const rightMissing = right == null || Number.isNaN(Number(right));
  if (leftMissing && rightMissing) {
    return 0;
  }
  if (leftMissing) {
    return 1;
  }
  if (rightMissing) {
    return -1;
  }
  const diff = Number(left) - Number(right);
  return ascending ? diff : -diff;
}

export function getStoredDeckBrowserGroupBy() {
  const stored = localStorage.getItem(DECK_BROWSER_GROUP_KEY);
  return DECK_BROWSER_GROUP_OPTIONS.includes(stored) ? stored : "color";
}

export function setStoredDeckBrowserGroupBy(groupBy) {
  const next = DECK_BROWSER_GROUP_OPTIONS.includes(groupBy) ? groupBy : "color";
  localStorage.setItem(DECK_BROWSER_GROUP_KEY, next);
  return next;
}

export function getStoredDeckBrowserSortBy() {
  const stored = localStorage.getItem(DECK_BROWSER_SORT_KEY);
  return DECK_BROWSER_SORT_OPTIONS.includes(stored) ? stored : "color";
}

export function setStoredDeckBrowserSortBy(sortBy) {
  const next = DECK_BROWSER_SORT_OPTIONS.includes(sortBy) ? sortBy : "color";
  localStorage.setItem(DECK_BROWSER_SORT_KEY, next);
  return next;
}

/** Favourites first, then the selected sort (default: colour identity). */
export function sortDecksForGallery(decks, pages, sortBy = "color") {
  const mode = DECK_BROWSER_SORT_OPTIONS.includes(sortBy) ? sortBy : "color";
  return [...decks].sort((left, right) => {
    const leftFavorite = left?.favorite ? 0 : 1;
    const rightFavorite = right?.favorite ? 0 : 1;
    if (leftFavorite !== rightFavorite) {
      return leftFavorite - rightFavorite;
    }

    let primary = 0;
    if (mode === "value") {
      primary = compareNullableNumbers(
        deckSortValue(left, pages),
        deckSortValue(right, pages),
        false,
      );
    } else if (mode === "owned") {
      primary = compareNullableNumbers(
        deckSortOwnedRatio(left, pages),
        deckSortOwnedRatio(right, pages),
        false,
      );
      if (primary === 0) {
        primary = compareNullableNumbers(
          Number(deckPageStats(left, pages).ownedQty) || 0,
          Number(deckPageStats(right, pages).ownedQty) || 0,
          false,
        );
      }
    } else if (mode === "year") {
      primary = compareNullableNumbers(deckSortYear(left), deckSortYear(right), false);
    } else if (mode === "name") {
      primary = deckSortName(left).localeCompare(deckSortName(right), undefined, {
        numeric: true,
        sensitivity: "base",
      });
    } else {
      primary = compareColorIdentities(
        deckColorIdentityFromPages(left, pages),
        deckColorIdentityFromPages(right, pages),
      );
    }
    if (primary !== 0) {
      return primary;
    }
    if (mode !== "name") {
      const nameDiff = deckSortName(left).localeCompare(deckSortName(right), undefined, {
        numeric: true,
        sensitivity: "base",
      });
      if (nameDiff !== 0) {
        return nameDiff;
      }
    }
    return String(left?.id || "").localeCompare(String(right?.id || ""), undefined, {
      numeric: true,
    });
  });
}

function deckSearchHaystack(deck, pages) {
  const parts = [
    deck?.name,
    deck?.label,
    deck?.slug,
  ];
  for (const card of deckCommandersFromPages(deck, pages)) {
    parts.push(card.cardName, card.card_name, card.name);
  }
  return parts.filter(Boolean).join(" ").toLowerCase();
}

/** Filter gallery decks by name / label / commander name substring. */
export function filterDecksForGallery(decks, pages, query) {
  const needle = String(query || "").trim().toLowerCase();
  if (!needle) {
    return decks;
  }
  return (decks || []).filter((deck) => deckSearchHaystack(deck, pages).includes(needle));
}

/** Route to a single deck's detail page. */
export function deckDetailRoute(deckId, query = {}) {
  return {
    name: "deck-detail",
    params: { deckId: String(deckId) },
    ...(Object.keys(query || {}).length ? { query } : {}),
  };
}

/**
 * Vertical browser sections.
 * groupBy "color" → favourites, then colour-identity groups with real combo names.
 * groupBy "none" → one flat list (still favourites-first via sort).
 */
export function buildDeckBrowserSections(
  decks,
  pages,
  query = "",
  { groupBy = "color", sortBy = "color" } = {},
) {
  const sorted = filterDecksForGallery(
    sortDecksForGallery(decks, pages, sortBy),
    pages,
    query,
  );
  const grouping = DECK_BROWSER_GROUP_OPTIONS.includes(groupBy) ? groupBy : "color";

  if (grouping === "none") {
    return sorted.length
      ? [{
          key: "all",
          label: "All decks",
          colors: null,
          decks: sorted,
        }]
      : [];
  }

  const favorites = sorted.filter((deck) => Boolean(deck.favorite));
  const others = sorted.filter((deck) => !deck.favorite);
  const sections = [];

  if (favorites.length) {
    sections.push({
      key: "favorites",
      label: "Favourites",
      colors: null,
      decks: favorites,
    });
  }

  let current = null;
  for (const deck of others) {
    const identity = deckColorIdentityFromPages(deck, pages);
    const group = deckGalleryColorGroup(identity);
    if (!current || current.key !== `color-${group.key}`) {
      current = {
        key: `color-${group.key}`,
        label: colorCombinationLabel(group.key),
        colors: group.colors,
        decks: [],
      };
      sections.push(current);
    }
    current.decks.push(deck);
  }

  return sections;
}

/**
 * Flat gallery rows: decks, favourite/colour dividers, and colour-pip markers
 * beside each colour group (mirrors set browser favourites + year markers).
 */
export function buildDeckGalleryItems(decks, pages, query = "") {
  const sorted = filterDecksForGallery(
    sortDecksForGallery(decks, pages),
    pages,
    query,
  );
  const favorites = sorted.filter((deck) => Boolean(deck.favorite));
  const others = sorted.filter((deck) => !deck.favorite);
  const items = [];

  for (const deck of favorites) {
    items.push({ type: "deck", deck, key: `deck-${deck.id}` });
  }
  if (favorites.length && others.length) {
    items.push({
      type: "separator",
      key: "favorites-separator",
      ariaLabel: "Favourite decks",
    });
  }

  let previousGroup = null;
  for (const deck of others) {
    const identity = deckColorIdentityFromPages(deck, pages);
    const group = deckGalleryColorGroup(identity);
    if (group.key !== previousGroup) {
      if (previousGroup != null) {
        items.push({
          type: "separator",
          key: `color-sep-${previousGroup}-${group.key}`,
          ariaLabel: group.key,
        });
      }
      items.push({
        type: "color",
        colors: group.colors,
        key: `color-${group.key}`,
      });
      previousGroup = group.key;
    }
    items.push({ type: "deck", deck, key: `deck-${deck.id}` });
  }

  return items;
}

export function getGalleryCommanders(cards) {
  return getCommanderCards(cards).slice(0, GALLERY_COMMANDER_COUNT);
}

export function getGalleryHighlights(cards) {
  return getTopValueCards(cards, GALLERY_TOP_CARD_COUNT);
}
