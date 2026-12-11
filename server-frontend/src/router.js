import { createRouter, createWebHistory } from "vue-router";
import { activeProfile, hasMultipleProfiles } from "./composables/activeProfile";
import { APP_TITLE } from "./constants/app";
import { getActiveProfileId } from "./utils/profileSession";

// Route components are lazy-loaded so the initial bundle only pays for the
// view the user actually lands on.
const StorageView = () => import("./views/StorageView.vue");
const SellView = () => import("./views/SellView.vue");
const CollectionView = () => import("./views/CollectionView.vue");
const CollectionSearchView = () => import("./views/CollectionSearchView.vue");
const DecksView = () => import("./views/DecksView.vue");
const DecksBrowserView = () => import("./views/DecksBrowserView.vue");
const DeckBuilderView = () => import("./views/DeckBuilderView.vue");
const CardDetailView = () => import("./views/CardDetailView.vue");
const FavoritesHomeView = () => import("./views/FavoritesHomeView.vue");
const SettingsDisplayView = () => import("./views/SettingsDisplayView.vue");
const SettingsStatsView = () => import("./views/SettingsStatsView.vue");
const SettingsSyncView = () => import("./views/SettingsSyncView.vue");
const SettingsBackupView = () => import("./views/SettingsBackupView.vue");
const SetsView = () => import("./views/SetsView.vue");
const PrintCardsView = () => import("./views/PrintCardsView.vue");
const PrintPricesView = () => import("./views/PrintPricesView.vue");
const SeparatorsView = () => import("./views/SeparatorsView.vue");
const ProfilePickerView = () => import("./views/ProfilePickerView.vue");
const SettingsProfilesView = () => import("./views/SettingsProfilesView.vue");

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to, from, savedPosition) {
    if (savedPosition) {
      return savedPosition;
    }
    if (to.name === "home-changes" && from.name === "home-changes") {
      return { top: 0 };
    }
    if (to.path === from.path && to.name === from.name) {
      return false;
    }
    return { top: 0 };
  },
  routes: [
    { path: "/profiles", name: "profiles", component: ProfilePickerView, meta: { title: "Profiles", bare: true } },
    { path: "/", name: "home", component: FavoritesHomeView, meta: { title: "Home" } },
    { path: "/changes", name: "home-changes", component: FavoritesHomeView, meta: { title: "Changes" } },
    { path: "/collection", redirect: "/collection/all" },
    {
      path: "/collection/search",
      name: "collection-search",
      component: CollectionSearchView,
      meta: { title: "Collection" },
    },
    { path: "/collection/roles", redirect: "/collection/search" },
    {
      path: "/collection/all",
      name: "collection",
      component: CollectionView,
      meta: { title: "Collection" },
    },
    { path: "/collection/top", redirect: "/collection/all" },
    { path: "/collection/risers", redirect: "/collection/all" },
    { path: "/collection/fallers", redirect: "/collection/all" },
    { path: "/reports", redirect: "/collection/all" },
    {
      path: "/reports/:view(top|all)",
      redirect: "/collection/all",
    },
    { path: "/reports/risers", redirect: "/collection/all" },
    { path: "/reports/fallers", redirect: "/collection/all" },
    { path: "/settings", redirect: "/settings/display" },
    {
      path: "/settings/display",
      name: "settings-display",
      component: SettingsDisplayView,
      meta: { title: "Settings" },
    },
    {
      path: "/settings/sets",
      name: "settings-sets",
      component: SetsView,
      meta: { title: "Sets" },
    },
    {
      path: "/settings/sync",
      name: "settings-sync",
      component: SettingsSyncView,
      meta: { title: "Settings" },
    },
    { path: "/settings/stats", redirect: "/stats" },
    { path: "/settings/breakdowns", redirect: "/stats" },
    {
      path: "/settings/backup",
      name: "settings-backup",
      component: SettingsBackupView,
      meta: { title: "Settings" },
    },
    {
      path: "/settings/profiles",
      name: "settings-profiles",
      component: SettingsProfilesView,
      meta: { title: "Profiles" },
    },
    { path: "/home", redirect: "/" },
    { path: "/sets", redirect: "/settings/sets" },
    {
      path: "/storage",
      name: "storage",
      component: StorageView,
      meta: { title: "Storage" },
    },
    { path: "/print", redirect: "/print/cards" },
    {
      path: "/print/cards",
      name: "print-cards",
      component: PrintCardsView,
      meta: { title: "Print Cards" },
    },
    {
      path: "/print/prices",
      name: "print-prices",
      component: PrintPricesView,
      meta: { title: "Print Prices" },
    },
    {
      path: "/print/separators",
      name: "print-separators",
      component: SeparatorsView,
      meta: { title: "Separators" },
    },
    { path: "/separators", redirect: "/print/separators" },
    {
      path: "/sell",
      name: "sell",
      component: SellView,
      meta: { title: "Sell" },
    },
    { path: "/scan", redirect: "/" },
    {
      path: "/manager",
      redirect: (to) => ({
        path: "/collection/all",
        query: {
          ...(typeof to.query.set === "string" ? { set: to.query.set } : {}),
          ...(to.query.editArtStyles != null ? { editArtStyles: to.query.editArtStyles } : {}),
          view: "table",
        },
      }),
    },
    {
      path: "/stats",
      name: "stats",
      component: SettingsStatsView,
      meta: { title: "Stats" },
      beforeEnter: (to) => {
        const set = typeof to.query.set === "string" ? to.query.set : "";
        if (set && set.toLowerCase() !== "all") {
          return {
            path: "/collection/all",
            query: {
              set,
              ...(to.query.family != null ? { family: to.query.family } : {}),
              view: "stats",
            },
          };
        }
        return true;
      },
    },
    { path: "/decks/browse", redirect: "/collection/decks" },
    { path: "/decks/stats", redirect: "/collection/decks" },
    {
      path: "/decks",
      redirect: (to) => {
        const deck = typeof to.query.deck === "string" ? to.query.deck.trim() : "";
        if (deck) {
          const query = { ...to.query };
          delete query.deck;
          return { path: `/collection/decks/${encodeURIComponent(deck)}`, query };
        }
        return { path: "/collection/decks", query: to.query };
      },
    },
    {
      path: "/decks/build",
      name: "deck-builder",
      component: DeckBuilderView,
      meta: { title: "Deck Builder" },
    },
    {
      path: "/collection/decks/build",
      redirect: (to) => ({
        path: "/decks/build",
        query: to.query,
      }),
    },
    {
      path: "/collection/decks",
      name: "decks",
      component: DecksBrowserView,
      meta: { title: "Decks" },
      beforeEnter: (to) => {
        const deck = typeof to.query.deck === "string" ? to.query.deck.trim() : "";
        if (!deck) {
          return true;
        }
        const query = { ...to.query };
        delete query.deck;
        return {
          name: "deck-detail",
          params: { deckId: deck },
          query,
          replace: true,
        };
      },
    },
    {
      path: "/collection/decks/:deckId",
      name: "deck-detail",
      component: DecksView,
      meta: { title: "Deck" },
    },
    {
      path: "/card/:setCode/:collectorNumber",
      name: "card",
      component: CardDetailView,
      meta: { title: "Card Detail" },
    },
  ],
});

router.beforeEach((to) => {
  if (to.path === "/profiles" || getActiveProfileId()) {
    return true;
  }
  return { path: "/profiles" };
});

router.afterEach((to) => {
  const section = typeof to.meta.title === "string" ? to.meta.title : "";
  const page = section ? `${APP_TITLE} · ${section}` : APP_TITLE;
  const profileName = hasMultipleProfiles.value ? activeProfile.value?.name : "";
  document.title = profileName ? `${page} · ${profileName}` : page;
});

export default router;
