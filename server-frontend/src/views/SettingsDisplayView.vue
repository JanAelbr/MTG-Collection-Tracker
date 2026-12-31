<script setup>
import { onMounted, ref } from "vue";
import CardPopularityBadge from "../components/CardPopularityBadge.vue";
import { fetchPricingSettings, savePricingSettings, usePricingSettings } from "../composables/pricingSettings";
import { useSetGalleryFilter } from "../composables/setGalleryFilter";
import { POPULARITY_RATING_LEGEND } from "../utils/cardPopularity";

const { settings: pricingSettings } = usePricingSettings();
const { showSetBrowserSubsets } = useSetGalleryFilter();
const settingsMessage = ref("");

async function loadPricingSettings() {
  await fetchPricingSettings(true);
}

async function updatePageSize(event) {
  settingsMessage.value = "";
  try {
    await savePricingSettings({ pageSize: Number(event.target.value) });
    settingsMessage.value = "Display settings saved.";
  } catch (error) {
    settingsMessage.value = error.message || "Could not save display settings.";
  }
}

function setSortModeLabel(mode) {
  if (mode === "owned") {
    return "Most owned";
  }
  if (mode === "chronological") {
    return "Chronological (new to old)";
  }
  return "Alphabetical";
}

async function updateSetSortMode(event) {
  settingsMessage.value = "";
  try {
    await savePricingSettings({ setSortMode: event.target.value });
    settingsMessage.value = "Display settings saved.";
  } catch (error) {
    settingsMessage.value = error.message || "Could not save display settings.";
  }
}

async function updatePriceTileTint(event) {
  settingsMessage.value = "";
  try {
    await savePricingSettings({ collectionPriceTileTint: event.target.checked });
    settingsMessage.value = "Display settings saved.";
  } catch (error) {
    settingsMessage.value = error.message || "Could not save display settings.";
  }
}

onMounted(() => {
  loadPricingSettings();
});
</script>

<template>
  <div class="home-page">
    <section class="home-panel">
      <h2>Display</h2>
      <p class="home-intro">
        Gallery prices show the lowest listing first, then Cardmarket trend when it
        is higher. Rows per page applies to Collection gallery and table lists.
        Price change columns compare against the previous price snapshot
        automatically.
      </p>
      <div v-if="pricingSettings" class="home-pricing-panel">
        <label class="manager-filter">
          <span>Rows per page</span>
          <select :value="pricingSettings.pageSize" @change="updatePageSize">
            <option
              v-for="size in pricingSettings.pageSizeOptions"
              :key="size"
              :value="size"
            >
              {{ size }}
            </option>
          </select>
        </label>
        <label class="manager-filter">
          <span>Set browser order</span>
          <select
            :value="pricingSettings.setSortMode ?? 'alphabetical'"
            @change="updateSetSortMode"
          >
            <option
              v-for="mode in (pricingSettings.setSortModeOptions ?? ['alphabetical', 'owned', 'chronological'])"
              :key="mode"
              :value="mode"
            >
              {{ setSortModeLabel(mode) }}
            </option>
          </select>
        </label>
        <label
          class="manager-filter home-subset-toggle"
          title="Tint collection card tiles from cheapest (cool gray) to most expensive (red)"
        >
          <span>Price-colored card tiles</span>
          <span class="home-subset-toggle-control">
            <input
              type="checkbox"
              :checked="Boolean(pricingSettings.collectionPriceTileTint)"
              @change="updatePriceTileTint"
            />
            <span>Color backgrounds by value</span>
          </span>
        </label>
        <label
          class="manager-filter home-subset-toggle"
          title="Show token, art card, promo, and minigame family subsets in the set browser"
        >
          <span>Set browser subsets</span>
          <span class="home-subset-toggle-control">
            <input v-model="showSetBrowserSubsets" type="checkbox" />
            <span>Show tokens &amp; promos</span>
          </span>
        </label>
      </div>
      <p v-if="settingsMessage" class="home-sync-message">{{ settingsMessage }}</p>
      <div class="display-popularity-legend">
        <h3>Popularity ratings</h3>
        <p>
          Owned singles can show one to three flames next to the name. A Perfect
          streak uses larger rainbow flames. The rating is inferred from
          Cardmarket sale-average changes across the last 50 collection price
          syncs. Cardmarket does not publish sales volume.
        </p>
        <ul>
          <li
            v-for="rating in POPULARITY_RATING_LEGEND"
            :key="rating.tier"
            :class="`is-${rating.tier}`"
          >
            <CardPopularityBadge
              v-if="rating.tier !== 'none'"
              decorative
              :card="{ owned: true, popularity: { tier: rating.tier } }"
            />
            <span v-else class="display-popularity-legend-empty" aria-hidden="true">—</span>
            <span>
              <strong>{{ rating.label }}</strong>
              {{ rating.detail }}
            </span>
          </li>
        </ul>
      </div>
    </section>
  </div>
</template>
