import { computed, ref, watch } from "vue";
import {
  DECK_CARDS_VIEW_KEY,
  getStoredDeckCardsView,
} from "../utils/deckBrowse";

const deckCardsView = ref(getStoredDeckCardsView());

watch(deckCardsView, (nextView) => {
  localStorage.setItem(DECK_CARDS_VIEW_KEY, nextView);
});

export function useDeckCardsView() {
  const isTableBrowser = computed(() => deckCardsView.value === "table");

  function setDeckCardsView(nextView) {
    deckCardsView.value = nextView;
  }

  return {
    deckCardsView,
    isTableBrowser,
    setDeckCardsView,
  };
}
