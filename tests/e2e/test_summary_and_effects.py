"""Playwright E2E tests for score rollup animations and post-game summary awards rendering."""

from __future__ import annotations

import re

from playwright.async_api import Page, expect

from tests.e2e.conftest import start_date_only_match


async def test_score_rollup_animation_and_post_game_summary(page: Page) -> None:
    """Verify score rollup spans animate on reveal, and post-game summary awards
    and memory cards render on match completion.
    """
    await page.goto('/')
    await start_date_only_match(page, rounds=5, round_length='2m')
    await expect(page.locator('#game-card')).to_be_visible()

    # Play through 5 rounds quickly
    for _round_idx in range(1, 6):
        # 1. Pass overlay (if multiplayer)
        if await page.locator('#pass-overlay').is_visible():
            await page.locator('#ready-btn').click()
            await expect(page.locator('#pass-overlay')).to_be_hidden()

        # 2. Submit date guess
        await expect(page.locator('#guessing-ui')).to_be_visible()
        await page.locator('#date-guess-year').select_option('2021')
        await page.locator('#date-guess-month').select_option('6')
        await page.locator('#submit-answer').click()

        # 3. Reveal screen
        await expect(page.locator('#reveal-ui')).to_be_visible()

        # Verify score rollup elements are present in table cells
        score_rollups = page.locator('#reveal-table .score-rollup')
        await expect(score_rollups.first).to_be_visible()

        # Advance to next round or finish game
        next_btn = page.locator('#next-round')
        await expect(next_btn).to_be_visible()
        await next_btn.click()

    # Verify transition to Match Summary screen
    await expect(page).to_have_url(re.compile(r'/game/[^/]+/summary$'))
    summary_card = page.locator('#summary-card')
    await expect(summary_card).to_be_visible()

    # Verify Match Meta specifications panel (time limit, rounds, etc.)
    summary_meta = page.locator('#summary-meta')
    await expect(summary_meta).to_be_visible()
    await expect(summary_meta.locator('.meta-timer .match-meta-item-val')).to_contain_text('2 min')
    await expect(summary_meta.locator('.meta-rounds .match-meta-item-val')).to_contain_text('5')

    # Verify winner / podium section and Speed Demon award on initial summary
    await expect(page.locator('#summary-winner')).to_be_visible()
    await expect(page.locator('#summary-winner .awards-row')).to_be_visible()
    await expect(page.locator('#summary-winner .awards-row')).to_contain_text(
        re.compile(r'Speed Demon|Super R', re.IGNORECASE)
    )

    # Verify Summary Results Table
    summary_table = page.locator('#summary-table')
    await expect(summary_table).to_be_visible()
    await expect(summary_table.locator('tbody tr')).to_have_count(1)

    # Verify Review Deck and Photo Memories tab
    await expect(page.locator('[data-deck-tab="replay"]')).to_be_visible()
    await page.locator('[data-deck-tab="memories"]').click()
    polaroids = page.locator('#polaroid-gallery')
    await expect(polaroids).to_be_visible()
    await expect(polaroids.locator('.polaroid-card')).to_have_count(5)

    # Verify Share Summary Button
    await expect(page.locator('#share-summary-btn')).to_be_visible()

    # Verify Leaderboard Card in match summary reflects match settings (Pinpoint (Date), 2m)
    await expect(page.locator('#leaderboard-card')).to_be_visible()
    scope_pill = page.locator('#leaderboard-scope-pill')
    await expect(scope_pill).to_contain_text('Pinpoint (Date)')
    await expect(scope_pill).to_contain_text('2 min')

    # Reopen summary link in a fresh page where setup form has default lobby state (in-memory playerStats is empty)
    summary_url = page.url
    replay_url = summary_url.replace('/summary', '/replay')
    new_page = await page.context.new_page()
    await new_page.goto(summary_url)
    await expect(new_page.locator('#summary-card')).to_be_visible()
    await expect(new_page.locator('#summary-winner .awards-row')).to_be_visible()
    await expect(new_page.locator('#summary-winner .awards-row')).to_contain_text(
        re.compile(r'Speed Demon|Super R', re.IGNORECASE)
    )
    await expect(new_page.locator('#leaderboard-card')).to_be_visible()
    new_scope_pill = new_page.locator('#leaderboard-scope-pill')
    await expect(new_scope_pill).to_contain_text('Pinpoint (Date)')
    await expect(new_scope_pill).to_contain_text('2 min')

    # Refreshing leaderboard retains match settings rather than falling back to default lobby setup
    await new_page.locator('#refresh-leaderboard').click()
    await expect(new_scope_pill).to_contain_text('Pinpoint (Date)')
    await expect(new_scope_pill).to_contain_text('2 min')

    # Verify historical Match Replay view (/game/:id/replay) also reconstructs and renders awards
    await new_page.goto(replay_url)
    await expect(new_page.locator('#summary-card')).to_be_visible()
    await expect(new_page.locator('#summary-winner .awards-row')).to_be_visible()
    await expect(new_page.locator('#summary-winner .awards-row')).to_contain_text(
        re.compile(r'Speed Demon|Super R', re.IGNORECASE)
    )

    # Returning to lobby restores the remembered setup for a quick rematch
    await new_page.goto(summary_url)
    await expect(new_page.locator('#summary-card')).to_be_visible()
    await new_page.locator('#home-nav-btn').click()
    await expect(new_page.locator('#setup-card')).to_be_visible()
    await expect(new_scope_pill).to_contain_text('2 min')
    await new_page.close()


async def test_match_summary_player_name_opens_profile(page: Page) -> None:
    """Verify a result-table player name navigates to the matching profile in-app."""
    await page.goto('/')
    await start_date_only_match(page, rounds=5, round_length='2m')
    await expect(page.locator('#game-card')).to_be_visible()

    for _round_idx in range(5):
        if await page.locator('#pass-overlay').is_visible():
            await page.locator('#ready-btn').click()
            await expect(page.locator('#pass-overlay')).to_be_hidden()

        await expect(page.locator('#guessing-ui')).to_be_visible()
        await page.locator('#date-guess-year').select_option('2021')
        await page.locator('#date-guess-month').select_option('6')
        await page.locator('#submit-answer').click()
        await expect(page.locator('#reveal-ui')).to_be_visible()
        await page.locator('#next-round').click()
    await expect(page).to_have_url(re.compile(r'/game/[^/]+/summary$'))

    profile_link = page.locator('#summary-table .player-profile-link')
    await expect(profile_link).to_have_count(1)
    player_name = await profile_link.inner_text()
    await profile_link.click()

    await expect(page).to_have_url(re.compile(r'/players/[^/]+$'))
    await expect(page.locator('#stats-profile-view')).to_be_visible()
    await expect(page.locator('#profile-hero-name')).to_have_text(player_name)


async def test_multiplayer_podium_and_winner_resolution(page: Page) -> None:
    """Verify multiplayer match summary displays the 1st place podium avatar and ranks both players in results table."""
    await page.goto('/')

    # Date mode only, 5 rounds
    await page.locator('#mode-pinpoint-btn').click()
    loc_card = page.locator('#card-goal-location')
    date_card = page.locator('#card-goal-date')
    if 'active' in (await loc_card.get_attribute('class') or ''):
        await loc_card.click()
    if 'active' not in (await date_card.get_attribute('class') or ''):
        await date_card.click()
    await page.locator('#round-count button[data-value="5"]').click()

    # Open modal, add second player Bob, start match
    prepare_btn = page.locator('#prepare-game-btn')
    await expect(prepare_btn).to_be_enabled()
    await prepare_btn.click()

    modal = page.locator('#prepare-game-modal')
    await expect(modal).to_be_visible()

    player_input = page.locator('#player-text-input')
    await expect(player_input).to_be_visible()
    await player_input.fill('Bob')
    await page.keyboard.press('Enter')
    await expect(page.locator('.player-chip:has-text("Bob")')).to_be_visible()

    start_btn = page.locator('#start-match-btn')
    await expect(start_btn).to_be_visible()
    await expect(start_btn).to_be_enabled()
    await start_btn.click()

    pass_overlay = page.locator('#pass-overlay')

    for _ in range(5):
        # --- Player 1 (Alice): Turn ---
        await expect(pass_overlay).to_be_visible()
        await page.locator('#ready-btn').click()
        await expect(pass_overlay).to_be_hidden()

        await expect(page.locator('#guessing-ui')).to_be_visible()
        await page.locator('#date-guess-year').select_option('2021')
        await page.locator('#date-guess-month').select_option('6')
        await page.locator('#submit-answer').click()

        # --- Player 2 (Bob): Turn ---
        await expect(pass_overlay).to_be_visible()
        await page.locator('#ready-btn').click()
        await expect(pass_overlay).to_be_hidden()

        await expect(page.locator('#guessing-ui')).to_be_visible()
        await page.locator('#date-guess-year').select_option('2019')
        await page.locator('#date-guess-month').select_option('1')
        await page.locator('#submit-answer').click()

        # --- Round Reveal ---
        await expect(page.locator('#reveal-ui')).to_be_visible()
        await page.locator('#next-round').click()

    # --- Match Summary ---
    await expect(page).to_have_url(re.compile(r'/game/[^/]+/summary$'))
    summary_card = page.locator('#summary-card')
    await expect(summary_card).to_be_visible()

    # Winner section / podium avatar
    winner_section = page.locator('#summary-winner')
    await expect(winner_section).to_be_visible()
    # Winner text should mention Host or Player 1 who scored higher
    await expect(winner_section).to_contain_text(re.compile(r'Player 1|Alice|Host', re.IGNORECASE))

    # Results Table contains both players
    summary_table = page.locator('#summary-table')
    await expect(summary_table).to_be_visible()
    rows = summary_table.locator('tbody tr')
    await expect(rows).to_have_count(2)

    # First row is rank 1
    await expect(rows.nth(0)).to_contain_text('1')
