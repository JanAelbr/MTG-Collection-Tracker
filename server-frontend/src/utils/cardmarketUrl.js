import { FINISH_ETCHED, FINISH_FOIL, FINISH_NONFOIL, cardFinishLabel } from "./finishes";

/** Drop Scryfall's attribution from a Cardmarket link without changing stored URLs. */
export function displayCardmarketUrl(value) {
  const text = String(value || "").trim();
  if (!text) {
    return "";
  }
  let parsed;
  try {
    parsed = new URL(text);
  } catch {
    return text;
  }
  const source = parsed.searchParams.get("utm_source");
  if (!source || source.toLowerCase() !== "scryfall") {
    return text;
  }
  parsed.searchParams.delete("utm_source");
  return parsed.toString();
}

function productDedupeKey(url) {
  const display = displayCardmarketUrl(url);
  if (!display) {
    return "";
  }
  try {
    const parsed = new URL(display);
    const productId = parsed.searchParams.get("idProduct");
    if (productId) {
      return `id:${productId}`;
    }
  } catch {
    /* fall through */
  }
  return `url:${display}`;
}

/**
 * Distinct Cardmarket product links for a card detail payload.
 * Prefer API `cardmarketLinks`; otherwise derive from per-finish / foil URLs.
 */
export function cardmarketLinksForCard(card) {
  if (!card || typeof card !== "object") {
    return [];
  }
  const fromApi = Array.isArray(card.cardmarketLinks) ? card.cardmarketLinks : null;
  if (fromApi?.length) {
    const seen = new Set();
    const links = [];
    for (const entry of fromApi) {
      const url = displayCardmarketUrl(entry?.url);
      if (!url) {
        continue;
      }
      const key = productDedupeKey(url);
      if (!key || seen.has(key)) {
        continue;
      }
      seen.add(key);
      const finish = entry.finish;
      links.push({
        finish,
        label: entry.label || cardFinishLabel(card, finish),
        url,
      });
    }
    return links;
  }

  const candidates = [];
  const finishes = card.finishes && typeof card.finishes === "object" ? card.finishes : null;
  if (finishes) {
    for (const finish of [FINISH_NONFOIL, FINISH_FOIL, FINISH_ETCHED]) {
      const info = finishes[String(finish)] || finishes[finish];
      if (!info) {
        continue;
      }
      candidates.push({
        finish,
        label: info.label || cardFinishLabel(card, finish),
        url: info.cardmarketUrl,
      });
    }
  } else {
    if (card.cardmarketUrlNonfoil || card.hasNonfoil !== false) {
      candidates.push({
        finish: FINISH_NONFOIL,
        label: cardFinishLabel(card, FINISH_NONFOIL),
        url: card.cardmarketUrlNonfoil || card.cardmarketUrl,
      });
    }
    if (card.cardmarketUrlFoil || card.hasFoil) {
      candidates.push({
        finish: FINISH_FOIL,
        label: cardFinishLabel(card, FINISH_FOIL),
        url: card.cardmarketUrlFoil,
      });
    }
  }

  const seen = new Set();
  const links = [];
  for (const entry of candidates) {
    const url = displayCardmarketUrl(entry.url);
    if (!url) {
      continue;
    }
    const key = productDedupeKey(url);
    if (!key || seen.has(key)) {
      continue;
    }
    seen.add(key);
    links.push({ ...entry, url });
  }
  return links;
}

export function cardmarketLinkCaption(link, { multiple = false } = {}) {
  if (!multiple) {
    return "View on Cardmarket";
  }
  const label = String(link?.label || "").trim();
  return label ? `Cardmarket · ${label}` : "View on Cardmarket";
}
