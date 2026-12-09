"""End-to-End Playwright tests verifying mobile ergonomics, sticky timer, touch targets, and Unshuffle clarity."""

from __future__ import annotations

import json

import pytest
from playwright.async_api import Page, expect

MOBILE_VIEWPORTS = [
    (360, 800),
    (375, 667),
    (390, 844),
]


async def _assert_no_horizontal_overflow(page: Page, label: str) -> None:
    dims = await page.evaluate(
        '() => ({'
        ' scrollWidth: document.documentElement.scrollWidth,'
        ' clientWidth: document.documentElement.clientWidth'
        ' })'
    )
    assert dims['scrollWidth'] == dims['clientWidth'], (
        f'{label}: horizontal overflow detected ({dims["scrollWidth"]} > {dims["clientWidth"]})'
    )


async def _measure_box(page: Page, selector: str) -> dict[str, float]:
    box = await page.locator(selector).first.bounding_box()
    assert box is not None, f'Expected bounding box for {selector}'
    return box


@pytest.mark.parametrize(('width', 'height'), MOBILE_VIEWPORTS)
async def test_mobile_setup_and_touch_targets(page: Page, width: int, height: int) -> None:
    """Verify phone viewports have zero horizontal overflow, clean Unlimited labels, and >= 38px touch targets."""
    await page.set_viewport_size({'width': width, 'height': height})
    await page.goto('/')
    await page.wait_for_selector('#setup-card')
    await page.wait_for_selector('#filters-accordion-meta .match-meta-item')

    await _assert_no_horizontal_overflow(page, f'Setup ({width}x{height})')

    # 1. Unlimited pill must stay single-line without mid-word wrapping in both EN and PT
    for lang in ('en-US', 'pt-BR'):
        cur_lang = await page.evaluate("() => localStorage.getItem('snapguess_language') || 'en-US'")
        if cur_lang != lang:
            await page.evaluate("() => document.getElementById('lang-toggle-btn')?.click()")
            await page.wait_for_timeout(150)

        metrics = await page.evaluate(
            """() => {
              const btn = document.querySelector('#round-length button[data-value="unlimited"]');
              if (!btn) return null;
              const range = document.createRange();
              range.selectNodeContents(btn);
              const rect = btn.getBoundingClientRect();
              return {
                height: rect.height,
                width: rect.width,
                textRects: range.getClientRects().length,
                text: btn.textContent.trim(),
              };
            }"""
        )
        assert metrics is not None
        assert metrics['textRects'] == 1, f'Round length wrapped unexpectedly ({lang}, {width}px): {metrics}'
        assert metrics['height'] >= 38, f'Unlimited button height < 38px: {metrics}'

    # Switch back to EN
    cur_lang = await page.evaluate("() => localStorage.getItem('snapguess_language') || 'en-US'")
    if cur_lang != 'en-US':
        await page.evaluate("() => document.getElementById('lang-toggle-btn')?.click()")
        await page.wait_for_timeout(150)

    # 2. Touch targets >= 38px
    for selector in (
        '#help-pinpoint-btn',
        '#help-unshuffle-btn',
        '#sync-library-btn',
    ):
        box = await _measure_box(page, selector)
        assert box['height'] >= 38, f'{selector} height {box["height"]} < 38px'
        assert box['width'] >= 38, f'{selector} width {box["width"]} < 38px'

    for selector in (
        '#round-count .segmented-btn',
        '#round-length .segmented-btn',
    ):
        box = await _measure_box(page, selector)
        assert box['height'] >= 38, f'{selector} height {box["height"]} < 38px'


async def test_desktop_setup_omits_duplicate_photo_filters_label(page: Page) -> None:
    """Verify default Full Library chip inside filters accordion omits redundant Photo Filters label."""
    await page.set_viewport_size({'width': 1280, 'height': 800})
    await page.goto('/')
    await page.wait_for_selector('#filters-accordion-meta .match-meta-item.meta-all')

    label_visible = await page.locator('#filters-accordion-meta .meta-all .match-meta-item-label').is_visible()
    val_visible = await page.locator('#filters-accordion-meta .meta-all .match-meta-item-val').is_visible()
    assert not label_visible, 'Duplicate Photo Filters label inside filters-accordion-meta must be hidden'
    assert val_visible, 'Full Library summary value must remain visible'


@pytest.mark.parametrize(('width', 'height'), MOBILE_VIEWPORTS)
async def test_mobile_sticky_timer_and_gameplay_targets(page: Page, width: int, height: int) -> None:
    """Verify sticky timer stays visible above the fold and pinned on scroll across mobile viewports."""
    await page.set_viewport_size({'width': width, 'height': height})
    await page.goto('/')
    await page.wait_for_selector('#setup-card')

    await page.locator('#round-count button[data-value="5"]').click()
    await page.locator('#prepare-game-btn').click()
    await page.locator('#start-match-btn').click()

    if await page.locator('#pass-overlay').is_visible():
        await page.locator('#ready-btn').click()
        await expect(page.locator('#pass-overlay')).to_be_hidden()

    await expect(page.locator('#guessing-ui')).to_be_visible()
    sticky_timer = page.locator('#timer-sticky-shell')
    await expect(sticky_timer).to_be_visible()

    await _assert_no_horizontal_overflow(page, f'Pinpoint active ({width}x{height})')

    # Initially above the fold
    initial_box = await _measure_box(page, '#timer-sticky-shell')
    assert 0 <= initial_box['y'] < height, f'Timer should be above the fold initially: {initial_box}'
    assert initial_box['y'] + initial_box['height'] <= height

    # Scroll to submit button at bottom of card — timer remains pinned inside viewport!
    await page.locator('#submit-answer').scroll_into_view_if_needed()
    await page.wait_for_timeout(120)
    stuck_box = await _measure_box(page, '#timer-sticky-shell')
    assert stuck_box['y'] >= 0 and (stuck_box['y'] + stuck_box['height']) <= height, (
        f'Sticky timer should stay pinned in viewport after scroll: {stuck_box}'
    )

    # Round Help touch target >= 38px
    help_box = await _measure_box(page, '#round-meta .round-meta-help-btn')
    assert help_box['height'] >= 38, f'Round Help button height {help_box["height"]} < 38px'
    assert help_box['width'] >= 38, f'Round Help button width {help_box["width"]} < 38px'

    # Scroll back and submit guess to verify Reveal touch target & sticky timer hidden
    await page.evaluate('() => window.scrollTo(0, 0)')
    guess_map = page.locator('#guess-map')
    await guess_map.scroll_into_view_if_needed()
    await guess_map.click(position={'x': 120, 'y': 120})
    await page.locator('#date-guess-year').select_option('2021')
    await page.locator('#date-guess-month').select_option('6')
    await page.locator('#submit-answer').click()

    await expect(page.locator('#reveal-ui')).to_be_visible()
    await expect(sticky_timer).to_be_hidden()
    await _assert_no_horizontal_overflow(page, f'Pinpoint reveal ({width}x{height})')

    report_box = await _measure_box(page, '#reveal-report-btn')
    assert report_box['width'] >= 38 and report_box['height'] >= 38, (
        f'#reveal-report-btn touch target < 38px: {report_box}'
    )


async def test_unshuffle_cluster_zoom_hint_and_oldest_newest(page: Page) -> None:
    """Verify clustered Unshuffle pins display the zoom hint and tapping it zooms in to un-cluster them."""
    await page.set_viewport_size({'width': 360, 'height': 800})
    await page.goto('/')
    await page.wait_for_selector('#setup-card')

    await page.locator('#mode-unshuffle-btn').click()
    await page.locator('#round-count button[data-value="5"]').click()

    async def handle_clustered_question(route) -> None:
        response = await route.fetch()
        data = await response.json()
        # Force 2 nearby pins in Paris and 1 distant pin in Brazil so spiderfy activates at overview zoom
        if data.get('batch_pins') and len(data['batch_pins']) >= 3:
            data['batch_pins'][0]['latitude'] = 48.8566
            data['batch_pins'][0]['longitude'] = 2.3522
            data['batch_pins'][1]['latitude'] = 48.8606
            data['batch_pins'][1]['longitude'] = 2.3376
            data['batch_pins'][2]['latitude'] = -27.5969
            data['batch_pins'][2]['longitude'] = -48.5495
        await route.fulfill(
            status=response.status,
            headers=response.headers,
            body=json.dumps(data),
        )

    await page.route('**/api/question', handle_clustered_question)

    await page.locator('#prepare-game-btn').click()
    await page.locator('#start-match-btn').click()

    if await page.locator('#pass-overlay').is_visible():
        await page.locator('#ready-btn').click()
        await expect(page.locator('#pass-overlay')).to_be_hidden()

    await expect(page.locator('#unshuffle-ui')).to_be_visible()
    await _assert_no_horizontal_overflow(page, 'Unshuffle active (360x800)')

    await expect(page.locator('.shuffle-timeline-header.oldest')).to_contain_text('Oldest')
    await expect(page.locator('.shuffle-timeline-header.newest')).to_contain_text('Newest')

    hint_btn = page.locator('#shuffle-cluster-hint')
    await expect(hint_btn).to_be_visible()
    await expect(hint_btn).to_contain_text('Tap clustered pins to zoom in')
    hint_box = await _measure_box(page, '#shuffle-cluster-hint')
    assert hint_box['height'] >= 38, f'Cluster hint height {hint_box["height"]} < 38px'

    # Tap the hint to zoom into the Paris cluster; pins separate and hint disappears
    await hint_btn.click()
    await expect(hint_btn).to_be_hidden()


async def test_unshuffle_cluster_hint_resets_across_rounds_and_hides_at_max_zoom(page: Page) -> None:
    """Verify cluster hint hides at max zoom for identical coordinates and never duplicates/leaks on Round 2."""
    await page.set_viewport_size({'width': 360, 'height': 800})
    await page.goto('/')
    await page.wait_for_selector('#setup-card')

    await page.locator('#mode-unshuffle-btn').click()
    await page.locator('#round-count button[data-value="5"]').click()

    call_count = {'n': 0}

    async def handle_two_round_questions(route) -> None:
        call_count['n'] += 1
        response = await route.fetch()
        data = await response.json()
        if data.get('batch_pins') and len(data['batch_pins']) >= 3:
            if call_count['n'] == 1:
                # Round 1: two identical coordinates in Paris + one distant pin in Brazil
                data['batch_pins'][0]['latitude'] = 48.8566
                data['batch_pins'][0]['longitude'] = 2.3522
                data['batch_pins'][1]['latitude'] = 48.8566
                data['batch_pins'][1]['longitude'] = 2.3522
                data['batch_pins'][2]['latitude'] = -27.5969
                data['batch_pins'][2]['longitude'] = -48.5495
            else:
                # Round 2: three well-separated coordinates (no cluster)
                data['batch_pins'][0]['latitude'] = 48.8566
                data['batch_pins'][0]['longitude'] = 2.3522
                data['batch_pins'][1]['latitude'] = 35.6762
                data['batch_pins'][1]['longitude'] = 139.6503
                data['batch_pins'][2]['latitude'] = -22.9068
                data['batch_pins'][2]['longitude'] = -43.1729
        await route.fulfill(
            status=response.status,
            headers=response.headers,
            body=json.dumps(data),
        )

    await page.route('**/api/question', handle_two_round_questions)

    await page.locator('#prepare-game-btn').click()
    await page.locator('#start-match-btn').click()

    if await page.locator('#pass-overlay').is_visible():
        await page.locator('#ready-btn').click()
        await expect(page.locator('#pass-overlay')).to_be_hidden()

    await expect(page.locator('#unshuffle-ui')).to_be_visible()
    hint_btns = page.locator('#shuffle-map-shell .shuffle-cluster-hint')
    await expect(hint_btns).to_have_count(1)
    await expect(hint_btns.first).to_be_visible()

    # Tapping hint zooms into identical-coordinate cluster up to maxZoom 18 and hides hint
    await hint_btns.first.click()
    await expect(hint_btns.first).to_be_hidden()

    # Assign pins and submit Round 1
    cards = page.locator('#shuffle-cards-list .shuffle-card-row')
    await cards.nth(0).locator('.shuffle-pin-chip[data-pin="A"]').click()
    await cards.nth(1).locator('.shuffle-pin-chip[data-pin="B"]').click()
    await cards.nth(2).locator('.shuffle-pin-chip[data-pin="C"]').click()
    await page.locator('#submit-answer').click()

    await expect(page.locator('#unshuffle-reveal-ui')).to_be_visible()
    await page.locator('#next-round').click()

    # Round 2 has widely separated pins: hint must not duplicate and must stay hidden
    await expect(page.locator('#round-meta .round-meta-number')).to_contain_text('Round 2 of 5')
    await expect(page.locator('#unshuffle-ui')).to_be_visible()
    await page.wait_for_timeout(150)
    await expect(hint_btns).to_have_count(1)
    await expect(hint_btns.first).to_be_hidden()
