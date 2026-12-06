import {
  state,
  el,
  saveActiveMatchSession,
  clearActiveMatchSession,
  loadActiveMatchSession,
  restoreActiveMatchSession,
} from "./modules/state.js";
import {
  navigate,
  navigateBack,
  initRouter,
  setNavigationGuard,
  RouteType,
  parseRoute,
  canAccessRoute,
} from "./modules/router.js";
import {
  t,
  showAlert,
  applyLanguage,
  updateLanguageUi,
  toggleLanguage,
  getLocale,
  normalizeLanguage,
} from "./modules/i18n.js";
import { toggleAudio, updateAudioUi, playTapSound } from "./modules/audio.js";
import { api, getAuthMe, hasRole } from "./modules/api.js";
import {
  toggleMapFullscreen,
  syncFullscreenButtons,
  updateMapLayerControls,
  refitAllMaps,
  refreshMapsLanguage,
  initMapFullscreenControls,
} from "./modules/maps.js";
import { loadLeaderboard, handleSortClick, updateLeaderboardScope, renderLeaderboard } from "./modules/leaderboard.js";
import { clearTimer, startTimer, refreshTimerLanguage } from "./modules/timer.js";
import { playerInitial, playerColor, escapeHtml, refreshRoundMeta } from "./modules/formatters.js";
import { bindGlobalShortcuts, markShortcutCooldown } from "./modules/shortcuts.js";
import { shareMatchSummary, showShareToast } from "./modules/summary/share.js";
import { initDialogModal, showConfirmDialog } from "./modules/components/dialog.js";
import {
  initPlayerInput,
  initLibraries,
  initWheelScrolls,
  initSegmentedControls,
  refreshFilterComponentsLanguage,
  setGetActiveModeFn,
} from "./modules/setup_filters.js";
import { getActiveMode } from "./modules/modes/index.js";
import {
  showCard,
  scrollToGameCard,
  isGameActive,
  handleBeforeUnload,
} from "./modules/screens/common.js";
import {
  returnToSetup,
  restartSameGame,
  handleAbandonGame,
  setEnsureLobbyInitializedFn,
} from "./modules/screens/setup.js";
import { loadQuestion, submitAnswer, refreshGameLanguage } from "./modules/screens/game.js";
import { handleNextRound, refreshRevealLanguage } from "./modules/screens/reveal.js";
import { initReportModal } from "./modules/components/report_modal.js";
import { initAdminModal, openAdminModal, syncCreatorName } from "./modules/admin.js";
import {
  showMatchSummaryByMatchId,
  showGameEndedCard,
  renderSummaryContent,
  refreshSummaryLanguage,
} from "./modules/screens/summary.js";
import { renderPolaroidGallery } from "./modules/summary/polaroids.js";
import { renderSyncStatus, getLastSyncStatus } from "./modules/sync.js";
import { challenge } from "./modules/challenge/index.js";
import {
  initChallengesPage,
  openChallengesPage,
  updateHeaderChallengeBadge,
  loadChallengesList,
  refreshChallengesPageLanguage,
} from "./modules/screens/challenges.js";
import {
  initReportedPage,
  openReportedPage,
  refreshReportedPageLanguage,
} from "./modules/screens/reported.js";
import {
  initStats,
  showPlayerDirectory,
  showPlayerProfile,
  refreshStatsPageLanguage,
} from "./modules/screens/stats.js";
import {
  initReplay,
  showReplaysCatalog,
  showMatchReplay,
  refreshReplayPageLanguage,
} from "./modules/screens/replay.js";
import { initSettingsMenu } from "./modules/components/settings_menu.js";
import { initPwaInstall } from "./modules/components/pwa_install.js";
import { initTheme, updateThemeUi } from "./modules/theme.js";

// Re-export / configure global mode accessor

setGetActiveModeFn(getActiveMode);

/* ----------------------------------------------------------------- router */

async function routeToActiveGame(matchId) {
  if (state.matchId === matchId && !state.matchFinished && isGameActive()) {
    showCard(el.gameCard);
    el.leaderboardCard.classList.add("hidden");
    scrollToGameCard("smooth");
    return;
  }

  const session = loadActiveMatchSession();
  if (session && session.matchId === matchId && !session.matchFinished) {
    restoreActiveMatchSession(session);

    el.leaderboardCard.classList.add("hidden");
    showCard(el.gameCard);
    scrollToGameCard("smooth");

    const activeMode = getActiveMode();
    activeMode.mount(el.guessingUi, state.lastMatchConfig || {});
    applyLanguage();

    // 1. If user was on Round Reveal when reloading, restore it without advancing round
    if (session.currentScreen === "reveal" && session.lastReveal) {
      if (el.timerStickyShell) el.timerStickyShell.classList.add("hidden");
      el.guessingUi.classList.add("hidden");
      el.revealUi.classList.remove("hidden");
      activeMode.renderReveal(el.revealUi, session.lastReveal);
      el.nextRound.textContent = session.lastReveal.match_finished
        ? t("reveal.see_results_btn")
        : t("reveal.next_round_btn");
      scrollToGameCard("smooth");
      return;
    }

    // 2. Otherwise restore question for current active player
    try {
      await loadQuestion();
    } catch (err) {
      console.warn("Failed to resume active question:", err);
      showGameEndedCard(
        null,
        t("game_ended.message"),
        t("game_ended.heading"),
        "🏁"
      );
    }
    return;
  }

  // Check if match summary exists in permanent SQLite storage
  try {
    const lang = getLocale();
    const summary = await api(
      `/api/match/${encodeURIComponent(matchId)}/summary?lang=${encodeURIComponent(lang)}`
    );
    if (summary && summary.finished) {
      navigate(`/game/${encodeURIComponent(matchId)}/summary`, { replace: true, force: true });
      return;
    }
    if (summary && !summary.finished) {
      showGameEndedCard(
        null,
        t("game_ended.match_in_progress_msg"),
        t("game_ended.match_in_progress_title"),
        "🎮"
      );
      return;
    }
  } catch (_) { }

  // Match does not exist in local session or backend -> 404 Match Not Found
  showGameEndedCard(
    null,
    t("game_ended.match_not_found_msg", matchId),
    t("game_ended.match_not_found_title"),
    "🔍"
  );
}

async function handleRoute(route) {
  if (!canAccessRoute(route.type, state.auth.role)) {
    const msg = state.auth.role === "guest" ? t("auth.access_restricted_user") : t("auth.access_restricted_creator");
    showShareToast(msg);
    navigate("/", { replace: true });
    return;
  }
  document.documentElement.classList.remove("route-non-lobby");
  if (route.type !== RouteType.GAME_ACTIVE && route.type !== RouteType.CHALLENGE) {
    document.documentElement.classList.remove("game-mode-active");
  }
  if (el.homeNavBtn) {
    el.homeNavBtn.classList.toggle("active", route.type === RouteType.LOBBY);
  }
  if (el.challengesNavBtn) {
    el.challengesNavBtn.classList.toggle("active", route.type === RouteType.CHALLENGES);
  }
  if (el.statsNavBtn) {
    el.statsNavBtn.classList.toggle(
      "active",
      route.type === RouteType.PLAYERS ||
      route.type === RouteType.PLAYER_PROFILE
    );
  }
  if (el.replaysNavBtn) {
    el.replaysNavBtn.classList.toggle(
      "active",
      route.type === RouteType.REPLAYS ||
      route.type === RouteType.GAME_REPLAY
    );
  }

  if (route.type !== RouteType.GAME_SUMMARY && route.type !== RouteType.CHALLENGE_SUMMARY) {
    state.activeLeaderboardConfig = null;
  }

  switch (route.type) {
    case RouteType.PLAYERS: {
      challenge.reset();
      clearActiveMatchSession();
      showPlayerDirectory(route.query?.search || null);
      break;
    }

    case RouteType.REPLAYS: {
      challenge.reset();
      clearActiveMatchSession();
      showReplaysCatalog(route.query?.player || null);
      break;
    }

    case RouteType.PLAYER_PROFILE: {
      challenge.reset();
      clearActiveMatchSession();
      await showPlayerProfile(route.params.playerName);
      break;
    }

    case RouteType.GAME_REPLAY: {
      challenge.reset();
      clearActiveMatchSession();
      await showMatchReplay(route.params.matchId);
      break;
    }

    case RouteType.GAME_ACTIVE: {
      challenge.reset();
      await routeToActiveGame(route.params.matchId);
      break;
    }

    case RouteType.GAME_SUMMARY: {
      challenge.reset();
      const matchId = route.params.matchId;
      clearActiveMatchSession();
      const shouldPlayFanfare = Boolean(state.justFinishedMatch && state.matchId === matchId);
      state.justFinishedMatch = false;
      await showMatchSummaryByMatchId(matchId, { playFanfare: shouldPlayFanfare });
      break;
    }

    case RouteType.CHALLENGE_SUMMARY: {
      clearActiveMatchSession();
      await challenge.initSummary(route.params.token);
      break;
    }

    case RouteType.CHALLENGE: {
      clearActiveMatchSession();
      await challenge.init(route.params.token);
      break;
    }

    case RouteType.CHALLENGES: {
      challenge.reset();
      clearActiveMatchSession();
      await openChallengesPage();
      break;
    }

    case RouteType.REPORTED: {
      challenge.reset();
      clearActiveMatchSession();
      await openReportedPage();
      break;
    }

    case RouteType.UNKNOWN: {
      challenge.reset();
      clearActiveMatchSession();
      const notFoundPath = route.path || window.location.pathname;
      showGameEndedCard(
        null,
        t("game_ended.not_found_msg", notFoundPath),
        t("game_ended.not_found_title"),
        "🔍"
      );
      break;
    }

    case RouteType.LOBBY:
    default: {
      challenge.reset();
      clearActiveMatchSession();
      returnToSetup({ updateUrl: false });
      break;
    }
  }
}

/* ----------------------------------------------------------------- events */

function bindClick(element, handler) {
  if (element) {
    element.addEventListener("click", handler);
  }
}

if (el.setupForm) {
  el.setupForm.addEventListener("submit", (event) => {
    event.preventDefault();
    openAdminModal("local");
  });
}

bindClick(el.prepareGameBtn, (event) => {
  event.preventDefault();
  playTapSound();
  openAdminModal("local");
});

bindClick(el.readyBtn, () => {
  if (!state.currentQuestion) return;
  playTapSound();
  state.currentScreen = "guessing";
  state.passConfirmed = true;
  el.passOverlay?.classList.add("hidden");
  scrollToGameCard("smooth");
  const activeMode = getActiveMode();
  activeMode.onReady(state.currentQuestion);

  let remainingSeconds =
    typeof state.currentQuestion.remaining_seconds === "number"
      ? state.currentQuestion.remaining_seconds
      : null;
  const session = loadActiveMatchSession();
  if (
    session &&
    session.activeQuestionId === state.currentQuestion.question_id &&
    session.timerEndTimeMs
  ) {
    const clientRemaining = Math.max(0, (session.timerEndTimeMs - Date.now()) / 1000);
    if (remainingSeconds !== null) {
      remainingSeconds = Math.min(remainingSeconds, clientRemaining);
    } else {
      remainingSeconds = clientRemaining;
    }
  }

  startTimer(state.currentQuestion.round_length, getActiveMode, remainingSeconds);
  saveActiveMatchSession();
  markShortcutCooldown(20);
});

bindClick(el.submitAnswer, () => {
  const isTimedOut = Boolean(state.timedOut);
  if (challenge.isActive()) {
    challenge.submitAnswer(isTimedOut).catch((err) => showAlert(err.message || err));
    return;
  }
  submitAnswer(isTimedOut).catch((err) => showAlert(err.message || err));
});

bindClick(el.nextRound, () => {
  playTapSound();
  if (challenge.isActive()) {
    challenge.handleNextRound();
    return;
  }
  handleNextRound().catch((err) => showAlert(err.message || err));
});

bindClick(el.gameEndedLobbyBtn, () => {
  playTapSound();
  returnToSetup();
});

bindClick(el.shareSummaryBtn, () => {
  playTapSound();
  shareMatchSummary(state.lastSummary);
});

bindClick(el.summaryPlayAgainBtn, () => {
  playTapSound();
  restartSameGame();
});

bindClick(el.langToggleBtn, () => {
  playTapSound();
  toggleLanguage();
  refreshActiveScreenLanguage();
});

bindClick(el.audioToggleBtn, () => {
  toggleAudio();
  updateAudioUi();
});

bindClick(el.gameExitBtn, () => {
  playTapSound();
  handleAbandonGame("exit");
});

bindClick(el.gameRestartBtn, () => {
  if (challenge.isActive()) return;
  playTapSound();
  handleAbandonGame("restart");
});

bindClick(el.revealRestartBtn, () => {
  if (challenge.isActive()) return;
  playTapSound();
  handleAbandonGame("restart");
});

bindClick(el.revealExitBtn, () => {
  playTapSound();
  handleAbandonGame("exit");
});

bindClick(el.refreshLeaderboard, () => {
  playTapSound();
  loadLeaderboard().catch((err) => showAlert(err.message || err));
});

bindClick(el.leaderboardHead, handleSortClick);

window.addEventListener("resize", () => {
  refitAllMaps();
  syncFullscreenButtons();
});

window.addEventListener("beforeunload", handleBeforeUnload);

[el.roundCount, el.roundLength].forEach((control) => {
  if (control) {
    control.addEventListener("change", () => {
      loadLeaderboard().catch((err) => console.warn("Leaderboard refresh error:", err));
    });
  }
});

bindGlobalShortcuts({
  onSubmitAnswer: () => {
    const isTimedOut = Boolean(state.timedOut);
    if (challenge.isActive()) {
      challenge.submitAnswer(isTimedOut).catch((err) => showAlert(err.message || err));
      return;
    }
    submitAnswer(isTimedOut).catch((err) => showAlert(err.message || err));
  },
  onNextRound: () => {
    if (challenge.isActive()) {
      challenge.handleNextRound();
      return;
    }
    handleNextRound().catch((err) => showAlert(err.message || err));
  },
  onPlayerReady: () => {
    if (!el.passOverlay.classList.contains("hidden")) {
      el.readyBtn.click();
    }
  },
  onToggleFullscreen: () => {
    if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => { });
      return;
    }
    if (state.currentScreen === "reveal") {
      if (el.revealShuffleMapShell && !el.revealShuffleMapShell.classList.contains("hidden")) {
        toggleMapFullscreen(el.revealShuffleMapShell);
      } else {
        toggleMapFullscreen(el.revealMapShell);
      }
    } else if (state.currentScreen === "summary") {
      toggleMapFullscreen(el.journeyMapShell);
    } else if (state.currentScreen === "guessing") {
      const mode = getActiveMode();
      if (mode?.toggleMapFullscreen) {
        mode.toggleMapFullscreen();
      } else {
        toggleMapFullscreen();
      }
    }
  },
  onTogglePhotoFullscreen: () => {
    const activeMode = getActiveMode();
    activeMode?.togglePhotoFullscreen?.();
  },
  onToggleAudio: () => {
    toggleAudio();
    updateAudioUi();
  },
  onToggleLanguage: () => {
    toggleLanguage();
    refreshActiveScreenLanguage();
  },
  onReturnToLobby: () => {
    if (challenge.isActive() || isGameActive()) {
      handleAbandonGame("exit");
    } else if (!el.summaryCard.classList.contains("hidden") || (el.challengeCard && !el.challengeCard.classList.contains("hidden"))) {
      returnToSetup();
    }
  },
  onRestartMatch: () => {
    if (challenge.isActive()) {
      return;
    }
    if (isGameActive()) {
      handleAbandonGame("restart");
    } else if (!el.summaryCard.classList.contains("hidden")) {
      restartSameGame().catch((err) => showAlert(err.message || err));
    }
  },
  onToggleMapLayer: (layerType) => {
    updateMapLayerControls(layerType);
  },
});

function refreshActiveScreenLanguage() {
  applyLanguage();
  applyAuthUi();
  updateLanguageUi();
  updateAudioUi();
  updateThemeUi();
  renderSyncStatus(getLastSyncStatus());
  refreshFilterComponentsLanguage();
  updateLeaderboardScope();
  renderLeaderboard();
  refreshRoundMeta();
  refreshMapsLanguage();
  refreshTimerLanguage();
  refreshGameLanguage();
  refreshRevealLanguage();
  refreshChallengesPageLanguage();
  refreshReportedPageLanguage();
  refreshStatsPageLanguage();
  refreshReplayPageLanguage();
  challenge.refreshLanguage?.();
  const activeMode = getActiveMode();
  activeMode?.refreshHelpModal?.(state.currentQuestion);
  if (state.lastSummary && !el.summaryCard.classList.contains("hidden")) {
    const lang = getLocale();
    api(`/api/match/${encodeURIComponent(state.matchId)}/summary?lang=${encodeURIComponent(lang)}`)
      .then((summary) => {
        state.lastSummary = summary;
        renderSummaryContent(summary);
        renderPolaroidGallery(state.roundHistory);
      })
      .catch((err) => {
        console.warn("Failed to refresh summary language:", err);
        refreshSummaryLanguage();
      });
  }
}

async function initUiConfig() {
  try {
    const isPlayRoute = typeof window !== "undefined" && window.location.pathname.startsWith("/play/");
    const config = await api(isPlayRoute ? "/play/api/ui-config" : "/api/ui-config");
    applyUiConfig(config);
  } catch (err) {
    console.warn("Using default UI config:", err);
  }
}

function applyUiConfig(config) {
  if (!config) return;
  if (config.photo_provider) {
    state.photoProvider = config.photo_provider;
    if (config.photo_provider !== "immich") {
      const sourcesRow = document.querySelector(".filter-sources-row");
      if (sourcesRow) {
        sourcesRow.style.display = "none";
      }
      if (el.includeSharedCheckbox) {
        el.includeSharedCheckbox.checked = false;
      }
    }
  }
  if (config.immich_web_url) {
    state.immichWebUrl = config.immich_web_url;
  }
  if (config.tile_config) {
    state.tileConfig = config.tile_config;
  }
  let languageChanged = false;
  if (config.language && !localStorage.getItem("snapguess_language")) {
    const lang = normalizeLanguage(config.language);
    if (lang) {
      languageChanged = lang !== state.language;
      state.language = lang;
      localStorage.setItem("snapguess_language", lang);
      updateLanguageUi();
    }
  }
  if (languageChanged) {
    refreshActiveScreenLanguage();
  } else {
    applyLanguage();
  }
}

let isLobbyInitialized = false;
let lobbyInitPromise = null;

async function ensureLobbyInitialized() {
  if (isLobbyInitialized) return;
  if (lobbyInitPromise) return lobbyInitPromise;

  lobbyInitPromise = (async () => {
    try {
      if (hasRole("creator")) {
        initPlayerInput();
        initWheelScrolls();
        await initLibraries();
        await loadLeaderboard();
      }
      isLobbyInitialized = true;
    } catch (err) {
      console.error("Lobby initialization failed:", err);
    } finally {
      lobbyInitPromise = null;
    }
  })();

  return lobbyInitPromise;
}

setEnsureLobbyInitializedFn(ensureLobbyInitialized);

/**
 * Apply role-based visibility to navigation buttons, setup/home cards, and identity badge.
 */
function applyAuthUi() {
  const role = state.auth.role;
  document.documentElement.setAttribute("data-role", role);

  // Nav buttons: hide for guests (Challenges, Players, Replays)
  if (el.challengesNavBtn) el.challengesNavBtn.classList.toggle("hidden", !hasRole("user"));
  if (el.statsNavBtn) el.statsNavBtn.classList.toggle("hidden", !hasRole("user"));
  if (el.replaysNavBtn) el.replaysNavBtn.classList.toggle("hidden", !hasRole("user"));

  // Setup card vs Home card (when on lobby or home card)
  const isLobby = !el.setupCard?.classList.contains("hidden") || !el.homeCard?.classList.contains("hidden");
  if (isLobby || window.location.pathname === "/" || window.location.pathname === "") {
    if (el.setupCard) el.setupCard.classList.toggle("hidden", role !== "creator");
    if (el.homeCard) el.homeCard.classList.toggle("hidden", role === "creator");
    if (el.leaderboardCard) el.leaderboardCard.classList.toggle("hidden", role !== "creator");
  }

  // Identity badge
  if (el.identityBadge) {
    if (role === "guest") {
      el.identityBadge.classList.add("hidden");
    } else {
      const displayName =
        state.auth.name ||
        (state.auth.email ? state.auth.email.split("@")[0] : (role === "creator" ? "Host" : "Player"));
      const roleLabel = role === "creator" ? t("auth.role_creator") : t("auth.role_player");
      const roleI18nKey = role === "creator" ? "auth.role_creator" : "auth.role_player";
      const initial = playerInitial(displayName);
      const color = playerColor(displayName);
      el.identityBadge.innerHTML = `
        <span class="identity-avatar user-gold-avatar" style="background:${escapeHtml(color)};">${escapeHtml(initial)}</span>
        <span class="identity-name">${escapeHtml(displayName)}</span>
        <span class="identity-sep">·</span>
        <span class="identity-role" data-i18n="${roleI18nKey}">${escapeHtml(roleLabel)}</span>
      `;
      el.identityBadge.classList.remove("hidden");
    }
  }

  syncCreatorName();
}

/**
 * Wire up interactive events for #home-card (challenge code join + quick links).
 */
function initPlayerProfileLinks() {
  document.addEventListener("click", (event) => {
    const link = event.target instanceof Element
      ? event.target.closest("a.player-profile-link")
      : null;
    if (!link) return;

    const href = link.getAttribute("href");
    if (!href || !href.startsWith("/players/")) return;

    event.preventDefault();
    navigate(href);
  });
}

function initHomeCard() {
  function handleJoin() {
    const raw = el.homeChallengeCodeInput ? el.homeChallengeCodeInput.value.trim() : "";
    if (!raw) {
      if (el.homeJoinError) {
        el.homeJoinError.textContent = t("home.invalid_code");
        el.homeJoinError.classList.remove("hidden");
      }
      return;
    }

    let token = raw;
    const playMatch = raw.match(/\/play\/([^/?#]+)/i);
    if (playMatch) {
      token = playMatch[1];
    }
    token = token.trim();
    if (!token || !/^[a-zA-Z0-9_-]{3,64}$/.test(token)) {
      if (el.homeJoinError) {
        el.homeJoinError.textContent = t("home.invalid_code");
        el.homeJoinError.classList.remove("hidden");
      }
      return;
    }

    if (el.homeJoinError) {
      el.homeJoinError.classList.add("hidden");
    }
    playTapSound();
    navigate(`/play/${encodeURIComponent(token)}`);
  }

  if (el.homeJoinBtn) {
    el.homeJoinBtn.addEventListener("click", handleJoin);
  }
  if (el.homeChallengeCodeInput) {
    el.homeChallengeCodeInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        handleJoin();
      }
    });
    el.homeChallengeCodeInput.addEventListener("input", () => {
      if (el.homeJoinError && !el.homeJoinError.classList.contains("hidden")) {
        el.homeJoinError.classList.add("hidden");
      }
    });
  }

  const quickChallenges = document.getElementById("home-quick-challenges");
  if (quickChallenges) {
    quickChallenges.addEventListener("click", (e) => {
      e.preventDefault();
      navigate("/challenges");
    });
  }
  const quickPlayers = document.getElementById("home-quick-players");
  if (quickPlayers) {
    quickPlayers.addEventListener("click", (e) => {
      e.preventDefault();
      navigate("/players");
    });
  }
  const quickReplays = document.getElementById("home-quick-replays");
  if (quickReplays) {
    quickReplays.addEventListener("click", (e) => {
      e.preventDefault();
      navigate("/replays");
    });
  }
}

(async function bootstrap() {
  initSegmentedControls();
  initReportModal();
  initAdminModal();
  initChallengesPage();
  initReportedPage();
  initStats();
  initReplay();
  initSettingsMenu();
  initPwaInstall();
  initTheme();

  if (el.homeNavBtn) {
    el.homeNavBtn.addEventListener("click", (e) => {
      e.preventDefault();
      playTapSound();
      navigate("/");
    });
  }

  if (el.challengesNavBtn) {
    el.challengesNavBtn.addEventListener("click", (e) => {
      e.preventDefault();
      playTapSound();
      navigate("/challenges");
    });
  }

  if (el.statsNavBtn) {
    el.statsNavBtn.addEventListener("click", (e) => {
      e.preventDefault();
      playTapSound();
      navigate("/players");
    });
  }

  if (el.replaysNavBtn) {
    el.replaysNavBtn.addEventListener("click", (e) => {
      e.preventDefault();
      playTapSound();
      navigate("/replays");
    });
  }

  initDialogModal();
  initMapFullscreenControls();
  updateHeaderChallengeBadge();
  refreshActiveScreenLanguage();
  syncFullscreenButtons();
  initHomeCard();
  initPlayerProfileLinks();

  document.addEventListener("click", (e) => {
    const backBtn = e.target.closest("[data-action='back']");
    if (backBtn) {
      e.preventDefault();
      playTapSound();
      const fallback = backBtn.dataset.fallback || "/";
      navigateBack(fallback);
    }
  });

  setNavigationGuard(async (toRoute, fromRoute) => {
    if (!canAccessRoute(toRoute.type, state.auth.role)) {
      const msg = state.auth.role === "guest" ? t("auth.access_restricted_user") : t("auth.access_restricted_creator");
      showShareToast(msg);
      return false;
    }
    const isStandardGame = fromRoute.type === RouteType.GAME_ACTIVE && isGameActive();
    const isChallengeGame = fromRoute.type === RouteType.CHALLENGE && challenge.isGameActive();
    if ((isStandardGame || isChallengeGame) && toRoute.path !== fromRoute.path) {
      const confirmed = await showConfirmDialog({
        title: t("game.abandon_title"),
        message: t("game.abandon_exit_message"),
        confirmText: t("game.abandon_exit_btn"),
        cancelText: t("common.cancel"),
        isDanger: true,
        icon: "danger",
      });
      if (confirmed) {
        clearTimer();
        if (isChallengeGame) {
          challenge.reset();
        } else {
          clearActiveMatchSession();
        }
        return true;
      }
      return false;
    }
    return true;
  });

  // ---------- Auth init: fetch role and apply UI visibility ----------
  const defaultRole = window.location.pathname.startsWith("/play/") ? "guest" : "creator";
  try {
    const authData = await getAuthMe();
    state.auth.role = authData.role || defaultRole;
    state.auth.email = authData.email || null;
    state.auth.name = authData.name || null;
    state.auth.authenticated = Boolean(authData.authenticated);
    state.auth.lock_player_name = Boolean(authData.lock_player_name);
  } catch (err) {
    console.warn(`Auth fetch failed, defaulting to ${defaultRole}:`, err);
    state.auth.role = defaultRole;
  }
  applyAuthUi();

  if (
    typeof window !== "undefined" &&
    (window.location.hostname === "localhost" ||
      window.location.hostname === "127.0.0.1" ||
      window.location.hostname === "0.0.0.0" ||
      window.__SNAPGUESS_TEST__)
  ) {
    window.__state = state;
  }

  // Fast background config sync
  initUiConfig().catch((err) => console.warn("UI config error:", err));

  // Background load challenges to populate header challenges badge and preheat challenges page
  if (hasRole("user")) {
    loadChallengesList().catch((err) => console.warn("Challenges startup error:", err));
  }

  // Initialize router immediately so non-lobby routes display instantly without flash of lobby
  initRouter(handleRoute);

  const initialRoute = parseRoute(window.location.pathname + window.location.search);
  if (initialRoute.type === RouteType.LOBBY) {
    ensureLobbyInitialized().catch((err) => console.warn("Lobby startup error:", err));
  }

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker
      .register("/sw.js")
      .then((reg) => {
        reg.addEventListener("updatefound", () => {
          const installing = reg.installing;
          if (installing) {
            installing.addEventListener("statechange", () => {
              if (
                installing.state === "installed" &&
                navigator.serviceWorker.controller
              ) {
                console.info("New service worker version available.");
              }
            });
          }
        });
      })
      .catch((err) => console.warn("Service worker registration failed:", err));
  }
})();
