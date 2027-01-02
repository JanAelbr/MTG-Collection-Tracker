import { describe, expect, it } from "vitest";
import {
  aggregateArtStyleMovers,
  cardsForArtStyle,
  cardsForMoveDirection,
  compareCardsByAbsoluteChange,
  cardsForDeckPrints,
  changeMoveCounts,
  deckImpactRows,
  deckImpactTotals,
  deckUnchangedCount,
  cardsForDayMetric,
  collectPriceSyncCards,
  collectPriceSyncStyleRows,
  firstPriceSyncCards,
  favoriteArtStyleDayRows,
  familySetCounts,
  favoriteSetDayRows,
  favoriteSetsDayTotal,
  splitFavoriteSets,
  sortRowsByAbsDelta,
  favoriteCardDayRows,
  homeAvg1DayCards,
  homeCardPrices,
  moverRowToTileCard,
  priceChangeStrength,
  priceChangeStyle,
  priceChangeTinted,
  rankHomeMoverRows,
  rankMoverRows,
  signedDayChange,
} from "./priceSyncMovers";

describe("cardsForDayMetric", () => {
  const cards = [
    {
      collectorNumber: "1",
      previous: 10,
      current: 12,
      delta: 2,
      percent: 20,
      avg1Previous: 4,
      avg1Current: 3,
      avg1Delta: -1,
    },
    {
      collectorNumber: "2",
      previous: 5,
      current: 5,
      delta: 0,
      percent: 0,
      avg1Previous: 2,
      avg1Current: 2.5,
      avg1Delta: 0.5,
    },
  ];

  it("keeps Trend diffs by default", () => {
    expect(cardsForDayMetric(cards, "trend").map((card) => card.delta)).toEqual([2, 0]);
  });

  it("maps Avg 1 day diffs onto previous, current, and delta", () => {
    const mapped = cardsForDayMetric(cards, "avg1");
    expect(mapped[0]).toMatchObject({ previous: 4, current: 3, delta: -1, percent: -25 });
    expect(mapped[1]).toMatchObject({ previous: 2, current: 2.5, delta: 0.5, percent: 25 });
  });
});

describe("Home price comparisons", () => {
  const sync = {
    setCode: "LTR",
    collectorNumber: "1",
    finishId: 0,
    previous: 100,
    current: 98,
    delta: -2,
    avg1Previous: 96,
    avg1Current: 110,
    avg1Delta: 14,
  };

  it("uses the current prices for the gap and the sync for the price moves", () => {
    const quotes = { valuesByStrategy: { trend: 105, avg1: 115, low: 95 } };
    expect(homeCardPrices(sync, quotes)).toMatchObject({
      trend: { price: 105, delta: -2 },
      avg1: { price: 115, delta: 14 },
      gap: 10,
      primary: "avg1",
    });
    expect(homeCardPrices(sync).gap).toBe(12);
  });

  it("does not fill missing live quotes from an older snapshot", () => {
    expect(homeCardPrices(sync, { valuesByStrategy: { trend: 100, avg1: null } })).toMatchObject({
      trend: { price: 100 },
      avg1: { price: null, delta: 14 },
      gap: null,
    });
    expect(homeCardPrices(sync, { valuesByStrategy: { trend: null, avg1: null } }).gap).toBeNull();
    expect(homeCardPrices({ previous: 8, current: 9, delta: 1 })).toMatchObject({
      trend: { price: 9, delta: 1 },
      avg1: { price: null, delta: null },
      gap: null,
    });
  });

  it("keeps unchanged favourites, including those with a persistent price gap", () => {
    const owned = { setCode: "LTR", collectorNumber: "2", finish: 0 };
    const rows = favoriteCardDayRows([
      { ...owned, collectorNumber: "1" },
      { ...owned, valuesByStrategy: { trend: 12, avg1: 10 } },
      { ...owned, collectorNumber: "3", currentValue: 5 },
    ], [sync], { dualMetric: true });

    expect(rows.map((row) => row.delta)).toEqual([14, 0, 0]);
    expect(rows.map((row) => row.homePrices.gap)).toEqual([12, -2, null]);
    expect(rows[2].homePrices.fallback).toBe(5);
  });

  it("ranks each finish once by the biggest move, keeping opposite moves visible", () => {
    const { risers, fallers } = rankHomeMoverRows([
      sync,
      { ...sync },
      { ...sync, finishId: 1, avg1Current: 98, avg1Delta: 2 },
      { ...sync, collectorNumber: "2", delta: 0, avg1Delta: 0 },
      { ...sync, collectorNumber: "3", current: 0, delta: -100, avg1Current: null },
      { ...sync, collectorNumber: "4", previous: 98, delta: 0 },
    ]);
    expect(risers.map((row) => row.id)).toEqual(["LTR|1|0", "LTR|4|0"]);
    expect(risers[0].homePrices.trend.delta).toBe(-2);
    expect(fallers.map((row) => row.id)).toEqual(["LTR|3|0", "LTR|1|1"]);
    expect(fallers[1].homePrices.primary).toBe("trend");
  });

  it("uses only comparable Avg 1 day rows for group totals, without a Trend substitute", () => {
    const rows = homeAvg1DayCards([
      sync,
      { ...sync, collectorNumber: "2", avg1Previous: null, avg1Delta: 0 },
      { ...sync, collectorNumber: "3", avg1Current: 96, avg1Delta: 0 },
      { ...sync, collectorNumber: "4", avg1Current: 91, avg1Delta: -5 },
    ]);
    expect(rows.map((row) => row.collectorNumber)).toEqual(["1", "3", "4"]);
    expect(signedDayChange(rows)).toMatchObject({ up: 14, down: -5, delta: 9 });
  });
});

describe("aggregateArtStyleMovers", () => {
  it("groups card moves by set and art style", () => {
    const styles = aggregateArtStyleMovers([
      {
        setCode: "LTR",
        artStyle: "Showcase",
        previous: 10,
        current: 16,
        delta: 6,
      },
      {
        setCode: "LTR",
        artStyle: "Showcase",
        previous: 4,
        current: 2,
        delta: -2,
      },
      {
        setCode: "MOM",
        artStyle: "Regular",
        previous: 8,
        current: 8.2,
        delta: 0.2,
      },
    ]);
    expect(styles).toHaveLength(2);
    expect(styles[0].artStyle).toBe("Showcase");
    expect(styles[0].delta).toBe(4);
    expect(styles[1].artStyle).toBe("Regular");
    expect(styles[1].delta).toBeCloseTo(0.2);
  });

  it("can total only the risers or only the fallers in an art style", () => {
    const cards = [
      {
        setCode: "LTR",
        artStyle: "Showcase",
        previous: 10,
        current: 16,
        delta: 6,
      },
      {
        setCode: "LTR",
        artStyle: "Showcase",
        previous: 4,
        current: 2,
        delta: -2,
      },
    ];
    expect(aggregateArtStyleMovers(cards, { direction: "up" })).toEqual([
      expect.objectContaining({ artStyle: "Showcase", previous: 10, current: 16, delta: 6 }),
    ]);
    expect(aggregateArtStyleMovers(cards, { direction: "down" })).toEqual([
      expect.objectContaining({ artStyle: "Showcase", previous: 4, current: 2, delta: -2 }),
    ]);
  });
});

describe("cardsForMoveDirection", () => {
  it("keeps only rising or only falling cards", () => {
    const cards = [
      { label: "up", delta: 1.2 },
      { label: "down", delta: -0.4 },
      { label: "flat", delta: 0 },
    ];
    expect(cardsForMoveDirection(cards, "up").map((card) => card.label)).toEqual(["up"]);
    expect(cardsForMoveDirection(cards, "down").map((card) => card.label)).toEqual(["down"]);
  });
});

describe("compareCardsByAbsoluteChange", () => {
  it("orders cards by absolute euro change, largest first", () => {
    const cards = [
      { label: "small-up", delta: 1.2, percent: 4 },
      { label: "big-down", delta: -8.5, percent: -3 },
      { label: "mid-up", delta: 4, percent: 20 },
    ];
    expect([...cards].sort(compareCardsByAbsoluteChange).map((card) => card.label)).toEqual([
      "big-down",
      "mid-up",
      "small-up",
    ]);
  });
});

describe("cardsForArtStyle", () => {
  it("filters card rows for one art style", () => {
    const cards = [
      { setCode: "LTR", artStyle: "Showcase", collectorNumber: "1", label: "A" },
      { setCode: "LTR", artStyle: "Regular", collectorNumber: "2", label: "B" },
      { setCode: "LTR", artStyle: "Showcase", label: "style total" },
    ];
    expect(cardsForArtStyle(cards, { setCode: "ltr", artStyle: "Showcase" })).toEqual([
      cards[0],
    ]);
  });
});

describe("firstPriceSyncCards", () => {
  it("skips empty status cards and uses the completed outcome", () => {
    const moved = [{ setCode: "LTR", collectorNumber: "1", previous: 2, current: 5 }];
    expect(firstPriceSyncCards(
      { cards: [] },
      { cards: [], lastSync: { cards: [] } },
      { cards: moved },
    )).toEqual(moved);
  });
});

describe("collectPriceSyncCards", () => {
  it("ignores art-style totals when collecting cards", () => {
    expect(collectPriceSyncCards({
      cards: [
        { setCode: "LTR", artStyle: "Showcase", collectorNumber: "1", label: "A" },
        { setCode: "LTR", artStyle: "Showcase", label: "style total" },
      ],
    })).toEqual([
      { setCode: "LTR", artStyle: "Showcase", collectorNumber: "1", label: "A" },
    ]);
  });
});

describe("collectPriceSyncStyleRows", () => {
  it("builds art styles from stored card diffs only", () => {
    const rows = collectPriceSyncStyleRows({
      cards: [
        {
          setCode: "LTR",
          artStyle: "Showcase",
          collectorNumber: "1",
          previous: 10,
          current: 16,
        },
      ],
      movers: {
        absolute: {
          risers: [{ id: "LTR|Poster", setCode: "LTR", artStyle: "Poster", delta: 37 }],
          fallers: [],
        },
      },
    });
    expect(rows).toHaveLength(1);
    expect(rows[0].artStyle).toBe("Showcase");
    expect(rows[0].delta).toBe(6);
  });
});

describe("moverRowToTileCard", () => {
  it("maps a stored card diff onto a collection tile card", () => {
    const card = moverRowToTileCard({
      name: "Gandalf",
      label: "Gandalf (Foil)",
      setCode: "ltr",
      collectorNumber: "1",
      finish: "Foil",
      imageUri: "https://example.com/gandalf.jpg",
    });
    expect(card).toEqual({
      name: "Gandalf",
      cardName: "Gandalf",
      setCode: "LTR",
      collectorNumber: "1",
      imageUri: "https://example.com/gandalf.jpg",
      finish: "Foil",
      owned: true,
      ownedQty: 1,
    });
  });
});

describe("cardsForDeckPrints", () => {
  it("keeps sync rows for owned deck prints and ignores the rest", () => {
    const cards = [
      { setCode: "LTR", collectorNumber: "10", finishId: 0, delta: 0.5, name: "Sol Ring" },
      { setCode: "LTR", collectorNumber: "11", finishId: 1, delta: -0.2, name: "Arcane Signet" },
      { setCode: "MH3", collectorNumber: "1", finishId: 0, delta: 1, name: "Other" },
    ];
    const prints = [
      { setCode: "ltr", collectorNumber: "10", finish: 0, ownedQty: 1 },
    ];
    expect(cardsForDeckPrints(cards, prints)).toEqual([
      expect.objectContaining({ name: "Sol Ring", ownedQty: 1 }),
    ]);
  });

  it("scales a print's move by the copies the deck owns", () => {
    const rows = deckImpactRows(
      [{
        setCode: "LTR",
        collectorNumber: "10",
        finishId: 0,
        previous: 1,
        current: 1.5,
        delta: 0.5,
        name: "Sol Ring",
      }],
      [{ setCode: "LTR", collectorNumber: "10", finish: 0, ownedQty: 2 }],
    );
    expect(rows).toEqual([
      expect.objectContaining({
        name: "Sol Ring",
        ownedQty: 2,
        unitDelta: 0.5,
        previous: 1,
        current: 1.5,
        delta: 1,
      }),
    ]);
    expect(deckImpactTotals(rows)).toEqual({ up: 1, down: 0, delta: 1 });
  });

  it("counts prints that did not move", () => {
    const prints = [
      { setCode: "LTR", collectorNumber: "10", finish: 0 },
      { setCode: "LTR", collectorNumber: "11", finish: 0 },
      { setCode: "LTR", collectorNumber: "12", finish: 0 },
    ];
    const rows = [
      { setCode: "LTR", collectorNumber: "10", finishId: 0, delta: 0.5 },
      { setCode: "LTR", collectorNumber: "11", finishId: 0, delta: -0.2 },
    ];
    expect(changeMoveCounts(rows)).toMatchObject({ upCount: 1, downCount: 1 });
    expect(deckUnchangedCount(prints, rows)).toBe(1);
  });
});

describe("signedDayChange", () => {
  it("splits owned risers and fallers for the day", () => {
    expect(signedDayChange([
      { previous: 10, current: 16, delta: 6 },
      { previous: 8, current: 5, delta: -3 },
    ])).toEqual({
      up: 6,
      down: -3,
      previous: 18,
      current: 21,
      delta: 3,
    });
  });
});

describe("familySetCounts", () => {
  it("sums owned and catalog counts across the visible family", () => {
    const counts = familySetCounts(
      ["LTR", "LTC"],
      [
        { setCode: "LTR", ownedCount: 831, catalogCount: 834 },
        { setCode: "LTC", ownedCount: 40, catalogCount: 50 },
        { setCode: "TLTR", ownedCount: 9, catalogCount: 9 },
      ],
    );
    expect(counts).toEqual({ ownedCount: 871, catalogCount: 884 });
  });
});

describe("favoriteSetDayRows", () => {
  it("sums owned movers for one favourite set", () => {
    const rows = favoriteSetDayRows(
      [{ setCode: "ltr", label: "The Lord of the Rings (LTR)" }],
      [
        { setCode: "LTR", collectorNumber: "1", previous: 10, current: 16, delta: 6 },
        { setCode: "LTR", collectorNumber: "2", previous: 8, current: 5, delta: -3 },
        { setCode: "MOM", collectorNumber: "3", previous: 4, current: 9, delta: 5 },
      ],
    );
    expect(rows).toHaveLength(1);
    expect(rows[0].setCode).toBe("LTR");
    expect(rows[0].up).toBe(6);
    expect(rows[0].down).toBe(-3);
    expect(rows[0].upCount).toBe(1);
    expect(rows[0].downCount).toBe(1);
    expect(rows[0].memberCodes).toEqual(["LTR"]);
  });

  it("counts only that set and leaves family siblings out", () => {
    const rows = favoriteSetDayRows(
      [{ setCode: "LTR" }],
      [
        { setCode: "LTR", collectorNumber: "1", previous: 10, current: 16, delta: 6 },
        { setCode: "LTC", collectorNumber: "2", previous: 8, current: 5, delta: -3 },
      ],
    );
    expect(rows[0].memberCodes).toEqual(["LTR"]);
    expect(rows[0].up).toBe(6);
    expect(rows[0].down).toBe(0);
  });
});

describe("splitFavoriteSets", () => {
  const catalogSets = [
    { setCode: "LTR", label: "The Lord of the Rings (LTR)", setType: "draft_innovation", familyRoot: "LTR", familyMembers: ["LTR", "LTC", "TLTR", "PLTR"], ownedCount: 831, catalogCount: 834 },
    { setCode: "LTC", label: "Tales of Middle-earth Commander (LTC)", setType: "commander", familyRoot: "LTR", familyMembers: ["LTR", "LTC", "TLTR", "PLTR"], ownedCount: 558, catalogCount: 558 },
    { setCode: "TLTR", label: "Tales of Middle-earth Tokens (TLTR)", setType: "token", familyRoot: "LTR", familyMembers: ["LTR", "LTC", "TLTR", "PLTR"], ownedCount: 25, catalogCount: 25 },
    { setCode: "FDC", label: "Foundations Commander (FDC)", setType: "commander", familyRoot: "FDN", familyMembers: ["FDN", "FDC"], ownedCount: 0, catalogCount: 319 },
    { setCode: "FDN", label: "Foundations (FDN)", setType: "core", familyRoot: "FDN", familyMembers: ["FDN", "FDC"], ownedCount: 195, catalogCount: 771 },
    { setCode: "HOB", label: "The Hobbit (HOB)", setType: "expansion", familyRoot: "HOB", familyMembers: ["HOB", "THOB", "HOC"], ownedCount: 282, catalogCount: 321 },
    { setCode: "HOC", label: "The Hobbit Eternal (HOC)", setType: "eternal", familyRoot: "HOB", familyMembers: ["HOB", "THOB", "HOC"], ownedCount: 34, catalogCount: 158 },
    { setCode: "THOB", label: "The Hobbit Tokens (THOB)", setType: "token", familyRoot: "HOB", familyMembers: ["HOB", "THOB", "HOC"], ownedCount: 0, catalogCount: 15 },
  ];

  it("splits a favourited family into visible member sets", () => {
    const rows = splitFavoriteSets(
      [{ setCode: "LTR", familyRoot: "LTR", familyMembers: ["LTR", "LTC", "TLTR", "PLTR"] }],
      catalogSets,
    );
    expect(rows.map((row) => row.setCode)).toEqual(["LTR", "LTC"]);
    expect(rows[0].ownedCount).toBe(831);
    expect(rows[1].ownedCount).toBe(558);
  });

  it("keeps Hobbit and Hobbit Eternal as separate rows even when both are favourites", () => {
    const rows = splitFavoriteSets(
      [
        { setCode: "HOB", familyRoot: "HOB", familyMembers: ["HOB", "THOB", "HOC"] },
        { setCode: "HOC", familyRoot: "HOB", familyMembers: ["HOB", "THOB", "HOC"] },
      ],
      catalogSets,
    );
    expect(rows.map((row) => row.setCode)).toEqual(["HOB", "HOC"]);
    expect(rows[0].catalogCount).toBe(321);
    expect(rows[1].catalogCount).toBe(158);
  });

  it("skips unowned family siblings that were not favourited", () => {
    const rows = splitFavoriteSets(
      [{ setCode: "FDN", familyRoot: "FDN", familyMembers: ["FDN", "FDC"] }],
      catalogSets,
    );
    expect(rows.map((row) => row.setCode)).toEqual(["FDN"]);
  });

  it("includes hidden subsets when that setting is on", () => {
    const rows = splitFavoriteSets(
      [{ setCode: "LTR", familyRoot: "LTR", familyMembers: ["LTR", "LTC", "TLTR", "PLTR"] }],
      catalogSets,
      { includeHiddenSubsets: true },
    );
    expect(rows.map((row) => row.setCode)).toEqual(["LTR", "LTC", "TLTR"]);
  });
});

describe("sortRowsByAbsDelta", () => {
  it("orders rows by absolute gain or loss, largest first", () => {
    const rows = sortRowsByAbsDelta([
      { setCode: "LTR", delta: 2.82 },
      { setCode: "IKO", delta: -1.64 },
      { setCode: "LTC", delta: 5.95 },
      { setCode: "NEC", delta: -0.04 },
      { setCode: "MH2", delta: 0 },
    ]);
    expect(rows.map((row) => row.setCode)).toEqual(["LTC", "LTR", "IKO", "NEC", "MH2"]);
  });
});

describe("favoriteSetsDayTotal", () => {
  it("sums each owned card once when favourite sets share a family", () => {
    const total = favoriteSetsDayTotal(
      [
        { setCode: "LTR", memberCodes: ["LTR", "LTC"] },
        { setCode: "LTC", memberCodes: ["LTR", "LTC"] },
      ],
      [
        { setCode: "LTR", collectorNumber: "1", finish: 0, previous: 1, current: 3, delta: 2 },
        { setCode: "LTC", collectorNumber: "2", finish: 0, previous: 5, current: 4, delta: -1 },
        { setCode: "LTR", collectorNumber: "1", finish: 0, previous: 1, current: 3, delta: 2 },
        { setCode: "MOM", collectorNumber: "3", finish: 0, previous: 2, current: 9, delta: 7 },
      ],
    );
    expect(total.up).toBe(2);
    expect(total.down).toBe(-1);
    expect(total.delta).toBe(1);
  });
});

describe("favoriteArtStyleDayRows", () => {
  it("builds a +/− tile per favourite art style", () => {
    const rows = favoriteArtStyleDayRows(
      [{ setCode: "LTR", artStyle: "Showcase" }],
      [
        { setCode: "LTR", artStyle: "Showcase", collectorNumber: "1", previous: 10, current: 16, delta: 6 },
        { setCode: "LTR", artStyle: "Showcase", collectorNumber: "2", previous: 4, current: 2, delta: -2 },
        { setCode: "LTR", artStyle: "Regular", collectorNumber: "3", previous: 8, current: 20, delta: 12 },
      ],
    );
    expect(rows).toHaveLength(1);
    expect(rows[0].up).toBe(6);
    expect(rows[0].down).toBe(-2);
  });
});

describe("favoriteCardDayRows", () => {
  it("matches last-sync owned diffs onto favourite cards", () => {
    const rows = favoriteCardDayRows(
      [{
        setCode: "LTR",
        collectorNumber: "1",
        finish: 0,
        name: "Gandalf",
        cardmarketUrl: "https://www.cardmarket.com/en/Magic/Products?idProduct=1",
      }],
      [{
        setCode: "LTR",
        collectorNumber: "1",
        finishId: 0,
        previous: 11,
        current: 18,
        delta: 7,
        imageUri: "https://example.com/g.jpg",
      }],
    );
    expect(rows).toHaveLength(1);
    expect(rows[0].up).toBe(7);
    expect(rows[0].down).toBe(0);
    expect(rows[0].current).toBe(18);
    expect(rows[0].imageUri).toBe("https://example.com/g.jpg");
    expect(rows[0].cardmarketUrl).toBe("https://www.cardmarket.com/en/Magic/Products?idProduct=1");
  });

  it("keeps the collection price when a favourite card did not move", () => {
    const rows = favoriteCardDayRows(
      [{ setCode: "LTR", collectorNumber: "2", finish: 0, name: "Sam", currentValue: 4.5 }],
      [],
    );
    expect(rows[0].current).toBe(4.5);
    expect(rows[0].delta).toBe(0);
  });
});

describe("priceChangeStrength", () => {
  it("grows with the size of the move and caps at one", () => {
    expect(priceChangeStrength(0)).toBe(0);
    expect(priceChangeStrength(1)).toBeGreaterThan(priceChangeStrength(0.2));
    expect(priceChangeStrength(20)).toBeGreaterThan(priceChangeStrength(1));
    expect(priceChangeStrength(-40)).toBe(1);
    expect(priceChangeStrength(2)).toBe(priceChangeStrength(-2));
  });

  it("skips a home background for moves under 20 cents", () => {
    expect(priceChangeTinted(0.19, 0.2)).toBe(false);
    expect(priceChangeTinted(-0.2, 0.2)).toBe(true);
    expect(priceChangeStyle(0.19, { floor: 0.2 })).toBeUndefined();
    expect(priceChangeStyle(0.2, { floor: 0.2 })).toEqual({
      "--change-strength": priceChangeStrength(0.2).toFixed(2),
    });
  });
});

describe("rankMoverRows", () => {
  it("keeps every move over one euro, or the top 25 when fewer qualify", () => {
    const many = [
      ...Array.from({ length: 30 }, (_, index) => ({ delta: 31 - index, percent: 1 })),
      ...Array.from({ length: 28 }, (_, index) => ({ delta: -(31 - index), percent: -1 })),
    ];
    const ranked = rankMoverRows(many, { limit: 25, minChange: 1 });
    expect(ranked.risers.map((row) => row.delta)).toEqual(
      Array.from({ length: 30 }, (_, index) => 31 - index),
    );
    expect(ranked.fallers.map((row) => row.delta)).toEqual(
      Array.from({ length: 28 }, (_, index) => -(31 - index)),
    );

    const few = [
      { delta: 4, percent: 1 },
      { delta: 1, percent: 1 },
      ...Array.from({ length: 30 }, () => ({ delta: 0.4, percent: 1 })),
      { delta: -3, percent: -1 },
      { delta: -1, percent: -1 },
      ...Array.from({ length: 30 }, () => ({ delta: -0.2, percent: -1 })),
    ];
    const padded = rankMoverRows(few, { limit: 25, minChange: 1 });
    expect(padded.risers).toHaveLength(25);
    expect(padded.risers[0].delta).toBe(4);
    expect(padded.risers[1].delta).toBe(1);
    expect(padded.fallers).toHaveLength(25);
    expect(padded.fallers[0].delta).toBe(-3);
    expect(padded.fallers[1].delta).toBe(-1);
  });

  it("ranks relative movers by percent", () => {
    const ranked = rankMoverRows([
      { delta: 10, percent: 5 },
      { delta: 2, percent: 40 },
      { delta: -8, percent: -4 },
      { delta: -3, percent: -30 },
    ], { scale: "relative", limit: 25 });
    expect(ranked.risers.map((row) => row.percent)).toEqual([40, 5]);
    expect(ranked.fallers.map((row) => row.percent)).toEqual([-30, -4]);
  });
});
