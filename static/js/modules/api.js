import { state, el } from "./state.js";
import { getSelectedPeopleMode } from "./setup_filters.js";
import { getCollator } from "./i18n.js";

const ROLE_LEVELS = { guest: 0, user: 1, creator: 2 };

/**
 * Check if the current auth role meets a minimum role requirement.
 * @param {string} minRole - "guest", "user", or "creator"
 * @returns {boolean}
 */
export function hasRole(minRole) {
  return (ROLE_LEVELS[state.auth.role] ?? 0) >= (ROLE_LEVELS[minRole] ?? 0);
}

/**
 * Fetch the current user's auth context from the backend.
 * @returns {Promise<{role: string, email: string|null, name: string|null, authenticated: boolean}>}
 */
export async function getAuthMe() {
  const isPlayRoute = typeof window !== "undefined" && window.location.pathname.startsWith("/play/");
  const endpoint = isPlayRoute ? "/play/api/auth/me" : "/api/auth/me";
  const fallbackRole = isPlayRoute ? "guest" : "creator";
  const resp = await fetch(endpoint);
  if (!resp.ok) return { role: fallbackRole, email: null, name: null, authenticated: false };
  return resp.json();
}


export async function api(path, options = {}) {
  const { headers, ...restOptions } = options;
  const response = await fetch(path, {
    headers: {
      "Content-Type": "application/json",
      ...(headers || {}),
    },
    ...restOptions,
  });

  if (!response.ok) {
    const text = await response.text();
    let message = text;
    let data = null;
    try {
      data = JSON.parse(text);
      if (data && data.detail) {
        if (typeof data.detail === "string") {
          message = data.detail;
        } else if (Array.isArray(data.detail)) {
          message = data.detail
            .map((item) => {
              if (typeof item === "string") return item;
              if (item && item.msg) {
                return item.msg.replace(/^Value error,\s*/i, "");
              }
              return JSON.stringify(item);
            })
            .join("\n");
        } else {
          message = JSON.stringify(data.detail);
        }
      } else if (data && data.message) {
        message = data.message;
      }
    } catch (_) {
      // Keep plain text response if not JSON
    }
    const err = new Error(message || `Request failed with ${response.status}`);
    err.status = response.status;
    err.data = data;
    throw err;
  }

  const contentType = response.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    return response;
  }
  return response.json();
}

/**
 * Build query params from an explicit game config or current setup form selections
 * and fetch leaderboard entries filtered to that exact game configuration.
 * @param {object|null} [customConfig=null]
 * @returns {URLSearchParams}
 */
export function setupFilterParams(customConfig = null) {
  const cfg = customConfig || state.activeLeaderboardConfig;

  if (cfg) {
    const gameMode = cfg.game_mode || "pinpoint";
    const roundLength = cfg.round_length || "1m";
    const locationMode = cfg.location_mode !== false;
    const dateMode = cfg.date_mode !== false;
    const includeShared = Boolean(cfg.include_shared);

    const params = new URLSearchParams({
      round_length: roundLength,
      location_mode: String(locationMode),
      date_mode: String(dateMode),
      game_mode: gameMode,
    });

    const cleanList = (arr) => {
      if (!Array.isArray(arr)) return [];
      return arr
        .map((item) =>
          typeof item === "object" && item !== null
            ? item.id || item.album_id || item.person_id || item.name || ""
            : String(item)
        )
        .filter(Boolean);
    };

    const selectedLibs = cleanList(cfg.libraries);
    selectedLibs.forEach((lib) => params.append("libraries", lib));

    const albumIds = cleanList(cfg.albums);
    albumIds.forEach((aid) => params.append("albums", aid));

    const toDateStr = (val) => {
      if (!val) return null;
      return String(val).split("T")[0];
    };

    const minDate = toDateStr(cfg.min_date);
    const maxDate = toDateStr(cfg.max_date);
    if (minDate) params.set("min_date", minDate);
    if (maxDate) params.set("max_date", maxDate);

    const countries = cleanList(cfg.countries);
    countries.forEach((c) => params.append("countries", c));

    const cities = cleanList(cfg.cities);
    cities.forEach((c) => params.append("cities", c));

    const peopleList = cleanList(cfg.people);
    peopleList.forEach((pid) => params.append("people", pid));
    if (peopleList.length > 0 && cfg.people_mode) {
      params.set("people_mode", cfg.people_mode);
    }

    if (includeShared) {
      params.set("include_shared", "true");
    }

    const hasCustomPhotoFilters =
      albumIds.length > 0 ||
      selectedLibs.length > 0 ||
      Boolean(minDate) ||
      Boolean(maxDate) ||
      countries.length > 0 ||
      cities.length > 0 ||
      peopleList.length > 0 ||
      includeShared;

    params.set("is_custom_filtered", String(hasCustomPhotoFilters));
    return params;
  }

  const albumSelect = state.filters && state.filters.albumMultiSelect;
  const albumIds = albumSelect ? albumSelect.getSelectedIds().sort() : [];

  const locEl = el.goalLocation;
  const dateEl = el.goalDate;
  const locCard = document.getElementById("card-goal-location");
  const dateCard = document.getElementById("card-goal-date");
  const locationMode = locEl ? Boolean(locEl.checked) : (locCard ? locCard.classList.contains("active") : true);
  const dateMode = dateEl ? Boolean(dateEl.checked) : (dateCard ? dateCard.classList.contains("active") : true);
  const gameMode = (state && state.gameMode) || "pinpoint";

  const selectedLibs = state.filters && state.filters.libraryMultiSelect
    ? state.filters.libraryMultiSelect.getSelectedIds()
    : [];
  let hasCustomPhotoFilters = albumIds.length > 0;
  const params = new URLSearchParams({
    round_length: (el.roundLength && el.roundLength.value) || "1m",
    location_mode: String(locationMode),
    date_mode: String(dateMode),
    game_mode: gameMode,
  });

  selectedLibs.forEach((lib) => params.append("libraries", lib));
  albumIds.forEach((aid) => params.append("albums", aid));

  const slider = state.filters && state.filters.dateRangeSlider;
  if (slider) {
    const { minDate, maxDate } = slider.getSelectedRange();
    if (minDate) {
      params.set("min_date", minDate);
      hasCustomPhotoFilters = true;
    }
    if (maxDate) {
      params.set("max_date", maxDate);
      hasCustomPhotoFilters = true;
    }
  }

  const collator = getCollator();

  const countrySelect = state.filters && state.filters.countryMultiSelect;
  if (countrySelect) {
    const countries = countrySelect.getSelectedIds().sort((a, b) => collator.compare(a, b));
    if (countries.length > 0) hasCustomPhotoFilters = true;
    countries.forEach((c) => params.append("countries", c));
  }

  const citySelect = state.filters && state.filters.cityMultiSelect;
  if (citySelect) {
    const cities = citySelect.getSelectedIds().sort((a, b) => collator.compare(a, b));
    if (cities.length > 0) hasCustomPhotoFilters = true;
    cities.forEach((c) => params.append("cities", c));
  }

  const peopleSelect = state.filters && state.filters.peopleMultiSelect;
  if (peopleSelect) {
    const peopleList = peopleSelect.getSelectedIds().sort((a, b) => collator.compare(a, b));
    if (peopleList.length > 0) hasCustomPhotoFilters = true;
    peopleList.forEach((pid) => params.append("people", pid));
    if (peopleList.length > 0) {
      const peopleMode = typeof getSelectedPeopleMode === "function" ? getSelectedPeopleMode() : "ANY";
      params.set("people_mode", peopleMode);
    }
  }

  if (el.includeSharedCheckbox && el.includeSharedCheckbox.checked) {
    params.set("include_shared", "true");
    hasCustomPhotoFilters = true;
  }

  params.set("is_custom_filtered", String(hasCustomPhotoFilters));

  return params;
}
