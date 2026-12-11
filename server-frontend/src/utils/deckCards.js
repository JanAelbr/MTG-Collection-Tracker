import { COLLECTION_TYPE_LABELS, COLLECTION_TYPE_ORDER } from "./collectionTypes";

export const DECK_COLOR_ORDER = ["W", "U", "B", "R", "G", "C"];

export const DECK_COLOR_LABELS = {
  W: "White",
  U: "Blue",
  B: "Black",
  R: "Red",
  G: "Green",
  C: "Colorless",
};

/** Official / common names for multicolor identities (keys in WUBRG order). */
export const COLOR_COMBINATION_NAMES = {
  WU: "Azorius",
  WB: "Orzhov",
  WR: "Boros",
  WG: "Selesnya",
  UB: "Dimir",
  UR: "Izzet",
  UG: "Simic",
  BR: "Rakdos",
  BG: "Golgari",
  RG: "Gruul",
  WUB: "Esper",
  WUR: "Jeskai",
  WUG: "Bant",
  WBR: "Mardu",
  WBG: "Abzan",
  WRG: "Naya",
  UBR: "Grixis",
  UBG: "Sultai",
  URG: "Temur",
  BRG: "Jund",
  WUBR: "Yore-Tiller",
  WUBG: "Glint-Eye",
  WURG: "Ink-Treader",
  WBRG: "Dune-Brood",
  UBRG: "Witch-Maw",
  WUBRG: "Five-color",
};

/**
 * Human label for a color-identity key (`"UB"`, `"C"`, …).
 * Multicolor uses guild/shard/wedge/Nephilim names when known.
 */
export function colorCombinationLabel(key) {
  const normalized = String(key || "").trim().toUpperCase().replace(/[^WUBRGC]/g, "");
  if (!normalized || normalized === "C") {
    return DECK_COLOR_LABELS.C;
  }
  const pips = [...new Set(
    normalized
      .split("")
      .filter((pip) => DECK_COLOR_ORDER.includes(pip) && pip !== "C"),
  )].sort((left, right) => DECK_COLOR_ORDER.indexOf(left) - DECK_COLOR_ORDER.indexOf(right));
  if (!pips.length) {
    return DECK_COLOR_LABELS.C;
  }
  if (pips.length === 1) {
    return DECK_COLOR_LABELS[pips[0]] || pips[0];
  }
  const comboKey = pips.join("");
  return COLOR_COMBINATION_NAMES[comboKey]
    || pips.map((pip) => DECK_COLOR_LABELS[pip] || pip).join(" / ");
}

const SECTION_ORDER = { commander: 0, main: 1, sideboard: 2 };

export function deckTypeIconType(source) {
  if (!source) {
    return "";
  }
  if (typeof source === "object") {
    if (source.kind === "type" && source.type) {
      return String(source.type).toLowerCase();
    }
    if (source.section === "commander") {
      return "commander";
    }
    if (source.section === "sideboard") {
      return "sideboard";
    }
    return "";
  }
  return String(source).toLowerCase();
}

export function deckTypeLabel(type) {
  if (!type) {
    return "Unknown";
  }
  const normalized = String(type).toLowerCase();
  return COLLECTION_TYPE_LABELS[normalized]
    || normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

export function deckTypeHeadingLabel(type) {
  return deckTypeLabel(type).toUpperCase();
}

export function countDeckCards(cards) {
  return (cards || []).reduce((sum, card) => sum + (Number(card.qty) || 0), 0);
}

export function deckTypeCounts(cards) {
  const counts = new Map();
  for (const card of cards || []) {
    const type = cardTypeGroup(card);
    if (!type) {
      continue;
    }
    counts.set(type, (counts.get(type) || 0) + (Number(card.qty) || 0));
  }
  return counts;
}

export function formatDeckGroupHeading(group) {
  const count = group.count ?? countDeckCards(group.cards);
  if (group.kind === "type") {
    return `${deckTypeHeadingLabel(group.type)} (${count})`;
  }
  return `${group.label} (${count})`;
}

export function cardTypeGroup(card) {
  return String(card?.cardType || "").toLowerCase();
}

function deckTypeSortIndex(type) {
  const index = COLLECTION_TYPE_ORDER.indexOf(type);
  return index === -1 ? 999 : index;
}

export function collectDeckCardTypes(cards) {
  const types = new Set();
  for (const card of cards || []) {
    const type = cardTypeGroup(card);
    if (type) {
      types.add(type);
    }
  }
  return [...types].sort((left, right) => {
    const sortDiff = deckTypeSortIndex(left) - deckTypeSortIndex(right);
    if (sortDiff !== 0) {
      return sortDiff;
    }
    return left.localeCompare(right);
  });
}

export function cardMatchesColorFilter(card, selectedColors, { mode = "exact" } = {}) {
  if (!selectedColors?.length) {
    return true;
  }
  if (mode === "includes") {
    const colors = card?.colors || [];
    if (selectedColors.includes("C") && colors.length === 0) {
      return true;
    }
    return selectedColors.some((color) => color !== "C" && colors.includes(color));
  }
  const identity = [
    ...new Set(
      (card?.colorIdentity?.length ? card.colorIdentity : (card?.colors || []))
        .map((color) => String(color || "").toUpperCase())
        .filter((color) => color === "W" || color === "U" || color === "B" || color === "R" || color === "G"),
    ),
  ].sort();
  const wantsColorless = selectedColors.includes("C");
  const pipFilters = [
    ...new Set(
      selectedColors.filter(
        (color) => color === "W" || color === "U" || color === "B" || color === "R" || color === "G",
      ),
    ),
  ].sort();
  if (wantsColorless && !pipFilters.length) {
    return identity.length === 0;
  }
  if (!pipFilters.length) {
    return true;
  }
  if (identity.length !== pipFilters.length) {
    return false;
  }
  return identity.every((color, index) => color === pipFilters[index]);
}

/** True when card color identity is a subset of the commander's (empty card identity always ok). */
export function cardWithinColorIdentity(card, allowedIdentity) {
  if (allowedIdentity == null) {
    return true;
  }
  const allowed = new Set(
    (allowedIdentity || [])
      .map((color) => String(color || "").toUpperCase())
      .filter((color) => "WUBRG".includes(color)),
  );
  const identity = [
    ...new Set(
      (card?.colorIdentity?.length ? card.colorIdentity : (card?.colors || []))
        .map((color) => String(color || "").toUpperCase())
        .filter((color) => "WUBRG".includes(color)),
    ),
  ];
  if (!identity.length) {
    return true;
  }
  return identity.every((color) => allowed.has(color));
}

/** Color pips allowed in a deck: commander colors plus colorless. null → all. */
export function visibleColorPipsForIdentity(allowedIdentity) {
  if (allowedIdentity == null) {
    return [...DECK_COLOR_ORDER];
  }
  const allowed = new Set(
    (allowedIdentity || [])
      .map((color) => String(color || "").toUpperCase())
      .filter((color) => "WUBRG".includes(color)),
  );
  return DECK_COLOR_ORDER.filter((color) => color === "C" || allowed.has(color));
}

export function cardMatchesTypeFilter(card, typeFilter) {
  if (!typeFilter || typeFilter === "all") {
    return true;
  }
  return cardTypeGroup(card) === typeFilter;
}

export function cardMatchesDeckSearchQuery(card, searchQuery) {
  const query = String(searchQuery || "").trim().toLowerCase();
  if (!query) {
    return true;
  }
  const name = String(card?.cardName || card?.name || "").toLowerCase();
  const setCode = String(card?.setCode || card?.set_code || "").toLowerCase();
  const number = String(card?.collectorNumber ?? card?.collector_number ?? "").toLowerCase();
  const padded = number.padStart(3, "0");
  const typeLine = String(card?.typeLine || card?.type_line || "").toLowerCase();
  const cardType = String(card?.cardType || card?.card_type || "").toLowerCase();
  const typeGroup = String(cardTypeGroup(card) || "").toLowerCase();
  const typeLabel = String(deckTypeLabel(cardTypeGroup(card)) || "").toLowerCase();
  return (
    name.includes(query)
    || setCode.includes(query)
    || number.includes(query)
    || padded.includes(query)
    || typeLine.includes(query)
    || cardType.includes(query)
    || typeGroup.includes(query)
    || typeLabel.includes(query)
    || `#${number}`.includes(query)
    || `#${padded}`.includes(query)
  );
}

function compareNames(left, right) {
  return String(left?.cardName || "").localeCompare(String(right?.cardName || ""));
}

function typeSortIndex(card) {
  return deckTypeSortIndex(cardTypeGroup(card));
}

function colorSortKey(card) {
  const colors = card?.colors || [];
  if (!colors.length) {
    return DECK_COLOR_ORDER.indexOf("C");
  }
  return Math.min(...colors.map((color) => {
    const index = DECK_COLOR_ORDER.indexOf(color);
    return index === -1 ? 99 : index;
  }));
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

function compareText(left, right, ascending = true) {
  const diff = String(left || "").localeCompare(String(right || ""), undefined, {
    numeric: true,
    sensitivity: "base",
  });
  return ascending ? diff : -diff;
}

const RARITY_RANK = {
  common: 1,
  uncommon: 2,
  rare: 3,
  mythic: 4,
  special: 5,
  bonus: 6,
};

export function sortDeckCards(cards, sortBy, sortDir = null) {
  const sorted = [...(cards || [])];
  const defaultDesc = sortBy === "value" || sortBy === "qty" || sortBy === "profit" || sortBy === "owned";
  const ascending = (sortDir || (defaultDesc ? "desc" : "asc")) === "asc";
  sorted.sort((left, right) => {
    let primary = 0;
    if (sortBy === "value") {
      primary = compareNullableNumbers(left.currentValue, right.currentValue, ascending);
    } else if (sortBy === "unitValue") {
      primary = compareNullableNumbers(left.unitValue, right.unitValue, ascending);
    } else if (sortBy === "type") {
      primary = typeSortIndex(left) - typeSortIndex(right);
      if (!ascending) {
        primary = -primary;
      }
    } else if (sortBy === "color") {
      primary = colorSortKey(left) - colorSortKey(right);
      if (!ascending) {
        primary = -primary;
      }
    } else if (sortBy === "cmc") {
      primary = compareNullableNumbers(left.cmc, right.cmc, ascending);
    } else if (sortBy === "qty") {
      primary = compareNullableNumbers(left.qty, right.qty, ascending);
    } else if (sortBy === "owned") {
      primary = compareNullableNumbers(left.ownedQty, right.ownedQty, ascending);
    } else if (sortBy === "set") {
      primary = compareText(left.setCode, right.setCode, ascending);
      if (primary === 0) {
        primary = compareText(left.collectorNumber, right.collectorNumber, ascending);
      }
    } else if (sortBy === "finish") {
      primary = compareNullableNumbers(left.finish ?? left.foil, right.finish ?? right.foil, ascending);
    } else if (sortBy === "rarity") {
      primary = compareNullableNumbers(
        RARITY_RANK[String(left.rarity || "").toLowerCase()] || 0,
        RARITY_RANK[String(right.rarity || "").toLowerCase()] || 0,
        ascending,
      );
    } else if (sortBy === "artStyle") {
      primary = compareText(left.artStyle, right.artStyle, ascending);
    } else if (sortBy === "profit") {
      primary = compareNullableNumbers(left.profitLoss, right.profitLoss, ascending);
    } else if (sortBy === "bought") {
      primary = compareNullableNumbers(left.purchaseValue, right.purchaseValue, ascending);
    } else if (sortBy === "name") {
      primary = compareNames(left, right);
      if (!ascending) {
        primary = -primary;
      }
    }
    if (primary !== 0) {
      return primary;
    }
    return compareNames(left, right);
  });
  return sorted;
}

export function isDeckCardMissing(card) {
  const qty = Number(card?.qty) || 0;
  if (qty <= 0) {
    return false;
  }
  const ownedQty = Number(card?.ownedQty);
  if (!Number.isNaN(ownedQty)) {
    return ownedQty < qty;
  }
  return qty > 0 && !card?.owned;
}

export function cardMatchesOwnershipFilter(card, ownershipFilter = "all") {
  if (!ownershipFilter || ownershipFilter === "all") {
    return true;
  }
  const missing = isDeckCardMissing(card);
  if (ownershipFilter === "missing") {
    return missing;
  }
  if (ownershipFilter === "owned") {
    return !missing;
  }
  return true;
}

export function filterDeckCards(cards, {
  searchQuery = "",
  typeFilter = "all",
  colorFilters = [],
  ownershipFilter = "all",
} = {}) {
  return (cards || []).filter(
    (card) => cardMatchesDeckSearchQuery(card, searchQuery)
      && cardMatchesTypeFilter(card, typeFilter)
      && cardMatchesColorFilter(card, colorFilters, { mode: "includes" })
      && cardMatchesOwnershipFilter(card, ownershipFilter),
  );
}

export function splitCommanderCards(cards) {
  const commanders = [];
  const deckCards = [];
  for (const card of cards || []) {
    if (card.section === "commander") {
      commanders.push(card);
    } else {
      deckCards.push(card);
    }
  }
  return { commanders, deckCards };
}

/** Combined WUBRG identity from commander cards. Returns null when there are no commanders. */
export function commanderColorIdentity(commanders) {
  if (!commanders?.length) {
    return null;
  }
  const order = "WUBRG";
  const colors = new Set();
  for (const card of commanders) {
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

function typeGroupsForSection(section, sectionCards, sortBy = "name", sortDir = null) {
  const present = new Set();
  for (const card of sectionCards || []) {
    const type = cardTypeGroup(card);
    if (type) {
      present.add(type);
    }
  }
  const types = [...COLLECTION_TYPE_ORDER];
  for (const type of [...present].sort((left, right) => {
    const sortDiff = deckTypeSortIndex(left) - deckTypeSortIndex(right);
    if (sortDiff !== 0) {
      return sortDiff;
    }
    return left.localeCompare(right);
  })) {
    if (!types.includes(type)) {
      types.push(type);
    }
  }
  return types.map((type) => {
    const typeCards = (sectionCards || []).filter((card) => cardTypeGroup(card) === type);
    return {
      key: `${section}-${type}`,
      kind: "type",
      section,
      type,
      label: deckTypeLabel(type),
      count: countDeckCards(typeCards),
      cards: sortDeckCards(typeCards, sortBy, sortDir),
    };
  });
}

export function buildEmptyDeckCardGroups(section = "main") {
  const sectionLabel = section === "sideboard" ? "Sideboard" : "Main deck";
  return [
    {
      key: `section-${section}`,
      kind: "section",
      section,
      label: sectionLabel,
      cards: [],
    },
    ...typeGroupsForSection(section, [], "name"),
  ];
}

export function buildDeckCardGroups(cards, sortBy = "name", sortDir = null) {
  const bySection = new Map();
  for (const card of cards || []) {
    const section = card.section || "main";
    if (!bySection.has(section)) {
      bySection.set(section, []);
    }
    bySection.get(section).push(card);
  }

  const groups = [];
  for (const section of [...bySection.keys()].sort(
    (left, right) => (SECTION_ORDER[left] ?? 99) - (SECTION_ORDER[right] ?? 99),
  )) {
    const sectionCards = bySection.get(section) || [];
    if (!sectionCards.length) {
      continue;
    }

    if (section === "commander") {
      groups.push({
        key: `section-${section}`,
        kind: "section",
        section,
        label: "Commander",
        count: countDeckCards(sectionCards),
        cards: sortDeckCards(sectionCards, sortBy, sortDir),
      });
      continue;
    }

    const sectionLabel = section === "sideboard" ? "Sideboard" : "Main deck";
    groups.push({
      key: `section-${section}`,
      kind: "section",
      section,
      label: sectionLabel,
      count: countDeckCards(sectionCards),
      cards: [],
    });

    groups.push(...typeGroupsForSection(section, sectionCards, sortBy, sortDir));
  }

  return groups;
}

export function flattenGroupedDeckCards(groups) {
  const rows = [];
  for (const group of groups || []) {
    if (group.kind === "section" && group.cards?.length) {
      rows.push({ kind: "heading", group });
      for (const card of group.cards) {
        rows.push({ kind: "card", card, group });
      }
      continue;
    }
    if (group.kind === "type") {
      rows.push({ kind: "heading", group });
      for (const card of group.cards) {
        rows.push({ kind: "card", card, group });
      }
    }
  }
  return rows;
}
