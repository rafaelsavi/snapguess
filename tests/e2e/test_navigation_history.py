"""Playwright E2E tests for general back button strategy and in-app navigation history tracking."""

from __future__ import annotations

import re

import httpx
from playwright.async_api import Page, expect

from tests.e2e.conftest import start_date_only_match


async def test_replay_direct_navigation_falls_back_to_replays(page: Page) -> None:
    """When a user lands directly on a match replay from an external link (cold start),
    clicking the back button safely navigates to the Replays Catalog (/replays).
    """

    async def handle_replay_route(route):
        await route.fulfill(
            status=200,
            content_type='application/json',
            json={
                'match_id': 'mock-match-direct',
                'finished_at': '2026-03-01T12:00:00Z',
                'play_mode': 'local',
                'total_rounds': 1,
                'players': [{'player_name': 'Player 1', 'color': '#0f7c7f'}],
                'rounds': [
                    {
                        'round_number': 1,
                        'asset_id': 'asset-1',
                        'correct_lat': 10.0,
                        'correct_lon': 20.0,
                        'player_guesses': [
                            {
                                'player_name': 'Player 1',
                                'guess_lat': 10.1,
                                'guess_lon': 20.1,
                                'distance_km': 15.0,
                                'round_points': 4500,
                                'time_taken_seconds': 5.0,
                            }
                        ],
                    }
                ],
            },
        )

    await page.route('**/api/match/mock-match-direct/replay', handle_replay_route)

    # 1. Direct navigation (cold start)
    await page.goto('/game/mock-match-direct/replay')
    await expect(page.locator('#summary-card')).to_be_visible()
    await expect(page.locator('#review-header-replay')).to_be_visible()

    # 2. Click back button
    back_btn = page.locator('#replay-back-btn')
    await expect(back_btn).to_be_visible()
    await back_btn.click()

    # 3. Should safely fall back to /replays
    await expect(page.locator('#replays-page-card')).to_be_visible()
    assert '/replays' in page.url


async def test_replay_back_from_player_profile_returns_to_profile(page: Page) -> None:
    """When a user navigates to a replay from a player profile,
    clicking the back button returns to the player profile instead of /replays.
    """

    async def handle_profile_route(route):
        await route.fulfill(
            status=200,
            content_type='application/json',
            json={
                'player': {
                    'player_name': 'Alice',
                    'avatar_color': '#ff5722',
                    'first_played_at': '2026-01-01T12:00:00Z',
                    'matches_played': 1,
                    'matches_won': 1,
                    'win_rate_pct': 100.0,
                    'career_points': 5000,
                    'avg_accuracy_pct': 98.5,
                    'peak_match_accuracy_pct': 98.5,
                    'podiums_count': 1,
                },
                'analytics': {
                    'best_distance_km': 1.2,
                    'perfect_location_rounds_count': 1,
                    'avg_location_accuracy_pct': 98.5,
                    'avg_date_accuracy_pct': 95.0,
                    'exact_year_month_pct': 100.0,
                    'exact_year_pct': 100.0,
                    'perfect_date_rounds_count': 1,
                    'avg_response_time_seconds': 4.0,
                    'fastest_response_time_seconds': 4.0,
                    'total_active_time_seconds': 60,
                    'preferred_cadence': 'Casual',
                    'location_tiers': [],
                    'date_tiers': [],
                    'mode_mastery': [],
                },
                'recent_matches': [
                    {
                        'match_id': 'alice-match-1',
                        'game_mode': 'pinpoint',
                        'played_at': '2026-03-01T12:00:00Z',
                        'rank': 1,
                        'total_score': 5000,
                        'accuracy_pct': 98.5,
                        'is_winner': True,
                    }
                ],
            },
        )

    async def handle_replay_route(route):
        await route.fulfill(
            status=200,
            content_type='application/json',
            json={
                'match_id': 'alice-match-1',
                'finished_at': '2026-03-01T12:00:00Z',
                'play_mode': 'local',
                'total_rounds': 1,
                'players': [{'player_name': 'Alice', 'color': '#ff5722'}],
                'rounds': [
                    {
                        'round_number': 1,
                        'asset_id': 'asset-alice',
                        'correct_lat': 48.85,
                        'correct_lon': 2.35,
                        'player_guesses': [
                            {
                                'player_name': 'Alice',
                                'guess_lat': 48.86,
                                'guess_lon': 2.36,
                                'distance_km': 1.2,
                                'round_points': 5000,
                                'time_taken_seconds': 4.0,
                            }
                        ],
                    }
                ],
            },
        )

    await page.route('**/api/players/Alice/profile*', handle_profile_route)
    await page.route('**/api/match/alice-match-1/replay', handle_replay_route)

    # 1. Start at Alice's profile
    await page.goto('/players/Alice')
    await expect(page.locator('#stats-page-card')).to_be_visible()
    await expect(page.locator('.player-hero-name')).to_have_text('Alice')

    # 2. Click "Watch Replay" link in recent matches table
    watch_link = page.locator('a.replay-action-btn').first
    await expect(watch_link).to_be_visible()
    await watch_link.click()

    # 3. Arrive at match replay
    await expect(page.locator('#summary-card')).to_be_visible()
    await expect(page.locator('#review-header-replay')).to_be_visible()
    assert '/game/alice-match-1/replay' in page.url

    # 4. Click back button
    back_btn = page.locator('#replay-back-btn')
    await expect(back_btn).to_be_visible()
    await back_btn.click()

    # 5. Must return to Alice's profile (/players/Alice), NOT /replays
    await expect(page.locator('#stats-page-card')).to_be_visible()
    await expect(page.locator('.player-hero-name')).to_have_text('Alice')
    assert '/players/Alice' in page.url


async def test_nav_tab_clears_query_params_and_preserves_back_history(page: Page) -> None:
    """Clicking Players or Replays nav tabs clears query params/inputs, while filtering keeps appIndex intact."""

    async def handle_players_route(route):
        await route.fulfill(
            status=200,
            content_type='application/json',
            json=[
                {
                    'player_name': 'Alice',
                    'avatar_color': '#ff5722',
                    'matches_played': 3,
                    'win_rate_pct': 66.7,
                    'career_points': 12500,
                    'last_played_at': '2026-03-01T12:00:00Z',
                }
            ],
        )

    async def handle_profile_route(route):
        await route.fulfill(
            status=200,
            content_type='application/json',
            json={
                'player': {
                    'player_name': 'Alice',
                    'avatar_color': '#ff5722',
                    'first_played_at': '2026-01-01T12:00:00Z',
                    'matches_played': 1,
                    'matches_won': 1,
                    'win_rate_pct': 100.0,
                    'career_points': 5000,
                    'avg_accuracy_pct': 98.5,
                    'peak_match_accuracy_pct': 98.5,
                    'podiums_count': 1,
                },
                'analytics': {
                    'best_distance_km': 1.2,
                    'perfect_location_rounds_count': 1,
                    'avg_location_accuracy_pct': 98.5,
                    'avg_date_accuracy_pct': 95.0,
                    'exact_year_month_pct': 100.0,
                    'exact_year_pct': 100.0,
                    'perfect_date_rounds_count': 1,
                    'avg_response_time_seconds': 4.0,
                    'fastest_response_time_seconds': 4.0,
                    'total_active_time_seconds': 60,
                    'preferred_cadence': 'Casual',
                    'location_tiers': [],
                    'date_tiers': [],
                    'mode_mastery': [],
                },
                'recent_matches': [],
            },
        )

    async def handle_matches_route(route):
        await route.fulfill(
            status=200,
            content_type='application/json',
            json=[
                {
                    'match_id': 'replay-alice-1',
                    'played_at': '2026-03-01T12:00:00Z',
                    'game_mode': 'unshuffle',
                    'play_mode': 'challenge',
                    'total_rounds': 3,
                    'top_accuracy_pct': 92.0,
                    'player_count': 2,
                    'winner_name': 'Alice',
                    'players': [
                        {'player_name': 'Alice', 'color': '#ff5722', 'total_score': 4600, 'accuracy_pct': 92.0}
                    ],
                }
            ],
        )

    await page.route('**/api/players?*', handle_players_route)
    await page.route('**/api/players/Alice/profile*', handle_profile_route)
    await page.route('**/api/matches?*', handle_matches_route)

    # 1. Players query param clearing via #stats-nav-btn
    await page.goto('/players?search=Alice&sort=name')
    await expect(page.locator('#stats-page-card')).to_be_visible()
    await expect(page.locator('#stats-players-search')).to_have_value('Alice')
    await expect(page.locator('#stats-players-sort')).to_have_value('name')

    await page.locator('#stats-nav-btn').click()
    await page.wait_for_function("() => window.location.pathname === '/players' && window.location.search === ''")
    await expect(page.locator('#stats-players-search')).to_have_value('')
    await expect(page.locator('#stats-players-sort')).to_have_value('matches')

    # 2. Replays query param clearing via #replays-nav-btn
    await page.goto('/replays?search=Alice&mode=unshuffle&type=challenge&sort=oldest')
    await expect(page.locator('#replays-page-card')).to_be_visible()
    await expect(page.locator('#stats-replays-player-search')).to_have_value('Alice')
    await expect(page.locator('#stats-replays-mode-filter')).to_have_value('unshuffle')
    await expect(page.locator('#stats-replays-type-filter')).to_have_value('challenge')
    await expect(page.locator('#stats-replays-sort-select')).to_have_value('oldest')

    await page.locator('#replays-nav-btn').click()
    await page.wait_for_function("() => window.location.pathname === '/replays' && window.location.search === ''")
    await expect(page.locator('#stats-replays-player-search')).to_have_value('')
    await expect(page.locator('#stats-replays-mode-filter')).to_have_value('all')
    await expect(page.locator('#stats-replays-type-filter')).to_have_value('all')
    await expect(page.locator('#stats-replays-sort-select')).to_have_value('newest')

    # 3. Filtering in Players preserves appIndex so profile back returns to /players?search=Alice
    await page.goto('/')
    await page.locator('#stats-nav-btn').click()
    await expect(page.locator('#stats-page-card')).to_be_visible()

    await page.locator('#stats-players-search').fill('Alice')
    await page.wait_for_function(
        "() => window.location.pathname === '/players' && window.location.search === '?search=Alice'"
    )

    player_card = page.locator('.player-card[data-player="Alice"]')
    await expect(player_card).to_be_visible()
    await player_card.click()
    await expect(page.locator('.player-hero-name')).to_have_text('Alice')

    await page.locator('#profile-back-to-hub-btn').click()
    await page.wait_for_function(
        "() => window.location.pathname === '/players' && window.location.search === '?search=Alice'"
    )
    await expect(page.locator('#stats-players-search')).to_have_value('Alice')


async def _play_date_only_rounds_to_summary(page: Page, rounds: int = 5) -> None:
    """Complete all rounds of a date-only local match and wait for the summary route."""
    for _ in range(rounds):
        if await page.locator('#pass-overlay').is_visible():
            await page.locator('#ready-btn').click()
            await expect(page.locator('#pass-overlay')).to_be_hidden()
        await expect(page.locator('#guessing-ui')).to_be_visible()
        await page.locator('#date-guess-year').select_option('2021')
        await page.locator('#date-guess-month').select_option('6')
        await page.locator('#submit-answer').click()
        await expect(page.locator('#reveal-ui')).to_be_visible()
        next_btn = page.locator('#next-round')
        await expect(next_btn).to_be_visible()
        await next_btn.click()

    await expect(page).to_have_url(re.compile(r'/game/[^/]+/summary$'))
    await expect(page.locator('#summary-card')).to_be_visible()


async def test_local_game_finish_back_returns_to_setup(page: Page) -> None:
    """Finishing a local game replaces /game/:id so clicking #summary-back-btn returns to / in one click."""
    await page.goto('/')
    await start_date_only_match(page, rounds=5)
    await expect(page).to_have_url(re.compile(r'/game/[^/]+$'))

    await _play_date_only_rounds_to_summary(page, rounds=5)

    back_btn = page.locator('#summary-back-btn')
    await expect(back_btn).to_be_visible()
    await back_btn.click()

    await expect(page).to_have_url(re.compile(r'/$'))
    await expect(page.locator('#setup-card')).to_be_visible()
    await expect(page.locator('#summary-card')).to_be_hidden()


async def test_local_game_restart_and_play_again_back_returns_to_setup(page: Page) -> None:
    """Mid-game Restart and post-game Play Again replace history so Back from summary returns directly to /."""
    await page.goto('/')
    await start_date_only_match(page, rounds=5)
    await expect(page).to_have_url(re.compile(r'/game/[^/]+$'))
    first_match_url = page.url

    # 1. Mid-game Restart via confirmation dialog
    await expect(page.locator('#game-restart-btn')).to_be_visible()
    await page.locator('#game-restart-btn').click()
    dialog = page.locator('#app-dialog-modal')
    await expect(dialog).to_be_visible()
    await page.locator('#app-dialog-confirm-btn').click()
    await expect(dialog).to_be_hidden()

    await expect(page).to_have_url(re.compile(r'/game/[^/]+$'))
    await page.wait_for_function('(prevUrl) => window.location.href !== prevUrl', arg=first_match_url)
    second_match_url = page.url
    assert second_match_url != first_match_url

    # 2. Finish restarted match and click Play Again
    await _play_date_only_rounds_to_summary(page, rounds=5)
    play_again_btn = page.locator('#summary-play-again-btn')
    await expect(play_again_btn).to_be_visible()
    await play_again_btn.click()

    await expect(page).to_have_url(re.compile(r'/game/[^/]+$'))
    await page.wait_for_function('(prevUrl) => window.location.href !== prevUrl', arg=second_match_url)

    # 3. Finish Play Again match and click #summary-back-btn once
    await _play_date_only_rounds_to_summary(page, rounds=5)
    back_btn = page.locator('#summary-back-btn')
    await expect(back_btn).to_be_visible()
    await back_btn.click()

    await expect(page).to_have_url(re.compile(r'/$'))
    await expect(page.locator('#setup-card')).to_be_visible()
    await expect(page.locator('#game-ended-card')).to_be_hidden()


async def test_challenge_summary_cold_start_back_respects_role(page: Page, e2e_server: str) -> None:
    """Cold-start #summary-back-btn falls back to / for guests and /challenges for authenticated users."""
    async with httpx.AsyncClient(base_url=e2e_server) as client:
        res = await client.post(
            '/api/challenge/create',
            json={
                'title': 'Back Fallback Role Check',
                'creator_name': 'Host',
                'game_mode': 'pinpoint',
                'location_mode': False,
                'date_mode': True,
                'round_count': 5,
                'round_length': 'unlimited',
            },
        )
        assert res.status_code == 200
        token = res.json()['capability_token']

    auth_pattern = re.compile(r'/(?:play/)?api/auth/me$')

    # 1. Guest cold-start on /play/:token/summary -> falls back to / (Home) without access error
    await page.route(
        auth_pattern,
        lambda route: route.fulfill(
            status=200,
            json={'role': 'guest', 'email': None, 'name': None, 'authenticated': False},
        ),
    )
    await page.goto(f'/play/{token}/summary')
    await expect(page.locator('#summary-card')).to_be_visible()
    back_btn = page.locator('#summary-back-btn')
    await expect(back_btn).to_be_visible()
    await expect(back_btn).to_have_attribute('data-fallback', '/')

    await back_btn.click()
    await expect(page).to_have_url(re.compile(r'/$'))
    await expect(page.locator('#home-card')).to_be_visible()
    await expect(page.locator('.share-toast')).to_have_count(0)

    # 2. Authenticated user cold-start on /play/:token/summary -> falls back to /challenges
    await page.unroute(auth_pattern)
    await page.route(
        auth_pattern,
        lambda route: route.fulfill(
            status=200,
            json={'role': 'user', 'email': 'alice@example.com', 'name': 'Alice', 'authenticated': True},
        ),
    )
    await page.goto(f'/play/{token}/summary')
    await expect(page.locator('#summary-card')).to_be_visible()
    await expect(back_btn).to_be_visible()
    await expect(back_btn).to_have_attribute('data-fallback', '/challenges')

    await back_btn.click()
    await expect(page).to_have_url(re.compile(r'/challenges$'))
    await expect(page.locator('#challenges-page-card')).to_be_visible()


async def test_popstate_guard_preserves_history_on_cancel_and_confirm(page: Page) -> None:
    """Browser Back mid-game prompts confirmation and preserves appIndex on both Cancel and Confirm."""
    await page.goto('/')
    await start_date_only_match(page, rounds=5)
    await expect(page).to_have_url(re.compile(r'/game/[^/]+$'))
    match_url = page.url

    assert await page.evaluate('() => window.history.state?.appIndex') == 1

    # 1. Press Browser Back -> Cancel must stay on match and preserve appIndex === 1
    await page.go_back()
    dialog = page.locator('#app-dialog-modal')
    await expect(dialog).to_be_visible()
    await page.locator('#app-dialog-cancel-btn').click()
    await expect(dialog).to_be_hidden()

    await expect(page).to_have_url(match_url)
    await expect(page.locator('#game-card')).to_be_visible()
    assert await page.evaluate('() => window.history.state?.appIndex') == 1

    # 2. Press Browser Back again -> Confirm must return to / with appIndex === 0 and no duplicate /
    await page.go_back()
    await expect(dialog).to_be_visible()
    await page.locator('#app-dialog-confirm-btn').click()
    await expect(dialog).to_be_hidden()

    await expect(page).to_have_url(re.compile(r'/$'))
    await expect(page.locator('#setup-card')).to_be_visible()
    assert await page.evaluate('() => window.history.state?.appIndex') == 0


async def test_normal_back_navigation_does_not_duplicate_history(page: Page) -> None:
    """In-app Back from a profile leaves browser Back clean so one go_back returns directly to /."""
    await page.route(
        '**/api/players?*',
        lambda route: route.fulfill(
            status=200,
            content_type='application/json',
            json=[
                {
                    'player_name': 'Alice',
                    'avatar_color': '#ff5722',
                    'matches_played': 2,
                    'win_rate_pct': 50.0,
                    'career_points': 8000,
                    'last_played_at': '2026-03-01T12:00:00Z',
                }
            ],
        ),
    )
    await page.route(
        '**/api/players/Alice/profile*',
        lambda route: route.fulfill(
            status=200,
            content_type='application/json',
            json={
                'player': {
                    'player_name': 'Alice',
                    'avatar_color': '#ff5722',
                    'first_played_at': '2026-01-01T12:00:00Z',
                    'matches_played': 2,
                    'matches_won': 1,
                    'win_rate_pct': 50.0,
                    'career_points': 8000,
                    'avg_accuracy_pct': 85.0,
                    'peak_match_accuracy_pct': 92.0,
                    'podiums_count': 1,
                },
                'analytics': {
                    'best_distance_km': 2.5,
                    'perfect_location_rounds_count': 1,
                    'avg_location_accuracy_pct': 85.0,
                    'avg_date_accuracy_pct': 85.0,
                    'exact_year_month_pct': 50.0,
                    'exact_year_pct': 100.0,
                    'perfect_date_rounds_count': 1,
                    'avg_response_time_seconds': 5.0,
                    'fastest_response_time_seconds': 3.0,
                    'total_active_time_seconds': 60,
                    'preferred_cadence': 'Casual',
                    'location_tiers': [],
                    'date_tiers': [],
                    'mode_mastery': [],
                },
                'recent_matches': [],
            },
        ),
    )

    await page.goto('/')
    assert await page.evaluate('() => window.history.state?.appIndex') == 0

    await page.locator('#stats-nav-btn').click()
    await expect(page.locator('#stats-page-card')).to_be_visible()
    assert await page.evaluate('() => window.history.state?.appIndex') == 1

    await page.locator('.player-card[data-player="Alice"]').click()
    await expect(page.locator('.player-hero-name')).to_have_text('Alice')
    assert await page.evaluate('() => window.history.state?.appIndex') == 2

    await page.locator('#profile-back-to-hub-btn').click()
    await expect(page).to_have_url(re.compile(r'/players$'))
    assert await page.evaluate('() => window.history.state?.appIndex') == 1

    await page.go_back()
    await expect(page).to_have_url(re.compile(r'/$'))
    await expect(page.locator('#setup-card')).to_be_visible()
    assert await page.evaluate('() => window.history.state?.appIndex') == 0


async def test_abandon_local_game_exit_does_not_leave_dead_match_in_history(page: Page) -> None:
    """Confirming mid-game Exit replaces /game/:id so Browser Back from / does not hit Match in Progress."""
    await page.goto('/')
    await start_date_only_match(page, rounds=5)
    await expect(page).to_have_url(re.compile(r'/game/[^/]+$'))

    await page.locator('#game-exit-btn').click()
    dialog = page.locator('#app-dialog-modal')
    await expect(dialog).to_be_visible()
    await page.locator('#app-dialog-confirm-btn').click()
    await expect(dialog).to_be_hidden()

    await expect(page).to_have_url(re.compile(r'/$'))
    await expect(page.locator('#setup-card')).to_be_visible()

    await page.go_back()
    await expect(page.locator('#game-ended-card')).to_be_hidden()
    assert '/game/' not in page.url


async def test_prepare_modal_play_now_uses_spa_navigation_and_preserves_back_history(page: Page) -> None:
    """Clicking Play Now in the challenge creation modal uses SPA navigate() and preserves setup config on Back."""
    await page.goto('/')
    await page.evaluate(
        '() => { window.__spaAlive = true; '
        'window.__state.lastMatchConfig = { game_mode: "pinpoint", round_count: 20 }; }'
    )

    await page.locator('#mode-unshuffle-btn').click()
    await expect(page.locator('#mode-unshuffle-btn')).to_have_class(re.compile(r'\bactive\b'))

    await page.locator('#prepare-game-btn').click()
    modal = page.locator('#prepare-game-modal')
    await expect(modal).to_be_visible()

    await page.locator('#tab-challenge-game').click()
    creator_input = page.locator('#challenge-creator-name-input')
    if not (await creator_input.input_value()).strip():
        await creator_input.fill('Host')

    await page.locator('#challenge-generate-btn').click()
    play_now_btn = page.locator('#challenge-open-link-btn')
    await expect(play_now_btn).to_be_visible()
    await play_now_btn.click()

    await expect(modal).to_be_hidden()
    await expect(page).to_have_url(re.compile(r'/play/[^/]+$'))
    await expect(page.locator('#challenge-card')).to_be_visible()
    assert await page.evaluate('() => window.__spaAlive === true')
    assert await page.evaluate('() => window.history.state?.appIndex') == 1

    await page.go_back()
    await expect(page).to_have_url(re.compile(r'/$'))
    await expect(page.locator('#setup-card')).to_be_visible()
    await expect(page.locator('#mode-unshuffle-btn')).to_have_class(re.compile(r'\bactive\b'))


async def test_guest_summary_player_names_not_links_and_user_empty_states_hide_start_game(
    page: Page, e2e_server: str
) -> None:
    """Guests see plain text player names on challenge summary; non-creator users see Browse Challenges primary CTA."""
    async with httpx.AsyncClient(base_url=e2e_server) as client:
        res = await client.post(
            '/api/challenge/create',
            json={
                'title': 'Guest Podium Links Check',
                'creator_name': 'Host',
                'game_mode': 'pinpoint',
                'location_mode': False,
                'date_mode': True,
                'round_count': 5,
                'round_length': 'unlimited',
            },
        )
        assert res.status_code == 200
        token = res.json()['capability_token']

    auth_pattern = re.compile(r'/(?:play/)?api/auth/me$')

    # 1. Guest views /play/:token/summary with 2 finished players -> podium & table have 0 profile links
    await page.route(
        auth_pattern,
        lambda route: route.fulfill(
            status=200,
            json={'role': 'guest', 'email': None, 'name': None, 'authenticated': False},
        ),
    )
    await page.route(
        f'**/play/api/{token}/leaderboard*',
        lambda route: route.fulfill(
            status=200,
            content_type='application/json',
            json={
                'challenge_id': 'ch-guest-links',
                'title': 'Guest Podium Links Check',
                'game_mode': 'pinpoint',
                'location_mode': False,
                'date_mode': True,
                'total_rounds': 5,
                'is_game_over': True,
                'is_concluded': True,
                'leaderboard': [
                    {
                        'player_name': 'Alice',
                        'is_finished': True,
                        'completed_rounds': 5,
                        'total_score': 22000,
                        'is_winner': True,
                        'rank': 1,
                        'accuracy_pct': 88.0,
                    },
                    {
                        'player_name': 'Bob',
                        'is_finished': True,
                        'completed_rounds': 5,
                        'total_score': 18000,
                        'is_winner': False,
                        'rank': 2,
                        'accuracy_pct': 72.0,
                    },
                ],
                'rounds': [],
            },
        ),
    )

    await page.goto(f'/play/{token}/summary')
    await expect(page.locator('#summary-card')).to_be_visible()
    await expect(page.locator('.podium')).to_be_visible()
    await expect(page.locator('#summary-table tbody tr')).to_have_count(2)
    await expect(page.locator('#summary-card a.player-profile-link')).to_have_count(0)

    # 2. Regular User sees empty /replays and /players without host-only Play/Start Game button
    await page.unroute(auth_pattern)
    await page.route(
        auth_pattern,
        lambda route: route.fulfill(
            status=200,
            json={'role': 'user', 'email': 'alice@example.com', 'name': 'Alice', 'authenticated': True},
        ),
    )
    await page.route('**/api/matches?*', lambda route: route.fulfill(status=200, json=[]))
    await page.route('**/api/players?*', lambda route: route.fulfill(status=200, json=[]))

    await page.goto('/replays')
    await expect(page.locator('#replays-page-card')).to_be_visible()
    await expect(page.locator('#replay-empty-play-btn')).to_have_count(0)
    replay_chal_btn = page.locator('#replay-empty-challenge-btn')
    await expect(replay_chal_btn).to_be_visible()
    await expect(replay_chal_btn).to_have_class(re.compile(r'\bbtn-primary\b'))

    await page.goto('/players')
    await expect(page.locator('#stats-page-card')).to_be_visible()
    await expect(page.locator('#stats-empty-play-btn')).to_have_count(0)
    stats_chal_btn = page.locator('#stats-empty-challenge-btn')
    await expect(stats_chal_btn).to_be_visible()
    await expect(stats_chal_btn).to_have_class(re.compile(r'\bbtn-primary\b'))
