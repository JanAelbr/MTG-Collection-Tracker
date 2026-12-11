import { ref } from "vue";
import { api, ignoreAborted, isApiAbortError, peekCachedGet } from "../api";

const AVAILABLE_SETS_PATH = "/manager/sets/available";

const availableSets = ref(peekCachedGet(AVAILABLE_SETS_PATH)?.sets || []);
const loadingAvailableSets = ref(false);
const loadError = ref("");
let inflight = null;

export async function fetchAvailableManagerSets({ force = false } = {}) {
  if (!force) {
    const cached = peekCachedGet(AVAILABLE_SETS_PATH);
    if (cached) {
      availableSets.value = cached.sets || [];
      loadingAvailableSets.value = false;
      return cached;
    }
    if (inflight) {
      return inflight;
    }
  }

  inflight = (async () => {
    loadingAvailableSets.value = true;
    if (force) {
      loadError.value = "";
    }
    try {
      const payload = await ignoreAborted(api.listAvailableManagerSets());
      if (payload) {
        availableSets.value = payload.sets || [];
        loadError.value = "";
      }
    } catch (error) {
      if (!isApiAbortError(error)) {
        availableSets.value = [];
        loadError.value = error.message || "Could not load available sets.";
      }
    } finally {
      loadingAvailableSets.value = false;
      inflight = null;
    }
  })();

  return inflight;
}

export function removeAvailableSet(setCode) {
  const normalized = String(setCode || "").trim().toUpperCase();
  if (!normalized) {
    return;
  }
  availableSets.value = availableSets.value.filter((set) => {
    if (set.setCode === normalized) {
      return false;
    }
    const members = set.familyMembers || [];
    return !members.includes(normalized);
  });
}

export function useAvailableManagerSets() {
  return {
    availableSets,
    loadingAvailableSets,
    loadError,
    fetchAvailableManagerSets,
    removeAvailableSet,
  };
}
