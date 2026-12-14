/**
 * Unified Prepare Game & Challenge Creator Module for SnapGuess.
 * Handles opening the 2-tab "Prepare Game" modal (Local Match & Challenge),
 * local player name configuration, preflight checking, auto-title generation,
 * async multiplayer challenge creation, and clipboard link sharing.
 */

import { state, el } from "./state.js";
import { api } from "./api.js";
import { t, tOr, formatDateTime } from "./i18n.js";
import { navigate } from "./router.js";
import { showShareToast, copyToClipboard } from "./summary/share.js";
import { startMatch, returnToSetup, ensureLobbyReady } from "./screens/setup.js";
import {
  libraryMultiSelect,
  albumMultiSelect,
  countryMultiSelect,
  cityMultiSelect,
  peopleMultiSelect,
  dateRangeSlider,
  getSelectedPeopleMode,
  getActiveFilterSummary,
  playerInput,
  onLibrariesChanged,
  restoreFilters,
  restoreGameSettings,
  saveCurrentFilters,
  saveGameSettings,
  updateFiltersSummaryBadge,
  triggerPreflightDebounced,
} from "./setup_filters.js";
import { loadChallengesList } from "./screens/challenges.js";
import { getActiveMode } from "./modes/index.js";
import { SinglePlayerInput, CREATOR_NAME_STORAGE_KEY } from "./components/single_player_input.js";
import { setupShareBox, SHARE_ICONS } from "./components/share_box.js";
import { activateFocusTrap, deactivateFocusTrap } from "./components/focus_trap.js";
import { playTapSound } from "./audio.js";

let _isInitialized = false;
let _modalEl = null;
let _tabLocalBtn = null;
let _tabChallengeBtn = null;
let _paneLocalEl = null;
let _paneChallengeEl = null;
let _modalLocalFooter = null;
let _modalChallengeFooter = null;

// Form elements
let _formViewEl = null;
let _titleInput = null;
let _creatorNameInput = null;
let _creatorSingleInput = null;
let _expirationSelect = null;
let _generateBtn = null;
let _startMatchBtn = null;
let _localCancelBtn = null;
let _challengeCancelBtn = null;
let _closeBtn = null;
let _openPrepareBtn = null;

// Share box elements
let _shareBoxEl = null;
let _createdTitleEl = null;
let _createdUrlInput = null;
let _createdTimeBadge = null;
let _createdExpBadge = null;
let _copyLinkBtn = null;
let _qrBtn = null;
let _qrContainer = null;
let _qrCodeEl = null;
let _openLinkBtn = null;
let _shareBoxController = null;

/**
 * Generate smart automatic challenge title based on active configuration.
 */
export function generateAutoChallengeTitle() {
  const mode = state.gameMode || "pinpoint";
  const modeName = mode === "unshuffle" ? t("mode.unshuffle") : t("mode.pinpoint");
  const rounds = el.roundCount ? el.roundCount.value : "5";
  const summary = typeof getActiveFilterSummary === "function" ? getActiveFilterSummary() : "";
  const fullLibLabel = tOr("filters.full_library", t("leaderboard.scope_all"));

  const suffix = ` • ${modeName} (${rounds}R)`;
  if (summary && summary !== fullLibLabel && summary !== t("setup.filters_summary_default")) {
    const maxSummaryLen = 100 - suffix.length;
    let cleanSummary = summary;
    if (cleanSummary.length > maxSummaryLen) {
      cleanSummary = cleanSummary.slice(0, Math.max(10, maxSummaryLen - 1)).trimEnd() + "…";
    }
    const fullTitle = `${cleanSummary}${suffix}`;
    return fullTitle.length > 100 ? fullTitle.slice(0, 99) + "…" : fullTitle;
  }
  const defaultTitle = `${modeName} • ${t("challenges_page.rounds_count", rounds)}`;
  return defaultTitle.length > 100 ? defaultTitle.slice(0, 99) + "…" : defaultTitle;
}

/**
 * Initialize the Prepare Game Modal and bind events.
 */
export function initAdminModal() {
  if (_isInitialized) return;
  _modalEl = document.getElementById("prepare-game-modal");
  if (!_modalEl) return;
  _isInitialized = true;

  _tabLocalBtn = document.getElementById("tab-local-game");
  _tabChallengeBtn = document.getElementById("tab-challenge-game");
  _paneLocalEl = document.getElementById("pane-local-game");
  _paneChallengeEl = document.getElementById("pane-challenge-game");
  _modalLocalFooter = document.getElementById("modal-local-footer");
  _modalChallengeFooter = document.getElementById("modal-challenge-footer");

  _formViewEl = document.getElementById("challenge-form-view");
  _titleInput = document.getElementById("challenge-title-input");
  _creatorNameInput = document.getElementById("challenge-creator-name-input");
  if (_creatorNameInput) {
    _creatorSingleInput = new SinglePlayerInput({
      input: _creatorNameInput,
      avatarPreview: document.getElementById("challenge-creator-avatar-preview"),
      lockedBadge: document.getElementById("challenge-creator-locked-badge"),
      storageKey: CREATOR_NAME_STORAGE_KEY,
      getFallback: () => {
        const players = playerInput ? playerInput.getPlayers() : [];
        return players.length > 0 && players[0] && players[0] !== "Player 1" ? players[0] : "";
      },
    });
  }
  _expirationSelect = document.getElementById("challenge-expiration");
  _generateBtn = document.getElementById("challenge-generate-btn");
  _startMatchBtn = document.getElementById("start-match-btn");
  _localCancelBtn = document.getElementById("local-cancel-btn");
  _challengeCancelBtn = document.getElementById("challenge-cancel-btn");
  _closeBtn = document.getElementById("prepare-modal-close-btn");
  _openPrepareBtn = document.getElementById("prepare-game-btn");

  _shareBoxEl = document.getElementById("challenge-share-box");
  _createdTitleEl = document.getElementById("challenge-created-title");
  _createdUrlInput = document.getElementById("challenge-created-url");
  _createdTimeBadge = document.getElementById("challenge-created-time-badge");
  _createdExpBadge = document.getElementById("challenge-created-exp-badge");
  _copyLinkBtn = document.getElementById("challenge-copy-link-btn");
  _qrBtn = document.getElementById("challenge-qr-btn");
  _qrContainer = document.getElementById("challenge-qr-container");
  _qrCodeEl = document.getElementById("challenge-qr-code");
  _openLinkBtn = document.getElementById("challenge-open-link-btn");

  // Tab switching
  if (_tabLocalBtn) _tabLocalBtn.addEventListener("click", () => { playTapSound(); switchTab("local"); });
  if (_tabChallengeBtn) _tabChallengeBtn.addEventListener("click", () => { playTapSound(); switchTab("challenge"); });

  // Open / Close modal
  if (_openPrepareBtn) {
    _openPrepareBtn.addEventListener("click", (e) => {
      e.preventDefault();
      openAdminModal("local");
    });
  }
  if (_closeBtn) _closeBtn.addEventListener("click", () => { playTapSound(); closeAdminModal(); });
  if (_localCancelBtn) _localCancelBtn.addEventListener("click", () => { playTapSound(); closeAdminModal(); });
  if (_challengeCancelBtn) _challengeCancelBtn.addEventListener("click", () => { playTapSound(); closeAdminModal(); });

  // Close on backdrop click (only if mouse/touch was pressed outside on the backdrop)
  let _isBackdropPress = false;
  _modalEl.addEventListener("pointerdown", (e) => {
    _isBackdropPress = (e.target === _modalEl);
  });
  _modalEl.addEventListener("click", (e) => {
    if (_isBackdropPress && e.target === _modalEl) {
      closeAdminModal();
    }
    _isBackdropPress = false;
  });

  // Close on Escape
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && _modalEl && !_modalEl.classList.contains("hidden")) {
      closeAdminModal();
    }
  });

  // Start match from local tab
  if (_startMatchBtn) {
    _startMatchBtn.addEventListener("click", (e) => {
      playTapSound();
      startMatch(e).catch((err) => showShareToast(err.message || err));
    });
  }

  // Generate challenge button
  if (_generateBtn) _generateBtn.addEventListener("click", () => {
    playTapSound();
    handleGenerateChallenge();
  });

  // Play Now button
  if (_openLinkBtn) {
    _openLinkBtn.addEventListener("click", () => {
      playTapSound();
      const url = _createdUrlInput?.value;
      if (!url) return;
      try {
        const parsed = new URL(url, window.location.origin);
        if (parsed.origin === window.location.origin) {
          closeAdminModal();
          navigate(parsed.pathname + parsed.search);
          return;
        }
      } catch (_) {}
      window.location.href = url;
    });
  }
}

/**
 * Open Prepare Game Modal with initial tab ("local" or "challenge").
 * @param {string} [initialTab="local"]
 * @param {object} [options]
 * @param {string|null} [options.title=null]
 * @param {number|null} [options.expirationHours]
 */
export function openAdminModal(initialTab = "local", { title = null, expirationHours = undefined } = {}) {
  if (!_modalEl) initAdminModal();
  if (!_modalEl) return;

  // Restore/prefill creator name using SinglePlayerInput
  if (_creatorSingleInput) {
    _creatorSingleInput.syncFromAuth();
  } else {
    let savedName = localStorage.getItem(CREATOR_NAME_STORAGE_KEY);
    if (!savedName) {
      const players = playerInput ? playerInput.getPlayers() : [];
      if (players.length > 0 && players[0] && players[0] !== "Player 1") {
        savedName = players[0];
      }
    }
    if (_creatorNameInput && savedName) {
      _creatorNameInput.value = savedName;
    }
  }

  resetCreateForm(title);

  if (_expirationSelect && expirationHours !== undefined) {
    if (expirationHours === 1) _expirationSelect.value = "1h";
    else if (expirationHours === 6) _expirationSelect.value = "6h";
    else if (expirationHours === 24) _expirationSelect.value = "24h";
    else if (expirationHours === 48) _expirationSelect.value = "48h";
    else if (expirationHours === 168) _expirationSelect.value = "7d";
    else if (expirationHours === null) _expirationSelect.value = "never";
  }

  switchTab(initialTab);

  _modalEl.classList.remove("hidden");
  _modalEl.setAttribute("aria-hidden", "false");
  activateFocusTrap(_modalEl);
}

/**
 * Close Prepare Game Modal.
 */
export function closeAdminModal() {
  deactivateFocusTrap();
  if (!_modalEl) return;
  _modalEl.classList.add("hidden");
  _modalEl.setAttribute("aria-hidden", "true");
}

/**
 * Switch modal tabs between "local" and "challenge".
 */
export function switchTab(tabName) {
  const isLocal = tabName === "local" || tabName === "create";
  const isChallenge = tabName === "challenge" || tabName === "manage";

  if (_tabLocalBtn) _tabLocalBtn.classList.toggle("active", isLocal);
  if (_tabChallengeBtn) _tabChallengeBtn.classList.toggle("active", isChallenge);

  if (_paneLocalEl) _paneLocalEl.classList.toggle("hidden", !isLocal);
  if (_paneChallengeEl) _paneChallengeEl.classList.toggle("hidden", !isChallenge);

  if (_modalLocalFooter) _modalLocalFooter.classList.toggle("hidden", !isLocal);
  if (_modalChallengeFooter) {
    const isShareShown = _shareBoxEl && !_shareBoxEl.classList.contains("hidden");
    _modalChallengeFooter.classList.toggle("hidden", !isChallenge || isShareShown);
  }

  if (isChallenge && _titleInput && !_titleInput.value.trim()) {
    _titleInput.value = generateAutoChallengeTitle();
  }
}

/**
 * Handle challenge creation request.
 */
async function handleGenerateChallenge(e) {
  if (e) e.preventDefault();

  const creatorName = _creatorSingleInput
    ? _creatorSingleInput.getValue()
    : (_creatorNameInput?.value?.trim().replace(/\s+/g, " ") || "");
  if (!creatorName) {
    if (_creatorSingleInput) _creatorSingleInput.focus();
    else if (_creatorNameInput) _creatorNameInput.focus();
    showShareToast(t("admin.creator_name_required"));
    return;
  }

  // Save creator name for future sessions
  if (_creatorSingleInput) {
    _creatorSingleInput.save();
  } else {
    try {
      localStorage.setItem(CREATOR_NAME_STORAGE_KEY, creatorName);
    } catch (_) { }
  }

  let title = _titleInput?.value?.trim() || generateAutoChallengeTitle();
  if (title.length > 100) {
    title = title.slice(0, 99).trimEnd() + "…";
  }
  const roundCount = parseInt(el.roundCount?.value || "5", 10);
  const roundLength = el.roundLength?.value || "1m";
  const expValue = _expirationSelect?.value || "24h";

  let expiresInHours = 24;
  if (expValue === "1h") expiresInHours = 1;
  else if (expValue === "6h") expiresInHours = 6;
  else if (expValue === "24h") expiresInHours = 24;
  else if (expValue === "48h") expiresInHours = 48;
  else if (expValue === "7d") expiresInHours = 168;
  else if (expValue === "never") expiresInHours = null;

  const activeMode = getActiveMode();
  const gameMode = activeMode ? activeMode.name : state.gameMode || "pinpoint";
  const modePayload = activeMode ? activeMode.getModePayload() : {};

  const selectedLibs = libraryMultiSelect ? libraryMultiSelect.getSelectedIds() : [];
  const albumIds = albumMultiSelect ? albumMultiSelect.getSelectedIds() : [];
  const albumNames = albumMultiSelect ? albumMultiSelect.getSelectedItems().map((i) => i.name) : [];
  const { minDate, maxDate } = dateRangeSlider ? dateRangeSlider.getSelectedRange() : { minDate: null, maxDate: null };

  const payload = {
    creator_name: creatorName,
    title,
    game_mode: gameMode,
    round_count: roundCount,
    round_length: roundLength,
    location_mode: modePayload.location_mode ?? true,
    date_mode: modePayload.date_mode ?? true,
    expires_in_hours: expiresInHours,
    libraries: selectedLibs,
    albums: albumIds,
    album_names: albumNames,
    people: peopleMultiSelect ? peopleMultiSelect.getSelectedIds() : [],
    person_names: peopleMultiSelect ? peopleMultiSelect.getSelectedItems().map((p) => p.name) : [],
    people_mode: typeof getSelectedPeopleMode === "function" ? getSelectedPeopleMode() : "ANY",
    countries: countryMultiSelect ? countryMultiSelect.getSelectedIds() : [],
    cities: cityMultiSelect ? cityMultiSelect.getSelectedIds() : [],
    min_date: minDate,
    max_date: maxDate,
    include_shared: el.includeSharedCheckbox ? el.includeSharedCheckbox.checked : false,
  };

  if (_generateBtn) {
    _generateBtn.disabled = true;
  }

  try {
    const res = await api("/api/challenge/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    state.lastMatchConfig = null;
    saveGameSettings();
    saveCurrentFilters();
    displayShareResult(res);
  } catch (err) {
    console.error("Failed to create challenge:", err);
    showShareToast(err.message || "Failed to create challenge");
    if (_generateBtn) {
      _generateBtn.disabled = false;
    }
  }
}

let _lastCreatedUrl = "";

/**
 * Display the created challenge link and details.
 */
function displayShareResult(challengeData) {
  _formViewEl = _formViewEl || document.getElementById("challenge-form-view");
  _shareBoxEl = _shareBoxEl || document.getElementById("challenge-share-box");
  _createdTitleEl = _createdTitleEl || document.getElementById("challenge-created-title");
  _createdUrlInput = _createdUrlInput || document.getElementById("challenge-created-url");
  _createdTimeBadge = _createdTimeBadge || document.getElementById("challenge-created-time-badge");
  _createdExpBadge = _createdExpBadge || document.getElementById("challenge-created-exp-badge");

  if (!_formViewEl || !_shareBoxEl) return;

  _formViewEl.classList.add("hidden");
  _shareBoxEl.classList.remove("hidden");
  if (_modalChallengeFooter) _modalChallengeFooter.classList.add("hidden");

  const token = challengeData?.capability_token || "";
  const playUrl =
    (token ? `${window.location.origin}/play/${token}` : "") ||
    challengeData?.play_url ||
    "";

  _lastCreatedUrl = playUrl;

  if (_createdTitleEl) {
    _createdTitleEl.textContent = challengeData?.title || "Challenge Created!";
  }
  if (_createdUrlInput) {
    _createdUrlInput.value = playUrl;
    _createdUrlInput.setAttribute("value", playUrl);
  }

  // Initialize standardized share box component
  _shareBoxController = setupShareBox(_shareBoxEl, playUrl, {
    linkBoxId: "challenge-share-link-box",
    urlInputId: "challenge-created-url",
    copyBtnId: "challenge-copy-link-btn",
    nativeBtnId: "challenge-share-native-btn",
    qrBtnId: "challenge-qr-btn",
    qrContainerId: "challenge-qr-container",
    qrDisplayId: "challenge-qr-code",
    title: challengeData?.title || "SnapGuess Challenge",
    qrSize: 180,
  });

  if (_createdTimeBadge) {
    const createdDate = challengeData?.created_at || new Date();
    const createdTimeStr = formatDateTime(createdDate, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
    _createdTimeBadge.textContent = `📅 ${t("admin.created_at_label")}: ${createdTimeStr}`;
  }

  if (_createdExpBadge) {
    if (challengeData?.expires_at) {
      const expiresTimeStr = formatDateTime(challengeData.expires_at, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
      _createdExpBadge.textContent = `⏳ ${t("admin.expires_at_label")}: ${expiresTimeStr}`;
    } else {
      _createdExpBadge.textContent = `⏳ ${t("challenges_page.never_expires")}`;
    }
  }

  // Refresh challenges list in hub if open
  try {
    loadChallengesList();
  } catch (_) { }
}

/**
 * Reset form back to create view.
 * @param {string|null} [customTitle=null]
 */
function resetCreateForm(customTitle = null) {
  if (_formViewEl) _formViewEl.classList.remove("hidden");
  if (_shareBoxEl) _shareBoxEl.classList.add("hidden");
  if (_shareBoxController) {
    _shareBoxController.toggleQr(false);
  } else {
    if (_qrContainer) {
      _qrContainer.classList.add("hidden");
      _qrContainer.setAttribute("aria-hidden", "true");
    }
    if (_qrBtn) {
      _qrBtn.classList.remove("active");
      _qrBtn.setAttribute("aria-expanded", "false");
    }
  }
  if (_copyLinkBtn) {
    _copyLinkBtn.classList.remove("copied");
    _copyLinkBtn.innerHTML = `<span class="btn-icon" aria-hidden="true">${SHARE_ICONS.COPY}</span>`;
  }
  if (_modalChallengeFooter && _tabChallengeBtn?.classList.contains("active")) {
    _modalChallengeFooter.classList.remove("hidden");
  }
  if (_titleInput) {
    _titleInput.value =
      customTitle !== null && customTitle !== undefined && customTitle.trim()
        ? customTitle.trim()
        : generateAutoChallengeTitle();
  }
  if (_generateBtn) _generateBtn.disabled = false;
}

/**
 * Copy created capability URL to clipboard.
 */
async function copyCreatedUrl() {
  if (_shareBoxController) {
    return await _shareBoxController.copy();
  }
  const input = _createdUrlInput || document.getElementById("challenge-created-url");
  const url = input?.value || _lastCreatedUrl;
  if (!url) return;

  if (input) {
    input.select();
  }

  await copyToClipboard(url, {
    button: _copyLinkBtn,
    copiedHtml: `<span class="btn-icon" aria-hidden="true">${SHARE_ICONS.CHECKMARK}</span>`,
    successMessage: t("challenge.link_copied"),
  });
}

/**
 * Force synchronization of creator name with active auth context.
 */
export function syncCreatorName() {
  if (_creatorSingleInput) {
    _creatorSingleInput.syncFromAuth();
  }
}

/**
 * Recreate an existing challenge:
 * Restores the game mode and library selection (and all associated filters & settings)
 * into the setup lobby, navigates to Setup, and opens the Prepare Game modal.
 * Supports both challenge recreation and local game mode recreation.
 *
 * @param {object} challengeData - Challenge or match object containing config, game_mode, libraries, etc.
 */
export async function recreateChallenge(challengeData) {
  if (!challengeData) return;

  const isChallenge = Boolean(
    challengeData.is_challenge ||
      challengeData.play_mode === "challenge" ||
      challengeData.challenge_id
  );

  // Defensive guard: do not recreate if challenge is still active/running
  const isConcluded =
    !isChallenge ||
    (challengeData.is_concluded ??
      (challengeData.is_active === false ||
        (challengeData.expires_at && new Date(challengeData.expires_at).getTime() <= Date.now())));

  if (isConcluded === false) {
    return;
  }

  const config = challengeData.config || {};
  const gameMode = challengeData.game_mode || config.game_mode || "pinpoint";
  const libraries = challengeData.libraries || config.libraries || [];
  const title = challengeData.title || challengeData.challenge_title || config.title || "";
  const expiresInHours = challengeData.expires_in_hours ?? config.expires_in_hours ?? 24;

  // 1. Switch back to setup lobby
  returnToSetup({ updateUrl: true });
  await ensureLobbyReady();

  // 2. Restore library selection and fetch library metadata
  if (libraryMultiSelect) {
    libraryMultiSelect.setSelectedIds(libraries);
  }
  await onLibrariesChanged(false);

  // 3. Restore filters with challenge/match config
  restoreFilters({
    ...config,
    libraries,
  });

  // 4. Restore game mode and rules
  restoreGameSettings({
    ...config,
    game_mode: gameMode,
  });

  // 5. Restore players if available for local match setup
  if (playerInput && Array.isArray(challengeData.players) && challengeData.players.length > 0) {
    const names = challengeData.players
      .map((p) => (typeof p === "string" ? p : p?.player_name))
      .filter(Boolean);
    if (names.length > 0) {
      playerInput.setPlayers(names);
    }
  }

  // 6. Persist restored state to storage & refresh preflight
  saveCurrentFilters();
  saveGameSettings();
  updateFiltersSummaryBadge();
  triggerPreflightDebounced();

  // 7. Open Prepare Game modal directly on appropriate tab
  if (isChallenge) {
    openAdminModal("challenge", {
      title,
      expirationHours: expiresInHours,
    });
  } else {
    openAdminModal("local", {
      title,
      expirationHours: expiresInHours,
    });
  }

  // 8. Show toast notification
  showShareToast(isChallenge ? t("admin.recreate_toast") : t("admin.recreate_game_toast"));
}

export const recreateGame = recreateChallenge;

