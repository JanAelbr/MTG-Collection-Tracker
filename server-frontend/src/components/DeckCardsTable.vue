<script setup>
import { computed } from "vue";
import { RouterLink } from "vue-router";
import CardFinishBadge from "./CardFinishBadge.vue";
import CardPreview from "./CardPreview.vue";
import CardSetSymbol from "./CardSetSymbol.vue";
import CollectionSetLink from "./CollectionSetLink.vue";
import DeckCardQtyControl from "./DeckCardQtyControl.vue";
import DeckOwnedToggle from "./DeckOwnedToggle.vue";
import DeckTypeIcon from "./DeckTypeIcon.vue";
import ManaCost from "./ManaCost.vue";
import ManaSymbols from "./ManaSymbols.vue";
import PriceStrategyValue from "./PriceStrategyValue.vue";
import {
  effectiveDeckOwnedQty,
  isDeckCardFullyOwned,
  ownershipRevision,
} from "../composables/cardContextMenu";
import { deckTypeIconType, formatDeckGroupHeading } from "../utils/deckCards";
import { formatCardRoles } from "../utils/deckPower";
import { cardFinish, cardRouteQuery, finishLabel } from "../utils/finishes";
import { formatEuro, formatProfit } from "../utils/format";

const props = defineProps({
  groups: { type: Array, default: () => [] },
  deckId: { type: [String, Number], default: "" },
  deckName: { type: String, default: "" },
  isEmpty: { type: Boolean, default: false },
  isTypeExpanded: { type: Function, required: true },
  sortField: { type: String, default: "name" },
  sortDir: { type: String, default: "asc" },
});

const emit = defineEmits([
  "toggle-type",
  "toggle-sort",
  "add-empty",
  "add-type",
  "swap",
  "changed",
  "removed",
]);

const COLUMN_COUNT = 17;

const displayColumns = [
  { field: "mana", label: "Mana", sortable: false, className: "deck-col-mana" },
  { field: "qty", label: "Qty", sortable: true, className: "deck-col-qty" },
  { field: "name", label: "Card", sortable: true, className: "deck-col-name" },
  { field: "color", label: "Colors", sortable: true, className: "deck-col-colors" },
  { field: "type", label: "Type", sortable: true, className: "deck-col-type" },
  { field: "set", label: "Set", sortable: true, className: "deck-col-set" },
  { field: "finish", label: "Finish", sortable: true, className: "deck-col-finish" },
  { field: "rarity", label: "Rarity", sortable: true, className: "deck-col-rarity" },
  { field: "artStyle", label: "Art", sortable: true, className: "deck-col-art" },
  { field: "cmc", label: "CMC", sortable: true, className: "deck-col-cmc" },
  { field: "pt", label: "P/T", sortable: false, className: "deck-col-pt" },
  { field: "roles", label: "Roles", sortable: false, className: "deck-col-roles" },
  { field: "unitValue", label: "Unit", sortable: true, className: "deck-col-unit" },
  { field: "value", label: "Total", sortable: true, className: "deck-col-value" },
  { field: "bought", label: "Bought", sortable: true, className: "deck-col-bought" },
  { field: "profit", label: "P&L", sortable: true, className: "deck-col-profit" },
  { field: "owned", label: "Owned", sortable: true, className: "deck-col-owned" },
];

function sortIndicator(field) {
  if (props.sortField !== field) {
    return "";
  }
  return props.sortDir === "asc" ? "↑" : "↓";
}

function sortHeaderClass(field, className) {
  return {
    [className]: true,
    "manager-table-sort-header": true,
    "is-sortable": true,
    "is-sorted": props.sortField === field,
  };
}

function sortAriaLabel(column) {
  const indicator = sortIndicator(column.field);
  if (!indicator) {
    return `Sort by ${column.label}`;
  }
  return `Sort by ${column.label} (${props.sortDir === "asc" ? "ascending" : "descending"})`;
}

function cardRoute(card) {
  if (!card?.setCode || !card?.collectorNumber) {
    return null;
  }
  const query = cardRouteQuery(cardFinish(card));
  if (props.deckId) {
    query.deck = String(props.deckId);
  }
  return {
    name: "card",
    params: { setCode: card.setCode, collectorNumber: card.collectorNumber },
    query,
  };
}

function cardKey(group, card) {
  return [
    group.key,
    card.section,
    card.cardName,
    card.setCode,
    card.collectorNumber,
    cardFinish(card),
  ].join("-");
}

function cardColors(card) {
  const identity = card?.colorIdentity?.length ? card.colorIdentity : (card?.colors || []);
  return identity.filter((color) => color && color !== "C");
}

function rarityLabel(rarity) {
  const value = String(rarity || "").trim();
  if (!value) {
    return "—";
  }
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function powerToughness(card) {
  const power = String(card?.power || "").trim();
  const toughness = String(card?.toughness || "").trim();
  if (!power && !toughness) {
    return "—";
  }
  return `${power || "—"}/${toughness || "—"}`;
}

function deckCardOwnershipClass(card) {
  ownershipRevision.value;
  const qty = Number(card?.qty) || 0;
  const ownedQty = effectiveDeckOwnedQty(card);
  if (isDeckCardFullyOwned(card)) {
    return "is-owned";
  }
  if (ownedQty > 0 && ownedQty < qty) {
    return "is-partial";
  }
  return "is-missing";
}

function profitClass(value) {
  if (value == null || Number.isNaN(Number(value))) {
    return "";
  }
  if (Number(value) > 0) {
    return "is-profit";
  }
  if (Number(value) < 0) {
    return "is-loss";
  }
  return "";
}

const hasGroups = computed(() => (props.groups || []).length > 0);
</script>

<template>
  <div class="deck-table-browser-scroll">
    <table class="manager-table manager-table-compact deck-cards-table deck-table-browser">
      <thead>
        <tr>
          <th
            v-for="column in displayColumns"
            :key="column.field"
            :class="column.sortable
              ? sortHeaderClass(column.field, column.className)
              : column.className"
          >
            <button
              v-if="column.sortable"
              type="button"
              class="manager-table-sort-button"
              :aria-label="sortAriaLabel(column)"
              @click="emit('toggle-sort', column.field)"
            >
              <span>{{ column.label }}</span>
              <span
                v-if="sortIndicator(column.field)"
                class="manager-table-sort-indicator"
                aria-hidden="true"
              >
                {{ sortIndicator(column.field) }}
              </span>
            </button>
            <template v-else>{{ column.label }}</template>
          </th>
        </tr>
      </thead>

      <tbody v-if="isEmpty">
        <tr class="deck-cards-empty-row">
          <td :colspan="COLUMN_COUNT">
            <p class="storage-empty deck-cards-empty-message">This deck is empty.</p>
            <button
              type="button"
              class="btn btn-primary btn-small"
              @click="emit('add-empty')"
            >
              Add cards
            </button>
          </td>
        </tr>
      </tbody>

      <tbody v-else-if="!hasGroups">
        <tr class="deck-cards-empty-row">
          <td :colspan="COLUMN_COUNT">
            <p class="storage-empty deck-cards-empty-message">
              No cards match the current filters.
            </p>
          </td>
        </tr>
      </tbody>

      <tbody v-else>
        <template v-for="group in groups" :key="group.key">
          <tr
            v-if="group.kind === 'section' && !group.cards?.length"
            class="deck-cards-group-row deck-cards-section-row"
          >
            <td :colspan="COLUMN_COUNT">
              <div class="deck-cards-group-heading">
                <DeckTypeIcon :type="deckTypeIconType(group)" />
                <span>{{ formatDeckGroupHeading(group) }}</span>
              </div>
            </td>
          </tr>

          <template v-else-if="group.kind === 'type' || group.cards?.length">
            <tr
              class="deck-cards-group-row"
              :class="{
                'deck-cards-type-group-row': group.kind === 'type',
                'deck-cards-section-row': group.kind === 'section',
                'is-collapsed': group.kind === 'type' && !isTypeExpanded(group.key),
              }"
            >
              <td :colspan="COLUMN_COUNT">
                <div
                  class="deck-cards-group-heading"
                  :class="{ 'deck-type-collapse-toggle': group.kind === 'type' }"
                >
                  <button
                    v-if="group.kind === 'type'"
                    type="button"
                    class="deck-type-collapse-button"
                    :aria-expanded="isTypeExpanded(group.key)"
                    :aria-label="`${isTypeExpanded(group.key) ? 'Collapse' : 'Expand'} ${group.label}`"
                    @click="emit('toggle-type', group.key)"
                  >
                    <span class="deck-type-collapse-chevron" aria-hidden="true">▾</span>
                    <DeckTypeIcon :type="deckTypeIconType(group)" />
                    <span>{{ formatDeckGroupHeading(group) }}</span>
                  </button>
                  <template v-else>
                    <DeckTypeIcon :type="deckTypeIconType(group)" />
                    <span>{{ formatDeckGroupHeading(group) }}</span>
                  </template>
                  <button
                    v-if="group.kind === 'type' && deckId"
                    type="button"
                    class="deck-cards-group-add"
                    :title="`Add ${group.label.toLowerCase()} to deck`"
                    @click.stop="emit('add-type', group)"
                  >
                    +
                  </button>
                </div>
              </td>
            </tr>

            <tr
              v-for="card in group.cards"
              v-show="group.kind !== 'type' || isTypeExpanded(group.key)"
              :key="cardKey(group, card)"
              class="deck-cards-row"
              :class="deckCardOwnershipClass(card)"
            >
              <td class="deck-col-mana">
                <ManaCost :mana-cost="card.manaCost || ''" :size="16" />
              </td>
              <td class="deck-col-qty">
                <div class="deck-cards-qty-actions">
                  <DeckCardQtyControl
                    :card="card"
                    :deck-id="deckId"
                    :deck-name="deckName"
                    compact
                    inline
                    @changed="emit('changed', $event)"
                    @removed="emit('removed', $event)"
                  />
                  <button
                    type="button"
                    class="deck-card-swap-btn"
                    aria-label="Swap card from storage"
                    title="Swap with owned card from storage"
                    @click.stop="emit('swap', card)"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                      <path
                        d="M6.99 11L3 15l3.99 4v-3H14v-2H6.99v-3zM21 9l-3.99-4v3H10v2h7.01v3L21 9z"
                        fill="currentColor"
                      />
                    </svg>
                  </button>
                </div>
              </td>
              <td class="deck-col-name" :title="card.cardName || ''">
                <CardPreview
                  :image-uri="card.imageUri"
                  :image-uri-back="card.imageUriBack || ''"
                >
                  <span class="deck-cards-name-row">
                    <CardSetSymbol
                      v-if="card.setCode"
                      :set-code="card.setCode"
                      :family-root="card.familyRoot || ''"
                      :rarity="card.rarity || ''"
                    />
                    <RouterLink
                      v-if="cardRoute(card)"
                      :to="cardRoute(card)"
                      class="reports-card-link"
                    >
                      {{ card.cardName }}
                    </RouterLink>
                    <span v-else>{{ card.cardName }}</span>
                  </span>
                </CardPreview>
                <CardFinishBadge :card="card" compact />
                <span
                  v-if="card.cheapestOwnedAlternative"
                  class="deck-cheapest-alternative"
                  :title="`Cheapest owned: ${card.cheapestOwnedAlternative.setCode} #${card.cheapestOwnedAlternative.collectorNumber} (${formatEuro(card.cheapestOwnedAlternative.currentValue)})`"
                >
                  ·
                  <RouterLink
                    :to="{
                      name: 'card',
                      params: {
                        setCode: card.cheapestOwnedAlternative.setCode,
                        collectorNumber: card.cheapestOwnedAlternative.collectorNumber,
                      },
                      query: cardRouteQuery(card.cheapestOwnedAlternative.finish),
                    }"
                    class="reports-card-link"
                  >
                    {{ card.cheapestOwnedAlternative.setCode }}
                    #{{ card.cheapestOwnedAlternative.collectorNumber }}
                  </RouterLink>
                </span>
              </td>
              <td class="deck-col-colors">
                <ManaSymbols
                  v-if="cardColors(card).length"
                  :colors="cardColors(card)"
                  :size="16"
                />
                <span v-else class="deck-roles-empty">C</span>
              </td>
              <td class="deck-col-type" :title="card.typeLine || ''">
                <span class="deck-type-line">{{ card.typeLine || "—" }}</span>
              </td>
              <td class="deck-col-set" :title="card.setLabel || card.setCode || ''">
                <span class="deck-set-cell">
                  <CardSetSymbol
                    v-if="card.setCode"
                    :set-code="card.setCode"
                    :family-root="card.familyRoot || ''"
                    variant="generic"
                    :size="16"
                  />
                  <CollectionSetLink
                    :set-code="card.setCode || ''"
                    :art-style="card.artStyle || ''"
                    :label="card.setCode || ''"
                  />
                  <span v-if="card.collectorNumber" class="deck-collector-number">
                    #{{ card.collectorNumber }}
                  </span>
                </span>
              </td>
              <td class="deck-col-finish">{{ finishLabel(card.finish ?? card.foil ?? 0) }}</td>
              <td class="deck-col-rarity">{{ rarityLabel(card.rarity) }}</td>
              <td class="deck-col-art" :title="card.artStyle || ''">
                {{ card.artStyle || "—" }}
              </td>
              <td class="deck-col-cmc">
                {{ card.cmc == null || Number.isNaN(Number(card.cmc)) ? "—" : Number(card.cmc) }}
              </td>
              <td class="deck-col-pt">{{ powerToughness(card) }}</td>
              <td
                class="deck-col-roles"
                :title="formatCardRoles(card.roles).join(', ') || ''"
              >
                <template v-if="formatCardRoles(card.roles).length">
                  <span
                    v-for="label in formatCardRoles(card.roles)"
                    :key="`${card.cardName}-${label}`"
                    class="deck-role-chip"
                  >{{ label }}</span>
                </template>
                <span v-else class="deck-roles-empty">—</span>
              </td>
              <td class="deck-col-unit">
                <PriceStrategyValue :card="card" />
              </td>
              <td class="deck-col-value">
                <PriceStrategyValue
                  :card="card"
                  :value="Number(card.qty) > 1 ? card.currentValue : null"
                />
              </td>
              <td class="deck-col-bought">
                {{ card.purchaseValue == null ? "—" : formatEuro(card.purchaseValue) }}
              </td>
              <td class="deck-col-profit" :class="profitClass(card.profitLoss)">
                {{ formatProfit(card.profitLoss) }}
              </td>
              <td class="deck-col-owned manager-checkbox-cell deck-owned-cell">
                <DeckOwnedToggle
                  :card="card"
                  :deck-id="deckId"
                  inline
                  @changed="emit('changed', $event)"
                />
              </td>
            </tr>
          </template>
        </template>
      </tbody>
    </table>
  </div>
</template>
