export const FINISH_NONFOIL = 0;
export const FINISH_FOIL = 1;
export const FINISH_ETCHED = 2;

export function normalizeFinish(value, defaultFinish = FINISH_NONFOIL) {
  if (value === null || value === undefined || value === "") {
    return defaultFinish;
  }
  const numeric = Number(value);
  if (Number.isInteger(numeric) && numeric >= 0 && numeric <= 2) {
    return numeric;
  }
  const text = String(value).trim().toLowerCase();
  if (text === "foil" || text === "1") {
    return FINISH_FOIL;
  }
  if (text === "etched" || text === "2") {
    return FINISH_ETCHED;
  }
  return FINISH_NONFOIL;
}

export const SURGE_FOIL_LABEL = "Surge foil";

export function cardIsSurgeFoil(card) {
  if (!card || typeof card !== "object") {
    return false;
  }
  const raw = card.isSurgeFoil ?? card.is_surge_foil ?? card.surgeFoil;
  if (raw === true || raw === 1 || raw === "1") {
    return true;
  }
  if (raw === false || raw === 0 || raw === "0" || raw == null || raw === "") {
    return false;
  }
  return Boolean(raw);
}

export function finishLabel(finish, options = null) {
  const normalized = normalizeFinish(finish);
  const surgeFoil =
    options === true
      ? true
      : Boolean(options?.surgeFoil ?? options?.isSurgeFoil ?? false);
  if (surgeFoil && normalized === FINISH_FOIL) {
    return SURGE_FOIL_LABEL;
  }
  switch (normalized) {
    case FINISH_FOIL:
      return "Foil";
    case FINISH_ETCHED:
      return "Etched";
    default:
      return "Non-foil";
  }
}

/** Finish label for a catalog/print card, using surge foil when known. */
export function cardFinishLabel(card, finish = null) {
  const resolved = finish == null ? cardFinish(card) : normalizeFinish(finish);
  return finishLabel(resolved, {
    surgeFoil: cardIsSurgeFoil(card) && resolved === FINISH_FOIL,
  });
}

export function cardFinish(card) {
  if (card?.finish !== undefined && card?.finish !== null && card?.finish !== "") {
    return normalizeFinish(card.finish);
  }
  return normalizeFinish(card?.foil);
}

export function cardRouteQuery(finish) {
  const normalized = normalizeFinish(finish);
  return normalized === FINISH_NONFOIL ? {} : { finish: String(normalized) };
}

export function displayNameWithFinish(name, finish) {
  const base = String(name || "").trim();
  if (!base) {
    return "";
  }
  const normalized = normalizeFinish(finish);
  if (normalized === FINISH_FOIL) {
    return `✨ ${base}`;
  }
  if (normalized === FINISH_ETCHED) {
    return `${base} (Etched)`;
  }
  return base;
}

export function cardDisplayName(card, finish = null) {
  const name = card?.name || card?.cardName || "";
  const resolvedFinish = finish == null ? cardFinish(card) : normalizeFinish(finish);
  return displayNameWithFinish(name, resolvedFinish);
}

export function marketValueForFinish(card, finish) {
  const normalized = normalizeFinish(finish);
  const finishValues = card?.finishValues;
  if (finishValues && typeof finishValues === "object") {
    const fromMap = finishValues[normalized] ?? finishValues[String(normalized)];
    if (fromMap != null && Number(fromMap) > 0) {
      return fromMap;
    }
  }
  if (normalizeFinish(card?.finish ?? card?.foil) === normalized) {
    const current = card?.currentValue ?? card?.current_value;
    if (current != null && Number(current) > 0) {
      return current;
    }
  }
  if (normalized === FINISH_FOIL) {
    return card?.currentValueFoil ?? card?.marketValueFoil ?? card?.market_value_foil;
  }
  if (normalized === FINISH_ETCHED) {
    return card?.currentValueEtched ?? card?.marketValueEtched ?? card?.market_value_etched;
  }
  return card?.currentValueNonfoil ?? card?.marketValue ?? card?.market_value;
}

export function finishHasPricing(card, finish) {
  if (!card) {
    return false;
  }
  const normalized = normalizeFinish(finish);
  const stored = marketValueForFinish(card, finish);
  if (stored != null && Number(stored) > 0) {
    return true;
  }
  const finishData = card.finishes?.[String(normalized)];
  const guide = finishData?.guidePrices;
  if (guide && Object.values(guide).some((value) => value != null && Number(value) > 0)) {
    return true;
  }
  if (normalizeFinish(card.finish ?? card.foil) === normalized) {
    const current = card.currentValue ?? card.current_value;
    if (current != null && Number(current) > 0) {
      return true;
    }
  }
  const finishValues = card.finishValues;
  if (finishValues?.[normalized] != null && Number(finishValues[normalized]) > 0) {
    return true;
  }
  return false;
}

export function hasFinish(card, finish) {
  return finishHasPricing(card, finish);
}

function catalogFinishFlag(card, finish) {
  if (!card) {
    return undefined;
  }
  const normalized = normalizeFinish(finish);
  if (normalized === FINISH_NONFOIL) {
    return card.hasNonfoil ?? card.has_nonfoil;
  }
  if (normalized === FINISH_FOIL) {
    return card.hasFoil ?? card.has_foil;
  }
  if (normalized === FINISH_ETCHED) {
    return card.hasEtched ?? card.has_etched;
  }
  return undefined;
}

export function cardHasCatalogFinish(card, finish) {
  return Boolean(catalogFinishFlag(card, finish));
}

/** True when Scryfall flags are present and say this finish does not exist. */
export function catalogDeniesFinish(card, finish) {
  const flag = catalogFinishFlag(card, finish);
  return flag === false || flag === 0 || flag === "0";
}

export function isFinishOwnedOnCard(card, finish) {
  if (!card) {
    return false;
  }
  const normalized = normalizeFinish(finish);
  const finishInfo = card.finishes?.[String(normalized)] ?? card.finishes?.[normalized];
  if (finishInfo) {
    if (Array.isArray(finishInfo.locations) && finishInfo.locations.length > 0) {
      return true;
    }
    if (finishInfo.owned) {
      return true;
    }
    if (finishInfo.purchaseValue != null) {
      return true;
    }
  }
  if (normalized === FINISH_NONFOIL && card.ownedNonfoil) {
    return true;
  }
  if (normalized === FINISH_FOIL && card.ownedFoil) {
    return true;
  }
  if (normalized === FINISH_ETCHED && card.ownedEtched) {
    return true;
  }
  if (normalized === FINISH_NONFOIL && card.purchaseValueNonfoil != null) {
    return true;
  }
  if (normalized === FINISH_FOIL && card.purchaseValueFoil != null) {
    return true;
  }
  if (normalized === FINISH_ETCHED && card.purchaseValueEtched != null) {
    return true;
  }
  if (normalizeFinish(card.finish ?? card.foil) === normalized && card.owned) {
    return true;
  }
  return false;
}

export function canManageFinish(card, finish) {
  if (isFinishOwnedOnCard(card, finish)) {
    return true;
  }
  // Explicit foil-only / nonfoil-only catalog flags beat stale market prices.
  if (catalogDeniesFinish(card, finish)) {
    return false;
  }
  return hasFinish(card, finish) || cardHasCatalogFinish(card, finish);
}

export function cardSupportsNonfoilFoilToggle(card) {
  if (!card) {
    return false;
  }
  const available = (card.availableFinishes || [])
    .map((value) => normalizeFinish(value));
  if (available.includes(FINISH_NONFOIL) && available.includes(FINISH_FOIL)) {
    return true;
  }
  return canManageFinish(card, FINISH_NONFOIL) && canManageFinish(card, FINISH_FOIL);
}
