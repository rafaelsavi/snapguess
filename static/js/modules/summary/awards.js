import { el, state } from "../state.js";
import { t } from "../i18n.js";
import { parseRoundDurationSeconds } from "../timer.js";

function createEmptyAwardStat(totalDurationSec = 0) {
  return {
    totalDistanceKm: 0,
    distanceCount: 0,
    totalDateDiffDays: 0,
    dateCount: 0,
    perfectLocationCount: 0,
    perfectDateCount: 0,
    perfectRounds: 0,
    timedOutCount: 0,
    fastRoundCount: 0,
    totalDurationSec: Number(totalDurationSec) || 0,
  };
}

/**
 * Deterministically reconstruct per-player award statistics from persisted replay rounds,
 * challenge leaderboard guesses/rounds, or in-memory session fallback stats.
 */
export function buildAwardStats(
  summary = {},
  { replayData = null, challengeData = null, fallbackPlayerStats = null } = {}
) {
  const isChallenge = Boolean(
    summary?.is_challenge ||
    summary?.play_mode === "challenge" ||
    summary?.challenge_id ||
    challengeData ||
    replayData?.play_mode === "challenge" ||
    replayData?.challenge_id
  );
  const totalRounds =
    summary?.total_rounds ||
    summary?.rounds_played ||
    challengeData?.total_rounds ||
    replayData?.rounds ||
    1;
  const maxPoints = summary?.score_max_points || state?.scoreMaxPoints || 100;
  const hasLoc =
    summary?.location_mode !== undefined
      ? Boolean(summary.location_mode)
      : (challengeData ? challengeData.location_mode !== false : replayData?.location_mode !== false);
  const hasDate =
    summary?.date_mode !== undefined
      ? Boolean(summary.date_mode)
      : (challengeData ? challengeData.date_mode !== false : replayData?.date_mode !== false);
  const roundLength =
    summary?.round_length ||
    challengeData?.round_length ||
    replayData?.round_length ||
    summary?.config?.round_length ||
    challengeData?.config?.round_length ||
    replayData?.config?.round_length ||
    null;
  const roundDurationSec = roundLength ? parseRoundDurationSeconds(roundLength) : null;
  const fastThresholdSec =
    typeof roundDurationSec === "number" && roundDurationSec > 0 ? roundDurationSec / 2 : null;

  const rawPlayers = summary?.players || challengeData?.leaderboard || replayData?.players || [];
  const eligiblePlayers = isChallenge
    ? rawPlayers.filter((p) => p.is_finished || (p.completed_rounds != null && p.completed_rounds >= totalRounds))
    : rawPlayers;

  // 1. Reconstruct from replayData.rounds_data (authoritative 1-entry-per-player-per-round structure)
  if (Array.isArray(replayData?.rounds_data) && replayData.rounds_data.length > 0) {
    const stats = {};
    eligiblePlayers.forEach((p) => {
      const name = typeof p === "string" ? p : p.player_name;
      if (name) {
        stats[name] = createEmptyAwardStat(p.total_time_seconds || 0);
      }
    });

    const computedDuration = {};
    replayData.rounds_data.forEach((round) => {
      const isShuffleRound = (round.game_mode || summary?.game_mode || replayData?.game_mode) === "unshuffle";
      (round.player_guesses || []).forEach((g) => {
        const pStats = stats[g.player_name];
        if (!pStats) return;

        const locScore = g.location_score;
        const dateScore = g.date_score;
        const hasShuffleFlags =
          isShuffleRound &&
          Array.isArray(g.unshuffle_guesses) &&
          g.unshuffle_guesses.length > 0;
        const isLocPerfect = Boolean(
          hasLoc &&
          (hasShuffleFlags && g.unshuffle_guesses.some((ug) => ug.is_correct_location != null)
            ? g.unshuffle_guesses.every((ug) => Boolean(ug.is_correct_location))
            : (locScore >= maxPoints || (!isShuffleRound && g.distance_km !== null && g.distance_km !== undefined && g.distance_km === 0)))
        );
        const isDatePerfect = Boolean(
          hasDate &&
          (hasShuffleFlags && g.unshuffle_guesses.some((ug) => ug.is_correct_date_order != null)
            ? g.unshuffle_guesses.every((ug) => Boolean(ug.is_correct_date_order))
            : (dateScore >= maxPoints || (!isShuffleRound && g.date_diff_days !== null && g.date_diff_days !== undefined && g.date_diff_days === 0)))
        );

        if (g.distance_km != null) {
          pStats.totalDistanceKm += Number(g.distance_km);
          pStats.distanceCount += 1;
        }
        if (g.date_diff_days != null) {
          pStats.totalDateDiffDays += Number(g.date_diff_days);
          pStats.dateCount += 1;
        }
        if (isLocPerfect) pStats.perfectLocationCount += 1;
        if (isDatePerfect) pStats.perfectDateCount += 1;
        const allLocPerfect = !hasLoc || isLocPerfect;
        const allDatePerfect = !hasDate || isDatePerfect;
        if (allLocPerfect && allDatePerfect && (hasLoc || hasDate)) {
          pStats.perfectRounds += 1;
        }

        const timedOut = Boolean(g.timed_out);
        const timeTaken = Number(g.time_taken_seconds ?? 0);
        computedDuration[g.player_name] = (computedDuration[g.player_name] || 0) + Math.max(0, timeTaken);
        if (timedOut) {
          pStats.timedOutCount += 1;
        } else if (fastThresholdSec !== null && timeTaken >= 0 && timeTaken <= fastThresholdSec) {
          pStats.fastRoundCount += 1;
        }
      });
    });

    Object.entries(stats).forEach(([name, st]) => {
      if (!st.totalDurationSec && computedDuration[name]) {
        st.totalDurationSec = computedDuration[name];
      }
    });
    return stats;
  }

  // 2. Reconstruct from ChallengeLeaderboardResponse (round_guesses + authoritative rounds)
  const roundGuesses = challengeData?.round_guesses || summary?.round_guesses || [];
  const challengeRounds = challengeData?.rounds || [];
  if (roundGuesses.length > 0 || challengeRounds.length > 0) {
    const stats = {};
    eligiblePlayers.forEach((p) => {
      const name = typeof p === "string" ? p : p.player_name;
      if (name) {
        stats[name] = createEmptyAwardStat(p.total_time_seconds || 0);
      }
    });

    const playerRoundGuesses = new Map();
    const seenTimingRounds = new Set();

    // Prefer authoritative per-round timing & timeout records when available
    challengeRounds.forEach((r) => {
      const pStats = stats[r.player_name];
      if (!pStats) return;
      const roundKey = `${r.player_name}_${r.round_index}`;
      seenTimingRounds.add(roundKey);
      const timedOut = Boolean(r.timed_out);
      const timeTaken = Number(r.time_taken_seconds ?? 0);
      if (timedOut) {
        pStats.timedOutCount += 1;
      } else if (fastThresholdSec !== null && timeTaken >= 0 && timeTaken <= fastThresholdSec) {
        pStats.fastRoundCount += 1;
      }
    });

    roundGuesses.forEach((g) => {
      const pStats = stats[g.player_name];
      if (!pStats) return;

      const pp = g.pinpoint;
      const ash = g.unshuffle;
      const isLocPerfect = Boolean(
        hasLoc &&
        (ash?.is_correct_location ||
          (pp && (g.location_points >= maxPoints || (pp.distance_km !== null && pp.distance_km !== undefined && pp.distance_km === 0))))
      );
      const isDatePerfect = Boolean(
        hasDate &&
        (ash?.is_correct_date_order ||
          (pp && (g.date_points >= maxPoints || (pp.date_diff_days !== null && pp.date_diff_days !== undefined && pp.date_diff_days === 0))))
      );

      if (pp?.distance_km != null) {
        pStats.totalDistanceKm += Number(pp.distance_km);
        pStats.distanceCount += 1;
      }
      if (pp?.date_diff_days != null) {
        pStats.totalDateDiffDays += Number(pp.date_diff_days);
        pStats.dateCount += 1;
      }

      const roundKey = `${g.player_name}_${g.round_index}`;
      if (!playerRoundGuesses.has(roundKey)) {
        playerRoundGuesses.set(roundKey, []);
      }
      playerRoundGuesses.get(roundKey).push({ g, isLocPerfect, isDatePerfect });

      if (!seenTimingRounds.has(roundKey)) {
        seenTimingRounds.add(roundKey);
        const timedOut = Boolean(g.timed_out);
        const timeTaken = Number(g.time_taken_seconds ?? 0);
        if (timedOut) {
          pStats.timedOutCount += 1;
        } else if (fastThresholdSec !== null && timeTaken >= 0 && timeTaken <= fastThresholdSec) {
          pStats.fastRoundCount += 1;
        }
      }
    });

    playerRoundGuesses.forEach((items) => {
      const playerName = items[0].g.player_name;
      const pStats = stats[playerName];
      if (!pStats) return;
      const allLocPerfect = !hasLoc || items.every((i) => i.isLocPerfect);
      const allDatePerfect = !hasDate || items.every((i) => i.isDatePerfect);
      if (hasLoc && allLocPerfect) pStats.perfectLocationCount += 1;
      if (hasDate && allDatePerfect) pStats.perfectDateCount += 1;
      if (allLocPerfect && allDatePerfect && (hasLoc || hasDate)) {
        pStats.perfectRounds += 1;
      }
    });

    return stats;
  }

  // 3. Fallback to in-memory session stats
  return fallbackPlayerStats || {};
}

export function renderAwards(summary, playerStats = {}, targetContainer = null, insertAfterEl = null) {
  const container = targetContainer || el.summaryCard;
  const referenceEl = insertAfterEl || (targetContainer ? targetContainer.querySelector(".summary-winner, .podium") || targetContainer.firstElementChild : el.summaryWinner);
  if (!container || !referenceEl) return;

  // Remove any existing awards row
  const existingAwards = container.querySelector(".awards-row");
  if (existingAwards) existingAwards.remove();

  const awards = [];
  const summaryByName = new Map((summary.players || []).map((player) => [player.player_name, player]));

  const pickAwardWinner = (metricKey, tieBreakValueFn, { tieBreakPreferHigher = true, filterFn = null } = {}) => {
    let bestName = null;
    let bestMetricValue = -Infinity;
    let bestTieValue = null;
    let hasTie = false;

    for (const [name, stats] of Object.entries(playerStats)) {
      if (filterFn && !filterFn(name, stats)) {
        continue;
      }

      const metricValue = stats[metricKey] ?? 0;
      if (metricValue < 1) {
        continue;
      }

      if (metricValue > bestMetricValue) {
        bestName = name;
        bestMetricValue = metricValue;
        bestTieValue = tieBreakValueFn ? tieBreakValueFn(name) : null;
        hasTie = false;
      } else if (metricValue === bestMetricValue) {
        if (tieBreakValueFn) {
          const tieValue = tieBreakValueFn(name);
          const isBetter = tieBreakPreferHigher ? tieValue > bestTieValue : tieValue < bestTieValue;
          const isWorse = tieBreakPreferHigher ? tieValue < bestTieValue : tieValue > bestTieValue;

          if (isBetter) {
            bestName = name;
            bestMetricValue = metricValue;
            bestTieValue = tieValue;
            hasTie = false;
          } else if (isWorse) {
            // Current leader remains ahead; no tie
          } else {
            hasTie = true;
          }
        } else {
          hasTie = true;
        }
      }
    }

    return hasTie ? null : bestName;
  };

  const isUnshuffle = summary.game_mode === "unshuffle";

  // 1. Sniper — most perfect location guesses (0 km / max points)
  if (summary.location_mode && !isUnshuffle) {
    const bestSniper = pickAwardWinner("perfectLocationCount", (name) => summaryByName.get(name)?.location_score ?? -1);
    if (bestSniper) {
      awards.push({
        titleKey: "award.sniper",
        descKey: "award.sniper_desc",
        descArgs: [playerStats[bestSniper]?.perfectLocationCount ?? 0],
        player: bestSniper,
      });
    }
  }

  // 2. Time Traveler — most perfect date guesses (0 days / exact month / max points)
  if (summary.date_mode && !isUnshuffle) {
    const bestTimeTraveler = pickAwardWinner("perfectDateCount", (name) => summaryByName.get(name)?.date_score ?? -1);
    if (bestTimeTraveler) {
      awards.push({
        titleKey: "award.time_traveler",
        descKey: "award.time_traveler_desc",
        descArgs: [playerStats[bestTimeTraveler]?.perfectDateCount ?? 0],
        player: bestTimeTraveler,
      });
    }
  }

  // 3. Speed Demon — max fast rounds (<=50% max time) and 0 timeouts (timed games only)
  const roundLength = summary?.round_length || summary?.config?.round_length || null;
  const isUnlimited = roundLength === "unlimited";
  const speedDemonPlayer = isUnlimited
    ? null
    : pickAwardWinner("fastRoundCount", (name) => playerStats[name]?.totalDurationSec ?? Infinity, {
        tieBreakPreferHigher: false,
        filterFn: (name, stats) => stats.timedOutCount === 0,
      });

  if (speedDemonPlayer) {
    awards.push({
      titleKey: "award.speed_demon",
      descKey: "award.speed_demon_desc",
      descArgs: [playerStats[speedDemonPlayer]?.fastRoundCount ?? 0],
      player: speedDemonPlayer,
    });
  }

  if (awards.length === 0) return;

  const row = document.createElement("div");
  row.className = "awards-row";

  awards.forEach((award) => {
    const card = document.createElement("div");
    card.className = "award-card";

    const titleEl = document.createElement("div");
    titleEl.className = "award-title";
    titleEl.textContent = t(award.titleKey);

    const playerEl = document.createElement("div");
    playerEl.className = "award-player";
    playerEl.textContent = award.player;

    const descEl = document.createElement("div");
    descEl.className = "award-desc";
    descEl.textContent = award.descArgs ? t(award.descKey, ...award.descArgs) : t(award.descKey);

    card.append(titleEl, playerEl, descEl);
    row.appendChild(card);
  });

  // Insert awards after reference element
  referenceEl.after(row);
}

