import { describe, expect, it } from "vitest";
import {
  cardmarketLinkCaption,
  cardmarketLinksForCard,
  displayCardmarketUrl,
} from "./cardmarketUrl";

describe("displayCardmarketUrl", () => {
  it("removes utm_source=scryfall and keeps the product link", () => {
    const url = displayCardmarketUrl(
      "https://www.cardmarket.com/en/Magic/Products?idProduct=716201&referrer=scryfall&utm_campaign=card_prices&utm_medium=text&utm_source=scryfall",
    );
    const parsed = new URL(url);
    expect(parsed.searchParams.get("idProduct")).toBe("716201");
    expect(parsed.searchParams.get("utm_source")).toBeNull();
    expect(parsed.searchParams.get("referrer")).toBe("scryfall");
    expect(parsed.searchParams.get("utm_campaign")).toBe("card_prices");
  });

  it("leaves other utm sources unchanged", () => {
    const url = "https://www.cardmarket.com/en/Magic/Products?idProduct=1&utm_source=shop";
    expect(displayCardmarketUrl(url)).toBe(url);
  });

  it("returns an empty string for a missing url", () => {
    expect(displayCardmarketUrl("")).toBe("");
    expect(displayCardmarketUrl(null)).toBe("");
  });
});

describe("cardmarketLinksForCard", () => {
  it("uses API cardmarketLinks and labels each finish", () => {
    const links = cardmarketLinksForCard({
      isSurgeFoil: true,
      cardmarketLinks: [
        {
          finish: 0,
          label: "Non-foil",
          url: "https://www.cardmarket.com/en/Magic/Products?idProduct=1&utm_source=scryfall",
        },
        {
          finish: 1,
          label: "Surge foil",
          url: "https://www.cardmarket.com/en/Magic/Products?idProduct=2",
        },
      ],
    });
    expect(links).toHaveLength(2);
    expect(links[0].url).not.toContain("utm_source");
    expect(links[1].label).toBe("Surge foil");
    expect(cardmarketLinkCaption(links[0], { multiple: true })).toBe("Cardmarket · Non-foil");
    expect(cardmarketLinkCaption(links[1], { multiple: false })).toBe("View on Cardmarket");
  });

  it("collapses duplicate product ids", () => {
    const shared = "https://www.cardmarket.com/en/Magic/Products?idProduct=55";
    const links = cardmarketLinksForCard({
      cardmarketLinks: [
        { finish: 0, label: "Non-foil", url: shared },
        { finish: 1, label: "Foil", url: shared },
      ],
    });
    expect(links).toHaveLength(1);
  });
});
