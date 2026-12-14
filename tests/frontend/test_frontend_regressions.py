import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

# Elements created at runtime by JS.
DYNAMIC_IDS = frozenset(
    {
        'unshuffle-help-modal',
        'card-goal-date',
        'card-goal-location',
        'carousel-indicator',
        'carousel-media-row',
        'carousel-next-btn',
        'carousel-photo-img',
        'carousel-photo-shell',
        'carousel-photo-zoom-btn',
        'carousel-prev-btn',
        'carousel-round-content',
        'carousel-round-extra',
        'carousel-title',
        'challenge-avatar-preview',
        'challenge-copy-btn',
        'challenge-error-home-btn',
        'challenge-finisher-count',
        'challenge-invite-link-box',
        'challenge-invite-native-btn',
        'challenge-invite-qr-btn',
        'challenge-invite-qr-code',
        'challenge-invite-qr-container',
        'challenge-join-form',
        'challenge-journey-map',
        'challenge-journey-map-head',
        'challenge-journey-map-shell',
        'challenge-polaroid-gallery',
        'challenge-resume-btn',
        'challenge-round-live-pill',
        'challenge-round-live-status',
        'challenge-see-results-btn',
        'challenge-share-btn',
        'challenge-share-url',
        'challenge-start-btn',
        'empty-state-clear-btn',
        'finisher-count-text',
        'goal-date',
        'goal-location',
        'grand-reveal-live-pill',
        'grand-reveal-live-status',
        'grand-reveal-meta-tally',
        'grand-reveal-no-winners',
        'grand-reveal-podium',
        'grand-reveal-podium-section',
        'grand-reveal-provisional',
        'grand-reveal-replay-action-btn',
        'grand-reveal-replay-grid',
        'grand-reveal-replay-section',
        'grand-reveal-share-btn',
        'grand-reveal-share-summary-btn',
        'grand-reveal-solo-winner',
        'grand-reveal-table',
        'journey-map',
        'journey-map-fullscreen',
        'journey-map-head',
        'journey-map-shell',
        'photo-lightbox',
        'photo-lightbox-img',
        'player-name-input',
        'polaroid-gallery',
        'preflight-warning',
        'pinpoint-media-map-row',
        'pinpoint-reveal-media-frame',
        'profile-back-btn',
        'profile-back-to-hub-btn',
        'profile-view-all-replays-link',
        'replay-empty-challenge-btn',
        'replay-empty-play-btn',
        'replay-error-back-btn',
        'replay-scoreboard-round-tag',
        'retry-load-challenges-btn',
        'reveal-shuffle-map-shell',
        'scatter-map',
        'scatter-map-shell',
        'shuffle-cards-list',
        'shuffle-map',
        'shuffle-map-shell',
        'shuffle-media-map-row',
        'shuffle-report-btn',
        'stats-clear-replays-filter-btn',
        'stats-clear-search-btn',
        'stats-empty-challenge-btn',
        'stats-empty-play-btn',
        'stats-replay-challenge-btn',
        'stats-replay-play-btn',
        'stats-retry-btn',
        'sync-popup',
        'sync-popup-close-btn',
    }
)


REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = REPO_ROOT / 'static'
LOCALES_DIR = REPO_ROOT / 'locales'
INDEX_HTML = STATIC_DIR / 'index.html'
JS_DIR = STATIC_DIR / 'js'


def read_challenges_page_js() -> str:
    challenges_screen = JS_DIR / 'modules' / 'screens' / 'challenges.js'
    return challenges_screen.read_text(encoding='utf-8')


def read_challenge_bundle_js() -> str:
    challenge_dir = JS_DIR / 'modules' / 'challenge'
    files = list(challenge_dir.glob('*.js'))
    return '\n'.join(f.read_text(encoding='utf-8') for f in files)


def test_legacy_monolith_and_proxy_files_are_removed() -> None:
    """Verify that legacy backwards-compatibility files are fully removed."""
    legacy_challenge_js = JS_DIR / 'modules' / 'challenge.js'
    legacy_challenges_page_js = JS_DIR / 'modules' / 'challenges_page.js'
    assert not legacy_challenge_js.exists(), 'Legacy challenge.js should be removed'
    assert not legacy_challenges_page_js.exists(), 'Legacy challenges_page.js should be removed'


def test_every_referenced_element_id_exists_in_markup() -> None:
    html_files = [INDEX_HTML]
    defined_ids: set[str] = set()
    for html_file in html_files:
        if html_file.exists():
            content = html_file.read_text(encoding='utf-8')
            defined_ids.update(re.findall(r'id=["\']([^"\']+)["\']', content))

    js_files = list(JS_DIR.rglob('*.js'))
    missing_references: list[str] = []

    get_elem_pattern = re.compile(r'document\.getElementById\(\s*["\']([^"\']+)["\']\s*\)')
    query_sel_pattern = re.compile(r'document\.querySelector(?:All)?\(\s*["\']#([a-zA-Z0-9_-]+)')

    for js_file in js_files:
        content = js_file.read_text(encoding='utf-8')
        referenced_ids = set(get_elem_pattern.findall(content))
        referenced_ids.update(query_sel_pattern.findall(content))

        for target_id in referenced_ids:
            if target_id in DYNAMIC_IDS:
                continue
            if target_id not in defined_ids:
                rel_path = js_file.relative_to(STATIC_DIR)
                missing_references.append(f"'{target_id}' referenced in {rel_path}")

    assert not missing_references, f'Referenced element IDs missing from HTML markup: {", ".join(missing_references)}'


def test_template_owned_ids_use_lazy_getters() -> None:
    # Arms in Phase 2 when template elements are introduced.
    index_content = INDEX_HTML.read_text(encoding='utf-8')
    template_blocks = re.findall(r'<template[^>]*>(.*?)</template>', index_content, flags=re.DOTALL)
    template_ids: set[str] = set()
    for block in template_blocks:
        template_ids.update(re.findall(r'id=["\']([^"\']+)["\']', block))

    state_js = JS_DIR / 'modules' / 'state.js'
    content = state_js.read_text(encoding='utf-8')

    el_match = re.search(r'export const el = \{(.*?)\n\};', content, flags=re.DOTALL)
    assert el_match, f'Could not find export const el in {state_js}'
    el_body = el_match.group(1)

    eager_violations: list[str] = []
    lines = el_body.splitlines()
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('get ') or stripped.startswith('//') or stripped.startswith('/*'):
            continue
        eager_match = re.match(r'([a-zA-Z0-9_$]+)\s*:\s*document\.(?:getElementById|querySelector)\(', stripped)
        if eager_match:
            prop_name = eager_match.group(1)
            target_ids = re.findall(r'getElementById\(\s*["\']([^"\']+)["\']\s*\)', stripped)
            query_ids = re.findall(r'querySelector(?:All)?\(\s*["\']#([a-zA-Z0-9_-]+)', stripped)
            for tid in target_ids + query_ids:
                if tid in template_ids:
                    eager_violations.append(f"Property '{prop_name}' eagerly fetches template-owned ID '{tid}'")

    assert not eager_violations, f'Eager properties in state.js targeting template-owned IDs: {eager_violations}'


def _get_exported_names(js_file: Path) -> set[str]:
    content = js_file.read_text(encoding='utf-8')
    exports: set[str] = set()

    for match in re.finditer(r'export\s+(?:async\s+)?(?:function|const|let|class)\s+([a-zA-Z0-9_$]+)', content):
        exports.add(match.group(1))

    for match in re.finditer(r'export\s+\{([^}]+)\}', content):
        raw_exports = match.group(1)
        for item in raw_exports.split(','):
            item = item.strip()
            if not item:
                continue
            if ' as ' in item:
                exports.add(item.split(' as ')[1].strip())
            else:
                exports.add(item)

    return exports


def _case_sensitive_exists(path: Path) -> bool:
    if not path.exists():
        return False
    curr = path
    while curr != curr.parent:
        parent = curr.parent
        if parent.exists():
            entries = {entry.name for entry in parent.iterdir()}
            if curr.name not in entries:
                return False
        curr = parent
    return True


def test_every_es_import_resolves() -> None:
    js_files = list(JS_DIR.rglob('*.js'))
    import_errors: list[str] = []

    import_pattern = re.compile(
        r'import\s+(?:(\{([^}]+)\}|[a-zA-Z0-9_$]+|\*\s+as\s+[a-zA-Z0-9_$]+)\s+from\s+)?["\']([^"\']+)["\'];?',
        re.DOTALL,
    )

    for js_file in js_files:
        content = js_file.read_text(encoding='utf-8')
        for match in import_pattern.finditer(content):
            named_block = match.group(2)
            import_path_str = match.group(3)

            if not import_path_str.startswith('.'):
                continue

            target_file = (js_file.parent / import_path_str).resolve()
            rel_source = js_file.relative_to(STATIC_DIR)

            if not _case_sensitive_exists(target_file):
                import_errors.append(f"{rel_source} imports non-existent file '{import_path_str}'")
                continue

            if named_block:
                exported_names = _get_exported_names(target_file)
                for item in named_block.split(','):
                    item = item.strip()
                    if not item:
                        continue
                    original_name = item.split(' as ')[0].strip() if ' as ' in item else item

                    if original_name not in exported_names:
                        rel_target = target_file.relative_to(STATIC_DIR)
                        import_errors.append(
                            f"{rel_source} imports '{original_name}' from {rel_target}, but it is not exported"
                        )

    assert not import_errors, f'ES Module import resolution failures:\n{chr(10).join(import_errors)}'


def test_element_ids_are_unique() -> None:
    content = INDEX_HTML.read_text(encoding='utf-8')
    all_ids = re.findall(r'id=["\']([^"\']+)["\']', content)
    counts = Counter(all_ids)
    duplicates = {id_name: count for id_name, count in counts.items() if count > 1}

    assert not duplicates, f'Duplicate element IDs found in index.html: {duplicates}'


def test_js_files_have_valid_syntax() -> None:
    import shutil
    import subprocess

    node_bin = shutil.which('node') or shutil.which('nodejs')
    if not node_bin:
        return

    syntax_errors: list[str] = []
    for js_file in JS_DIR.rglob('*.js'):
        res = subprocess.run([node_bin, '--check', str(js_file)], capture_output=True, text=True)
        if res.returncode != 0:
            rel_file = js_file.relative_to(STATIC_DIR)
            syntax_errors.append(f'{rel_file}: {res.stderr.strip()}')

    assert not syntax_errors, f'JavaScript syntax errors found:\n{chr(10).join(syntax_errors)}'


def test_app_js_does_not_reference_template_owned_el_properties() -> None:
    index_content = INDEX_HTML.read_text(encoding='utf-8')
    template_blocks = re.findall(r'<template[^>]*>(.*?)</template>', index_content, flags=re.DOTALL)
    template_ids: set[str] = set()
    for block in template_blocks:
        template_ids.update(re.findall(r'id=["\']([^"\']+)["\']', block))

    state_js = JS_DIR / 'modules' / 'state.js'
    state_content = state_js.read_text(encoding='utf-8')

    el_match = re.search(r'export const el = \{(.*?)\n\};', state_content, flags=re.DOTALL)
    assert el_match, f'Could not find export const el in {state_js}'
    el_body = el_match.group(1)

    template_owned_props: set[str] = set()

    # Eager shape: prop_name: document.getElementById('id')
    eager_matches = re.finditer(
        r'(\w+)\s*:\s*document\.(?:getElementById|querySelector)\(\s*["\']#?([^"\']+)["\']\s*\)',
        el_body,
    )
    for m in eager_matches:
        prop_name, tid = m.group(1), m.group(2)
        if tid in template_ids:
            template_owned_props.add(prop_name)

    # Getter shape: get prop_name() { ... getElementById('id') ... }
    getter_matches = re.finditer(
        r'get\s+(\w+)\s*\(\)\s*\{(.*?)(?=get\s+\w+\s*\(\)|$|\n\s*\w+\s*:)',
        el_body,
        flags=re.DOTALL,
    )
    for m in getter_matches:
        prop_name = m.group(1)
        getter_body = m.group(2)
        target_ids = re.findall(r'getElementById\(\s*["\']([^"\']+)["\']\s*\)', getter_body)
        query_ids = re.findall(r'querySelector(?:All)?\(\s*["\']#([a-zA-Z0-9_-]+)', getter_body)
        for tid in target_ids + query_ids:
            if tid in template_ids:
                template_owned_props.add(prop_name)

    app_js = JS_DIR / 'app.js'
    app_content = app_js.read_text(encoding='utf-8')

    violations: list[str] = []
    for prop_name in sorted(template_owned_props):
        pattern = rf'\bel\.{prop_name}\b'
        if re.search(pattern, app_content):
            violations.append(f'app.js directly references template-owned el.{prop_name}')

    assert not violations, f'Direct references to template-owned el properties in app.js: {violations}'


def test_event_listener_callbacks_are_defined() -> None:
    js_files = list(JS_DIR.rglob('*.js'))
    callback_errors: list[str] = []

    listener_pattern = re.compile(r'addEventListener\(\s*["\'][^"\']+["\']\s*,\s*([a-zA-Z0-9_$]+)\s*[,)]')

    for js_file in js_files:
        content = js_file.read_text(encoding='utf-8')
        for match in listener_pattern.finditer(content):
            cb_name = match.group(1)
            has_import = bool(re.search(rf'\bimport\s+[^;]*\b{re.escape(cb_name)}\b[^;]*from', content, re.DOTALL))
            has_fn_def = bool(re.search(rf'\bfunction\s+{re.escape(cb_name)}\b', content))
            has_var_def = bool(
                re.search(rf'\b(?:const|let|var)\s+.*?(\b{re.escape(cb_name)}\b)\s*[:=,]', content, re.DOTALL)
            )
            has_param = bool(re.search(rf'function[^(]*\([^)]*\b{re.escape(cb_name)}\b[^)]*\)', content, re.DOTALL))
            if not (has_import or has_fn_def or has_var_def or has_param):
                rel_path = js_file.relative_to(STATIC_DIR)
                callback_errors.append(f"Callback '{cb_name}' in {rel_path} is neither imported nor defined")

    assert not callback_errors, f'Undefined event listener callbacks:\n{chr(10).join(callback_errors)}'


def test_map_controls_disable_click_propagation_and_guard_pin_placement() -> None:
    maps_js = (JS_DIR / 'modules' / 'maps.js').read_text(encoding='utf-8')
    pinpoint_js = (JS_DIR / 'modules' / 'modes' / 'pinpoint.js').read_text(encoding='utf-8')

    # maps.js must call disableClickPropagation for controls and buttons
    assert 'L.DomEvent.disableClickPropagation' in maps_js, 'maps.js must disable click propagation for controls'
    assert 'L.DomEvent.disableScrollPropagation' in maps_js, 'maps.js must disable scroll propagation for controls'

    # ensureGuessMap must guard click event target against control/button elements
    assert 'origTarget.closest' in maps_js, (
        'ensureGuessMap in maps.js must check origTarget.closest to avoid setting pin on control clicks'
    )

    # pinpoint.js must also disable propagation on guessMapFullscreen
    assert 'L.DomEvent.disableClickPropagation(el.guessMapFullscreen)' in pinpoint_js, (
        'pinpoint.js must disable click propagation on guessMapFullscreen'
    )


def test_preflight_warning_disables_start_button_and_guards_submission() -> None:
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    state_js = (JS_DIR / 'modules' / 'state.js').read_text(encoding='utf-8')
    setup_filters_js = (JS_DIR / 'modules' / 'setup_filters.js').read_text(encoding='utf-8')
    setup_js = JS_DIR / 'modules' / 'screens' / 'setup.js'
    setup_code = (
        setup_js.read_text(encoding='utf-8') if setup_js.exists() else (JS_DIR / 'app.js').read_text(encoding='utf-8')
    )
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')

    # start-match-btn exists in HTML as submit button
    assert 'id="start-match-btn"' in index_html, 'start-match-btn ID missing from index.html'
    assert 'setupSubmitBtn' in state_js, 'setupSubmitBtn missing from state.js'

    # showPreflightWarning must disable the submit button
    assert 'showPreflightWarning' in setup_filters_js
    assert 'submitBtn.disabled = true' in setup_filters_js, 'showPreflightWarning must disable the submit button'

    # hidePreflightWarning must re-enable the submit button
    assert 'hidePreflightWarning' in setup_filters_js
    assert 'submitBtn.disabled = false' in setup_filters_js, 'hidePreflightWarning must re-enable the submit button'

    # startMatch must guard against starting if button is disabled or preflight warning is visible
    assert 'async function startMatch' in setup_code or 'async function startMatch' in app_js
    assert 'submitBtn.disabled' in setup_code, 'startMatch must check submitBtn.disabled'
    assert 'state.startingMatch' in setup_code, 'startMatch must check state.startingMatch'
    assert 'startingMatch' in state_js, 'startingMatch must be initialized in state.js'


def test_pinpoint_photo_lightbox_handling() -> None:
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    state_js = (JS_DIR / 'modules' / 'state.js').read_text(encoding='utf-8')
    pinpoint_js = (JS_DIR / 'modules' / 'modes' / 'pinpoint.js').read_text(encoding='utf-8')

    # Verify quiz-image-fullscreen button is removed in favor of direct-photo-click Lightbox
    assert 'id="quiz-image-fullscreen"' not in index_html, 'quiz-image-fullscreen ID must not be in index.html'
    assert 'quizImageFullscreen' not in state_js, 'quizImageFullscreen getter must be removed from state.js'

    # pinpoint.js wires direct photo click to openPhotoLightbox
    assert 'openPhotoLightbox(el.quizImage.src)' in pinpoint_js, (
        'pinpoint.js must open photo lightbox on clicking quiz image'
    )
    # pinpoint.js togglePhotoFullscreen delegates to lightbox
    assert 'isPhotoLightboxOpen()' in pinpoint_js, 'pinpoint.js togglePhotoFullscreen must check isPhotoLightboxOpen'


def test_leaderboard_enhancements_markup_and_modules() -> None:
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    state_js = (JS_DIR / 'modules' / 'state.js').read_text(encoding='utf-8')
    leaderboard_js = (JS_DIR / 'modules' / 'leaderboard.js').read_text(encoding='utf-8')
    leaderboard_css = (STATIC_DIR / 'css' / 'components' / 'leaderboard.css').read_text(encoding='utf-8')
    i18n_locales = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8') + (
        JS_DIR / 'modules' / 'locales' / 'pt_BR.js'
    ).read_text(encoding='utf-8')

    api_js = (JS_DIR / 'modules' / 'api.js').read_text(encoding='utf-8')
    setup_filters_js = (JS_DIR / 'modules' / 'setup_filters.js').read_text(encoding='utf-8')

    assert 'id="leaderboard-scope-pill"' in index_html, 'leaderboard-scope-pill ID missing from index.html'
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')
    assert 'leaderboardScopePill' in state_js, 'leaderboardScopePill getter missing from state.js'
    assert 'leaderboard-empty-row' in leaderboard_js, 'leaderboard.js must handle empty state'
    assert 'leaderboard-empty-row' in leaderboard_css, 'leaderboard.css must style empty state'
    assert 'rank-medal' in leaderboard_js or ('createRankBadge' in leaderboard_js and 'rank-medal' in formatters_js), (
        'leaderboard must apply rank medals'
    )
    assert 'leaderboard-scope-pill' in leaderboard_css, 'leaderboard.css must style scope pill'
    assert '.leaderboard-scope-pill:empty' in leaderboard_css, 'leaderboard.css must hide empty scope pill'
    assert '"leaderboard.empty"' in i18n_locales, 'locales must define leaderboard.empty key'
    assert '"leaderboard.perfect_badge"' in i18n_locales, 'locales must define leaderboard.perfect_badge key'
    assert 'min_date' in api_js, 'api.js must support min_date query parameter'
    assert 'max_date' in api_js, 'api.js must support max_date query parameter'
    assert 'countries' in api_js, 'api.js must support countries query parameter'
    assert 'cities' in api_js, 'api.js must support cities query parameter'
    assert 'people' in api_js, 'api.js must support people query parameter'
    assert 'albums' in api_js, 'api.js must support albums query parameter'
    assert 'people_mode' in api_js, 'api.js must support people_mode query parameter'
    assert 'getActiveFilterSummary' in setup_filters_js, 'setup_filters.js must export getActiveFilterSummary'
    assert 'getActiveFilterTooltip' in setup_filters_js, 'setup_filters.js must export getActiveFilterTooltip'
    assert 'formatFilterTooltip' in setup_filters_js, 'setup_filters.js must export formatFilterTooltip'
    assert 'isCustomFilteredActive' in setup_filters_js, 'setup_filters.js must export isCustomFilteredActive'
    assert 'leaderboardScopePill.title' in leaderboard_js, (
        'leaderboard.js must set title tooltip on leaderboardScopePill'
    )


def test_filter_persistence_and_people_mode_lifecycle() -> None:
    """Verify that initial library loading does not overwrite saved filters with defaults."""
    setup_filters_js = (JS_DIR / 'modules' / 'setup_filters.js').read_text(encoding='utf-8')
    index_html = INDEX_HTML.read_text(encoding='utf-8')

    # 1. HTML markup defines both Any and All buttons with proper data-people-mode
    assert 'id="people-mode-toggle"' in index_html
    assert 'data-people-mode="ANY"' in index_html
    assert 'data-people-mode="ALL"' in index_html

    # 2. setup_filters.js exports people mode helpers
    assert 'export function getSelectedPeopleMode' in setup_filters_js
    assert 'export function setPeopleMode' in setup_filters_js
    assert 'export function resetPeopleMode' in setup_filters_js
    assert 'export function updatePeopleModeToggleVisibility' in setup_filters_js

    # 3. onLibrariesChanged must accept shouldSave flag and default or allow avoiding overwrite during init
    assert 'export async function onLibrariesChanged(shouldSave = true)' in setup_filters_js
    # 4. initLibraries must call onLibrariesChanged(false) before restoreFilters
    assert 'await onLibrariesChanged(false)' in setup_filters_js
    assert 'restoreFilters()' in setup_filters_js


def test_batch_reveal_item_supports_optional_pin_id() -> None:
    """Verify BatchRevealItem supports optional true_pin_id for locationless Unshuffle."""
    from src.models import BatchRevealItem

    item_without_pin = BatchRevealItem(
        photo_id='photo-123',
        true_pin_id=None,
        actual_year=2024,
        actual_month=5,
    )
    assert item_without_pin.photo_id == 'photo-123'
    assert item_without_pin.true_pin_id is None


def test_html_favicon_and_pwa_assets_exist() -> None:
    """Verify all local favicon, icon, and manifest asset links in HTML markup resolve to disk."""
    import json

    html_files = [INDEX_HTML]
    for html_file in html_files:
        assert html_file.exists(), f'{html_file} must exist'
        content = html_file.read_text(encoding='utf-8')
        # Extract href attributes targeting /static/
        static_hrefs = re.findall(r'href=["\'](/static/[^"\'?]+)', content)
        for href in static_hrefs:
            rel_path = href.removeprefix('/static/')
            target_file = STATIC_DIR / rel_path
            assert target_file.exists(), f'File referenced in {html_file.name} not found: {target_file}'

    manifest_file = STATIC_DIR / 'favicons' / 'manifest.json'
    assert manifest_file.exists(), 'manifest.json must exist in static/favicons/'
    manifest_data = json.loads(manifest_file.read_text(encoding='utf-8'))
    for icon in manifest_data.get('icons', []):
        src = icon['src']
        if src.startswith('/static/'):
            rel_path = src.removeprefix('/static/')
            target_file = STATIC_DIR / rel_path
            assert target_file.exists(), f'Icon referenced in manifest.json not found: {target_file}'


def test_game_navigation_guards_and_history_handling() -> None:
    """Verify that browser back button (popstate) and tab-close (beforeunload) confirmation guards are registered."""
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    router_js = (JS_DIR / 'modules' / 'router.js').read_text(encoding='utf-8')
    common_js = JS_DIR / 'modules' / 'screens' / 'common.js'
    common_code = common_js.read_text(encoding='utf-8') if common_js.exists() else app_js

    assert 'window.addEventListener("beforeunload", handleBeforeUnload)' in app_js
    assert 'setNavigationGuard(' in app_js
    assert 'initRouter(' in app_js
    assert 'function isGameActive()' in common_code or 'function isGameActive()' in app_js
    assert 'window.addEventListener("popstate"' in router_js


def test_score_rollup_timing_and_audio_coordination() -> None:
    """Verify that score rollup duration benchmarks, single-goal summary bounds, and audio coordination are in place."""
    effects_js = (JS_DIR / 'modules' / 'effects.js').read_text(encoding='utf-8')
    pinpoint_js = (JS_DIR / 'modules' / 'modes' / 'pinpoint.js').read_text(encoding='utf-8')
    unshuffle_js = (JS_DIR / 'modules' / 'modes' / 'unshuffle.js').read_text(encoding='utf-8')
    table_js = (JS_DIR / 'modules' / 'summary' / 'table.js').read_text(encoding='utf-8')

    # 1. effects.js must implement centralized active rollup session management
    assert 'let activeRollupSession = null;' in effects_js
    assert 'function registerRollupAnimation' in effects_js
    assert 'function unregisterRollupAnimation' in effects_js
    assert 'function triggerRollupAudioTick' in effects_js

    # 2. pinpoint.js and unshuffle.js must not dilute total score rollup duration by multiplying round_number
    assert 'maxScore: maxRoundPoints * (reveal.round_number || 1)' not in pinpoint_js
    assert 'maxScore: maxRoundPoints * (revealData.round_number || 1)' not in unshuffle_js

    # 3. table.js must compute maxGoalScore for single-goal location/date animations
    assert 'maxGoalScore' in table_js
    assert 'animateScoreRollup(locCell, player.location_score ?? 0, maxGoalScore);' in table_js
    assert 'animateScoreRollup(dateCell, player.date_score ?? 0, maxGoalScore);' in table_js


def test_early_routing_prevents_lobby_flash() -> None:
    """Verify that deep link URLs prevent Flash of Incorrect Content (lobby flash) during page bootstrap."""
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    cards_css = (STATIC_DIR / 'css' / 'components' / 'cards.css').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')

    # 1. Inline head script in index.html tags non-lobby routes immediately
    assert (
        'document.documentElement.classList.add("route-non-lobby")' in index_html
        or "document.documentElement.classList.add('route-non-lobby')" in index_html
    )

    # 2. CSS immediately hides setup and leaderboard cards under route-non-lobby
    assert 'html.route-non-lobby #setup-card' in cards_css
    assert 'html.route-non-lobby #leaderboard-card' in cards_css

    # 3. app.js removes route-non-lobby on dispatch and initializes router immediately
    assert 'document.documentElement.classList.remove("route-non-lobby")' in app_js
    assert 'ensureLobbyInitialized' in app_js


def test_anti_cheat_timer_persistence_and_resume() -> None:
    """Verify that timer duration remaining is persisted in session storage and passed to startTimer on reload."""
    state_js = (JS_DIR / 'modules' / 'state.js').read_text(encoding='utf-8')
    timer_js = (JS_DIR / 'modules' / 'timer.js').read_text(encoding='utf-8')
    game_js = JS_DIR / 'modules' / 'screens' / 'game.js'
    game_code = (
        game_js.read_text(encoding='utf-8') if game_js.exists() else (JS_DIR / 'app.js').read_text(encoding='utf-8')
    )
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')

    # 1. state.js persists activeQuestionId, timerEndTimeMs, and timerTotalSeconds
    assert 'activeQuestionId: state.currentQuestion?.question_id ?? null' in state_js
    assert 'timerEndTimeMs: typeof state.timerEndTimeMs === "number" ? state.timerEndTimeMs : null' in state_js
    assert 'timerTotalSeconds: typeof state.timerTotalSeconds === "number" ? state.timerTotalSeconds : null' in state_js

    # 2. timer.js supports initialRemainingSeconds parameter
    assert 'export function startTimer(roundLength, getActiveModeFn = null, initialRemainingSeconds = null)' in timer_js

    # 3. game.js / app.js calculates remainingSeconds from session and server data
    assert (
        'startTimer(data.round_length, getActiveMode, remainingSeconds);' in game_code
        or 'startTimer(data.round_length, getActiveMode, remainingSeconds);' in app_js
    )


def test_unknown_route_displays_404_card() -> None:
    """Verify that invalid/unknown routes render a localized 404 card rather than silently falling back to lobby."""
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    en_us = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_br = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    # 1. HTML defines game-ended-icon and does not have static data-i18n attributes on dynamic title/msg
    assert 'id="game-ended-icon"' in index_html
    assert '<h2 id="game-ended-title">Game Ended</h2>' in index_html
    assert '<p id="game-ended-msg" class="ended-card-msg">This game session is no longer active.</p>' in index_html

    # 2. Locale files define 404 title and message strings for both unknown routes and non-existent matches
    assert '"game_ended.not_found_title"' in en_us
    assert '"game_ended.not_found_msg"' in en_us
    assert '"game_ended.match_not_found_title"' in en_us
    assert '"game_ended.match_not_found_msg"' in en_us
    assert '"game_ended.not_found_title"' in pt_br
    assert '"game_ended.not_found_msg"' in pt_br
    assert '"game_ended.match_not_found_title"' in pt_br
    assert '"game_ended.match_not_found_msg"' in pt_br

    # 3. app.js handles RouteType.UNKNOWN explicitly with 404 card
    assert 'case RouteType.UNKNOWN:' in app_js
    assert 't("game_ended.not_found_title")' in app_js
    assert 't("game_ended.not_found_msg"' in app_js
    assert 't("game_ended.match_not_found_title")' in app_js
    assert 't("game_ended.match_not_found_msg"' in app_js


def test_screen_and_player_position_persistence_on_reload() -> None:
    """Verify that current screen (reveal vs guessing vs pass_device) and player state are restored on reload."""
    state_js = (JS_DIR / 'modules' / 'state.js').read_text(encoding='utf-8')
    game_js = JS_DIR / 'modules' / 'screens' / 'game.js'
    game_code = (
        game_js.read_text(encoding='utf-8') if game_js.exists() else (JS_DIR / 'app.js').read_text(encoding='utf-8')
    )
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')

    # 1. state.js tracks currentScreen, lastReveal, and passConfirmed
    assert 'currentScreen: state.currentScreen ?? null' in state_js
    assert 'lastReveal: state.lastReveal ?? null' in state_js
    assert 'passConfirmed: Boolean(state.passConfirmed)' in state_js

    # 2. app.js restores reveal UI without skipping round if reloading on reveal screen
    assert 'if (session.currentScreen === "reveal" && session.lastReveal)' in app_js
    assert 'activeMode.renderReveal(el.revealUi, session.lastReveal);' in app_js

    # 3. game.js / app.js remembers whether pass-device was already confirmed for active question
    assert (
        'session.activeQuestionId === data.question_id && session.passConfirmed' in game_code
        or 'session.activeQuestionId === data.question_id && session.passConfirmed' in app_js
    )

    # 4. pinpoint.js restores quizImage.src from revealData on reload
    pinpoint_js = (JS_DIR / 'modules' / 'modes' / 'pinpoint.js').read_text(encoding='utf-8')
    assert 'el.quizImage.src = mediaUrl;' in pinpoint_js

    # 5. unshuffle.js hides single-photo mediaFrame on reveal
    shuffle_js = (JS_DIR / 'modules' / 'modes' / 'unshuffle.js').read_text(encoding='utf-8')
    assert 'if (el.mediaFrame) el.mediaFrame.classList.add("hidden");' in shuffle_js


def test_prepare_game_flow_and_modal_regression() -> None:
    """Verify that Prepare Game launch button, 2-tab modal, and removal of challenges-page-create-btn are respected."""
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    admin_js = (JS_DIR / 'modules' / 'admin.js').read_text(encoding='utf-8')
    challenges_page_js = read_challenges_page_js()
    en_us = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')

    # 1. Prepare Game button is present on setup card
    assert 'id="prepare-game-btn"' in index_html, 'prepare-game-btn missing from index.html'
    assert 'challenges-page-create-btn' not in index_html, (
        'challenges-page-create-btn should be removed from index.html'
    )
    assert 'challenges-page-create-btn' not in challenges_page_js, (
        'challenges-page-create-btn should be removed from challenges_page.js'
    )

    # 2. Prepare Game modal structure has 2 tabs: local and challenge
    assert 'id="prepare-game-modal"' in index_html
    assert 'id="tab-local-game"' in index_html
    assert 'id="tab-challenge-game"' in index_html
    assert '⚔️' in index_html
    assert 'id="pane-local-game"' in index_html
    assert 'id="pane-challenge-game"' in index_html

    # 3. Local tab contains player input component and start match button
    assert 'id="player-input-root"' in index_html
    assert 'id="player-count-badge"' in index_html
    assert 'id="start-match-btn"' in index_html

    # 4. Challenge tab contains creator name, title, and expiration
    assert 'id="challenge-creator-name-input"' in index_html
    assert 'id="challenge-title-input"' in index_html
    assert 'id="challenge-expiration"' in index_html
    assert 'id="challenge-generate-btn"' in index_html

    # 5. admin.js provides auto-title generation
    assert 'generateAutoChallengeTitle' in admin_js

    # 6. Localization keys exist
    assert '"setup.prepare_game_btn"' in en_us
    assert '"setup.tab_local"' in en_us
    assert '"setup.tab_challenge"' in en_us
    assert '"setup.prepare_modal_title"' in en_us


def test_challenge_share_qr_code_regression() -> None:
    """Verify that QR Code button is placed beside copy link button, and QR component/translations exist."""
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    admin_js = (JS_DIR / 'modules' / 'admin.js').read_text(encoding='utf-8')
    challenge_js = read_challenge_bundle_js()
    qrcode_js = (JS_DIR / 'modules' / 'components' / 'qrcode.js').read_text(encoding='utf-8')
    en_us = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_br = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')
    modals_css = (STATIC_DIR / 'css' / 'components' / 'modals.css').read_text(encoding='utf-8')

    share_box_js = (JS_DIR / 'modules' / 'components' / 'share_box.js').read_text(encoding='utf-8')

    # 1. QR Code button is positioned alongside Copy Link button in share-url-container
    assert 'id="challenge-copy-link-btn"' in index_html
    assert 'id="challenge-qr-btn"' in index_html
    assert 'id="challenge-qr-container"' in index_html
    assert 'id="challenge-qr-code"' in index_html

    # 2. qrcode.js exports createQRCodeSvg and renderQRCode
    assert 'export function createQRCodeSvg' in qrcode_js
    assert 'export function renderQRCode' in qrcode_js

    # 3. share_box.js and admin.js standardize and reuse the share box component
    assert 'import { renderQRCode } from "./qrcode.js"' in share_box_js
    assert 'renderQRCode(qrDisplay' in share_box_js
    assert 'urlInput.value = currentUrl' in share_box_js
    assert 'setupShareBox' in admin_js
    assert 'setupShareBox' in challenge_js

    # 4. challenge module uses standardized share component
    assert 'renderShareUrlContainerHtml' in challenge_js
    assert 'setupShareBox' in challenge_js

    # 5. Locales define QR code keys
    for locale in (en_us, pt_br):
        assert '"challenge.qr_code"' in locale
        assert '"challenge.qr_code_title"' in locale
        assert '"challenge.scan_qr_hint"' in locale

    # 6. CSS includes QR container and responsive button styling
    assert '.btn-qr-code' in modals_css
    assert '.challenge-qr-container' in modals_css
    assert '.challenge-qr-display' in modals_css

    # 7. QR button contains vector QR SVG icon
    assert '<rect width="5" height="5" x="3" y="3" rx="1"' in index_html
    assert '📱' not in index_html


def test_challenge_mode_disallows_game_restart() -> None:
    """Verify that restart buttons and actions are disallowed during non-local / challenge matches."""
    challenge_js = read_challenge_bundle_js()
    setup_js = (JS_DIR / 'modules' / 'screens' / 'setup.js').read_text(encoding='utf-8')
    common_js = (JS_DIR / 'modules' / 'screens' / 'common.js').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')

    # 1. challenge.js hides restart buttons in question and reveal screens, and restores on reset
    assert 'if (el.gameRestartBtn) el.gameRestartBtn.classList.add("hidden");' in challenge_js
    assert 'if (el.revealRestartBtn) el.revealRestartBtn.classList.add("hidden");' in challenge_js
    assert 'if (el.gameRestartBtn) el.gameRestartBtn.classList.remove("hidden");' in challenge_js
    assert 'if (el.revealRestartBtn) el.revealRestartBtn.classList.remove("hidden");' in challenge_js

    # 2. Unified reveal actions in #reveal-ui share el.revealRestartBtn across all game modes
    assert 'el.revealRestartBtn' in challenge_js
    assert 'el.revealRestartBtn' in common_js

    # 3. setup.js guards restartSameGame and handleAbandonGame
    assert 'state.startingMatch || (challenge && challenge.isActive())' in setup_js
    assert 'action === "restart" && challenge && challenge.isActive()' in setup_js

    # 4. common.js guards confirmAbandonMatch
    assert 'action === "restart" && challenge' in common_js

    # 5. app.js binds guards on restart buttons and removes dead shortcut callbacks
    assert 'bindClick(el.gameRestartBtn, () => {\n  if (challenge.isActive()) return;' in app_js
    assert 'bindClick(el.revealRestartBtn, () => {\n  if (challenge.isActive()) return;' in app_js
    assert 'onRestartMatch' not in app_js


def test_challenges_hub_list_updates_language_dynamically() -> None:
    """Verify that challenges-hub-list and hero stats are dynamically updated when language changes."""
    challenges_page_js = read_challenges_page_js()
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    index_html = INDEX_HTML.read_text(encoding='utf-8')

    # 1. challenges_page.js exports refreshChallengesPageLanguage
    assert 'export function refreshChallengesPageLanguage()' in challenges_page_js
    assert 'updateHeroStats();' in challenges_page_js
    assert 'renderChallenges();' in challenges_page_js

    # 2. app.js imports and calls refreshChallengesPageLanguage in refreshActiveScreenLanguage
    assert 'refreshChallengesPageLanguage' in app_js
    assert 'refreshChallengesPageLanguage();' in app_js

    # 3. index.html has data-i18n attributes on challenges page components
    assert 'id="challenges-hub-list"' in index_html
    assert 'id="challenges-page-refresh-btn"' in index_html
    assert 'data-i18n-title="challenges_page.refresh_btn"' in index_html


def test_challenges_ui_streamlining_and_minimal_refresh_buttons() -> None:
    """Verify that challenges page hero stats, back button, and detailed top bar are removed,
    replaced by compact badges, and refresh buttons are minimalistic icons.
    """
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    challenges_page_js = read_challenges_page_js()
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')
    buttons_css = (STATIC_DIR / 'css' / 'components' / 'buttons.css').read_text(encoding='utf-8')

    # 1. Removal of hero stats grid & back button from index.html and JS
    assert 'challenges-hero-stats' not in index_html
    assert 'challenges-page-back-btn' not in index_html
    assert 'challenges-hero-stats' not in challenge_css
    assert '_backBtnEl' not in challenges_page_js
    assert 'stat-active-challenges' not in challenges_page_js

    # 2. Compact total badge is inside challenges-toolbar and updated by updateHeroStats
    assert 'id="challenges-page-total-badge"' in index_html
    toolbar_pos = index_html.find('challenges-toolbar')
    toolbar_section = index_html[toolbar_pos : index_html.find('id="challenges-hub-list"')]
    assert 'id="challenges-page-total-badge"' in toolbar_section
    assert '_totalBadgeEl.textContent =' in challenges_page_js

    # 3. Detailed challenge card restructured (top-bar removed, status pill before title with
    # remaining time if active, card-time-status removed)
    assert 'detailed-card-top-bar' not in challenges_page_js
    assert 'card-header-row' in challenges_page_js
    assert 'card-title-wrap' in challenges_page_js
    assert '${statusPillHtml}' in challenges_page_js
    assert 'card-host-row' in challenges_page_js
    assert 'card-time-status' not in challenges_page_js
    assert 'timeStatusHtml' not in challenges_page_js
    assert 'card-time-status' not in challenge_css
    assert '${t("challenges_page.status_active")} • ${formatRelativeTime(diffMs, false)}' in challenges_page_js

    # 4. Filter pill prevents line breaking
    assert 'white-space: nowrap;' in challenge_css

    # 5. Minimalistic icon refresh buttons
    assert 'id="challenges-page-refresh-btn" class="btn-icon-action"' in index_html
    assert 'id="refresh-leaderboard" class="btn-icon-action"' in index_html
    assert '.btn-icon-action' in buttons_css


def test_challenge_invite_counter_clarity() -> None:
    """Verify that challenge invite counter expresses count as 'You + this many friends',
    supports zero/one/other pluralization, and updates dynamically on language switch.
    """
    challenge_js = read_challenge_bundle_js()
    i18n_js = (JS_DIR / 'modules' / 'i18n.js').read_text(encoding='utf-8')
    en_us = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_br = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')

    # 1. challenge.js calculates friends count relative to the current player
    assert 'const friendsCount =' in challenge_js
    assert 'sessionPlayerName' in challenge_js
    assert 'Math.max(0, finishedCount - 1)' in challenge_js
    assert 't("challenge.finisher_count", friendsCount)' in challenge_js

    # 2. challenge.js exposes refreshLanguage for dynamic updates
    assert 'refreshLanguage()' in challenge_js

    # 3. i18n.js supports forms.zero in plural() and t()
    assert 'if (n === 0 && forms.zero)' in i18n_js
    assert '"zero" in entry' in i18n_js

    # 4. English locale defines clear You + friends strings with zero/one/other
    assert '"challenge.finisher_count": {' in en_us
    assert '"zero": "You + 0 friends have finished"' in en_us
    assert '"one": "You + 1 friend has finished"' in en_us
    assert '"other": "You + {count} friends have finished"' in en_us

    # 5. Portuguese locale defines clear Você + amigos strings com zero/one/other
    assert '"challenge.finisher_count": {' in pt_br
    assert '"zero": "Você + 0 amigos concluíram"' in pt_br
    assert '"one": "Você + 1 amigo concluiu"' in pt_br
    assert '"other": "Você + {count} amigos concluíram"' in pt_br

    # 6. challenge-invite screen is shown to all finishers (no auto-transition bypass)
    assert 'finishedCount >= 2' not in challenge_js


def test_home_leaderboard_play_mode_and_accordion_meta() -> None:
    """Verify that home page leaderboard has a PlayMode column and accordion shows match-meta-items."""
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    leaderboard_js = (JS_DIR / 'modules' / 'leaderboard.js').read_text(encoding='utf-8')
    setup_filters_js = (JS_DIR / 'modules' / 'setup_filters.js').read_text(encoding='utf-8')
    filters_css = (STATIC_DIR / 'css' / 'components' / 'filters.css').read_text(encoding='utf-8')
    leaderboard_css = (STATIC_DIR / 'css' / 'components' / 'leaderboard.css').read_text(encoding='utf-8')
    en_us = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_br = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')

    # 1. Leaderboard table has data-sort="play_mode"
    assert '<th data-sort="play_mode" data-i18n="leaderboard.col_play_mode">' in index_html
    assert 'getPlayModeInfo' in leaderboard_js
    assert 'icon: "⚔️"' in leaderboard_js
    assert 'cellPlayMode' in leaderboard_js
    assert 'col-play-mode' in leaderboard_js
    assert '.playmode-badge' in leaderboard_css
    assert '.playmode-badge.mode-local' in leaderboard_css
    assert '.playmode-badge.mode-challenge' in leaderboard_css

    # 2. Locale strings for play mode
    assert '"leaderboard.col_play_mode": "Mode"' in en_us
    assert '"leaderboard.col_play_mode": "Modo"' in pt_br
    assert '"leaderboard.mode_local": "Local"' in en_us
    assert '"leaderboard.mode_challenge": "Challenge"' in en_us
    assert '"leaderboard.mode_challenge": "Desafio"' in pt_br

    # 3. Accordion toggle contains match-meta-items container
    assert 'id="filters-accordion-meta"' in index_html
    assert 'class="match-meta-items filters-accordion-meta"' in index_html
    assert '.filters-accordion-meta' in filters_css
    assert '.filters-accordion.expanded .filters-accordion-meta' in filters_css
    assert 'getMatchMetaCategories' in setup_filters_js
    assert 'renderMatchMetaItemsHtml' in setup_filters_js
    assert 'filters-accordion-meta' in setup_filters_js


def test_reveal_and_all_map_fullscreen_controls() -> None:
    """Verify that reveal-map-fullscreen and all map fullscreen controls are properly wired,
    handled, and bound to shortcuts and click events.
    """
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    state_js = (JS_DIR / 'modules' / 'state.js').read_text(encoding='utf-8')
    maps_js = (JS_DIR / 'modules' / 'maps.js').read_text(encoding='utf-8')
    pinpoint_js = (JS_DIR / 'modules' / 'modes' / 'pinpoint.js').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    review_deck_js = (JS_DIR / 'modules' / 'components' / 'review_deck.js').read_text(encoding='utf-8')

    # 1. Elements exist in HTML and state.js / dynamic review deck
    assert 'id="reveal-map-fullscreen"' in index_html
    assert 'id="guess-map-fullscreen"' in index_html
    assert 'journey-map-fullscreen' in review_deck_js
    assert 'revealMapFullscreen' in state_js
    assert 'revealMapShell' in state_js
    assert 'journeyMapFullscreen' in state_js
    assert 'journeyMapShell' in state_js

    # 2. ensureMapFullscreenButton sets click handler on existing or dynamic button
    assert 'btn.onclick = (e) =>' in maps_js
    assert 'toggleMapFullscreen(shell)' in maps_js

    # 3. toggleMapFullscreen supports active screen shells and document.fullscreenElement exit
    assert 'targetShell =' in maps_js
    assert 'el.revealMapShell' in maps_js
    assert 'el.journeyMapShell' in maps_js
    assert 'el.guessMapShell' in maps_js

    # 4. Global initialization and event listeners
    assert 'initMapFullscreenControls' in maps_js
    assert 'initMapFullscreenControls()' in app_js
    assert 'fullscreenchange' in maps_js
    assert 'syncFullscreenButtons()' in maps_js

    # 5. pinpoint.js wires up revealMapFullscreen and guessMapFullscreen
    assert 'el.revealMapFullscreen.onclick =' in pinpoint_js
    assert 'el.guessMapFullscreen.onclick =' in pinpoint_js
    assert 'L.DomEvent.disableClickPropagation(el.revealMapFullscreen)' in pinpoint_js

    # 6. app.js shortcut handles reveal and summary screens
    assert 'onToggleFullscreen:' in app_js
    assert 'toggleMapFullscreen(el.revealMapShell)' in app_js
    assert 'toggleMapFullscreen(el.journeyMapShell)' in app_js


def test_match_meta_item_time_limit_and_config_support() -> None:
    """Verify that match_meta.js supports reading round_length, game_mode, location_mode,
    and date_mode from both top-level fields and nested data.config (as returned by MatchSummaryResponse),
    and localizes timer values via setup.round_{rawRoundLen}.
    """
    match_meta_js = (JS_DIR / 'modules' / 'components' / 'match_meta.js').read_text(encoding='utf-8')

    # 1. Inspects data.config fallback for round_length, game_mode, location_mode, date_mode
    assert 'const filterConfig = data.config || data;' in match_meta_js
    assert 'data.game_mode || filterConfig.game_mode' in match_meta_js
    assert 'data.location_mode !== undefined ? data.location_mode : filterConfig.location_mode' in match_meta_js
    assert 'data.date_mode !== undefined ? data.date_mode : filterConfig.date_mode' in match_meta_js
    assert 'data.round_length || filterConfig.round_length' in match_meta_js

    # 2. Uses setup.round_{rawRoundLen} translation key for friendly labels (e.g. '2 min')
    assert 'const timerKey = `setup.round_${rawRoundLen}`;' in match_meta_js
    assert 't(timerKey)' in match_meta_js or 'tOr(timerKey' in match_meta_js
    assert 'meta.time_unlimited' in match_meta_js


def test_challenge_error_card_i18n_and_language_refresh() -> None:
    """Verify that challenge-error screen embeds data-i18n attributes and dynamically refreshes
    on language toggle via challenge.refreshLanguage().
    """
    challenge_js = read_challenge_bundle_js()
    en_us = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_br = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')

    # 1. Error screen embeds data-i18n attributes for title, back button, and error message
    assert 'data-i18n="challenge.error_title"' in challenge_js
    assert 'data-i18n="challenge.back_home"' in challenge_js
    assert 'data-i18n="${key}"' in challenge_js or 'data-i18n=' in challenge_js

    # 2. Tracks current error state and resolves i18n keys
    assert 'this.currentError =' in challenge_js
    assert '"challenge.error_expired"' in challenge_js

    # 4. English and Portuguese define localized error strings
    for locale_content in (en_us, pt_br):
        assert '"challenge.error_title"' in locale_content
        assert '"challenge.error_expired"' in locale_content
        assert '"challenge.back_home"' in locale_content


def test_challenges_page_share_drawer_and_results_button() -> None:
    """Verify that challenges_page.js uses an intuitive share button, expandable QR/link share drawer,
    and converts inactive play buttons into results deep links without duplicate buttons.
    """
    challenges_page_js = read_challenges_page_js()
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')
    en_us = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_br = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')

    # 1. Imports and invokes renderShareUrlContainerHtml and setupShareBox from share_box.js
    assert 'renderShareUrlContainerHtml' in challenges_page_js and 'share_box.js' in challenges_page_js
    assert 'setupShareBox(' in challenges_page_js

    # 2. Intuitive share button in header with SVG icon & state tracking
    assert 'btn-share-challenge-hub' in challenges_page_js
    assert '.btn-share-challenge-hub' in challenge_css
    assert 'toggleChallengeShare' in challenges_page_js
    assert '_expandedShareDrawers' in challenges_page_js

    # 3. Expandable Share Drawer with standardized share-url-container
    assert 'challenge-hub-share-drawer' in challenges_page_js
    assert '.challenge-hub-share-drawer' in challenge_css
    assert 'renderShareUrlContainerHtml(ch.play_url' in challenges_page_js

    # 4. Challenge cards render Results button (linking to /play/:token/summary with integrated replay)
    assert 'btn-results-challenge' in challenges_page_js
    assert '.btn-results-challenge' in challenge_css
    assert 'btn-play-challenge' in challenges_page_js
    assert '/play/${escapeHtml(ch.capability_token)}/summary' in challenges_page_js
    assert 'navigate(`/play/${token}/summary`)' in challenges_page_js
    assert 'navigate(`/play/${token}`)' in challenges_page_js
    assert 'btn-replay-challenge' not in challenges_page_js
    assert '.btn-replay-challenge' not in challenge_css

    # 5. Redundant footer copy button removed
    assert '.footer-left-actions .btn-copy-challenge-link' not in challenge_css

    # 6. Locale strings for share & results exist in both locales (replay pruned)
    for locale in (en_us, pt_br):
        assert '"challenges_page.share_btn"' in locale
        assert '"challenges_page.results_btn"' in locale
        assert '"challenges_page.replay_btn"' not in locale
        assert '"challenges_page.share_drawer_title"' in locale
        assert '"challenges_page.scan_qr_hint"' in locale


def test_challenge_summary_replay_unification_and_mobile_optimization() -> None:
    """Verify that challenge summary unifies round review with the match replay engine,
    includes the grand-reveal-replay-action-btn, and maintains mobile responsiveness.
    """
    challenge_js = read_challenge_bundle_js()
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')

    # 1. Challenge summary embeds unified replay in review deck without redundant action button or banner
    assert 'grand-reveal-replay-action-btn' not in challenge_js
    assert 'grand-reveal-replay-btn' not in challenge_js
    assert 'challenge-replay-banner' not in challenge_js
    assert 'callerCompletedRound' in challenge_js
    summary_js = (JS_DIR / 'modules' / 'challenge' / 'summary.js').read_text(encoding='utf-8')
    assert 'loadSession(capabilityToken)' not in summary_js
    assert 'capabilityToken' not in summary_js

    # 2. Grand reveal standings table hides accuracy column on mobile screens and excludes unnecessary avg-round column
    assert '<th class="col-acc text-right hide-on-mobile">' in challenge_js
    assert '<td class="col-acc text-right hide-on-mobile">' in challenge_js
    assert 'col-avg-round' not in challenge_js
    assert 'summary.col_avg_round' not in challenge_js

    # 3. Challenge replay banner styling removed from challenge.css
    assert '.challenge-replay-banner' not in challenge_css
    assert '.challenge-replay-cta-btn' not in challenge_css

    # 4. Mobile responsive rules defined for grand reveal, table, and summary actions
    assert '.challenge-grand-reveal' in challenge_css
    assert '#grand-reveal-table' in challenge_css
    assert '.summary-actions' in challenge_css


def test_challenges_page_standings_rank_column_formatting() -> None:
    """Verify that challenges_page.js correctly formats rank via formatRank instead of formatPlace,
    preventing 'unknown' place string fallback in the standings drawer table.
    """
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')
    challenges_page_js = read_challenges_page_js()
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')

    # 1. formatters.js exports formatRank function
    assert 'export function formatRank(rank, options = {})' in formatters_js

    # 2. challenges_page.js imports formatRank and does not mis-import formatPlace
    assert 'formatRank' in challenges_page_js
    assert 'formatPlace' not in challenges_page_js

    # 3. challenges_page.js computes rankBadge with formatRank
    assert 'const rankBadge = formatRank(e.rank || idx + 1);' in challenges_page_js
    assert '<td class="col-rank">${rankBadge}</td>' in challenges_page_js

    # 4. Standings table header has matching col-rank class
    assert '<th class="col-rank">${t("challenges_page.rank_col")}</th>' in challenges_page_js

    # 5. challenge.css defines col-rank with width and nowrap
    assert '.col-rank {' in challenge_css
    assert 'width: 50px;' in challenge_css
    assert 'white-space: nowrap;' in challenge_css


def test_standardized_leaderboard_elements_and_layout() -> None:
    """Verify that leaderboard/standings elements (rank badge, player cell, rounds badge,
    table classes) are standardized and reused across leaderboard, summary, and challenge views.
    """
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')
    leaderboard_js = (JS_DIR / 'modules' / 'leaderboard.js').read_text(encoding='utf-8')
    app_js = (STATIC_DIR / 'js' / 'app.js').read_text(encoding='utf-8')
    podium_js = (JS_DIR / 'modules' / 'summary' / 'podium.js').read_text(encoding='utf-8')
    summary_table_js = (JS_DIR / 'modules' / 'summary' / 'table.js').read_text(encoding='utf-8')
    challenge_js = read_challenge_bundle_js()
    challenges_page_js = read_challenges_page_js()
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')

    # 1. Centralized formatters exist in formatters.js
    assert 'export function createRankBadge(rank, options = {})' in formatters_js
    assert 'export function formatRankBadge(rank, options = {})' in formatters_js
    assert 'export function formatRoundsBadge(completedRounds, totalRounds, isFinished = false)' in formatters_js
    assert 'export function formatPlayerCellHtml(playerName, options = {})' in formatters_js
    assert 'class="player-name-text player-profile-link"' in formatters_js
    assert 'href="/players/${encodeURIComponent(playerName)}"' in formatters_js
    assert 'event.target.closest("a.player-profile-link")' in app_js
    assert 'name.className = "podium-name player-profile-link";' in podium_js
    assert 'name.href = `/players/${encodeURIComponent(player.player_name)}`;' in podium_js

    # 2. leaderboard.js reuses createRankBadge
    assert 'createRankBadge' in leaderboard_js

    # 3. summary/table.js reuses createRankBadge and standardized classes
    assert 'createRankBadge' in summary_table_js
    assert 'col-rank' in summary_table_js
    assert 'col-player' in summary_table_js

    # 4. challenge.js and challenges_page.js reuse formatRoundsBadge and formatPlayerCellHtml
    assert 'formatRoundsBadge' in challenge_js
    assert 'formatPlayerCellHtml' in challenge_js
    assert 'standings-table' in challenge_js

    assert 'formatRoundsBadge' in challenges_page_js
    assert 'formatPlayerCellHtml' in challenges_page_js
    assert 'standings-table-wrap table-scroll' in challenges_page_js
    assert 'class="mini-podium-name player-profile-link"' in challenges_page_js

    # 5. Shared styling in challenge.css
    assert '.standings-table tr.winner-row' in challenge_css
    assert '.winner-crown' not in challenge_css
    assert '.col-progress' in challenge_css
    assert '.col-rounds' in challenge_css


def test_card_header_actions_containment_and_share_icon_simplification() -> None:
    """Verify that card-header-actions (share button & deactivate button) are always contained
    inside card-header-row with flex-wrap: nowrap, and btn-share-challenge-hub is simplified
    to just the symbol icon across all screen widths.
    """
    challenges_page_js = read_challenges_page_js()
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')

    # 1. btn-share-text is removed from JavaScript rendering and CSS rules
    assert 'btn-share-text' not in challenges_page_js
    assert 'btn-share-text' not in challenge_css

    # 2. Share button has svg icon, title and accessibility aria-label
    assert 'btn-share-challenge-hub' in challenges_page_js
    assert 'share-icon' in challenges_page_js
    assert 'aria-label="${t("challenges_page.share_btn")}"' in challenges_page_js

    # 3. Deactivate button has icon, title and aria-label
    assert 'btn-deactivate-challenge-hub' in challenges_page_js
    assert 'aria-label="${t("challenges_page.deactivate_btn")}"' in challenges_page_js

    # 4. card-header-row enforces nowrap containment
    assert '.card-header-row {' in challenge_css
    card_header_row_css = challenge_css[
        challenge_css.find('.card-header-row {') : challenge_css.find('.card-title-wrap {')
    ]
    assert 'flex-wrap: nowrap;' in card_header_row_css

    # 5. card-header-actions has flex-shrink: 0 and flex-wrap: nowrap
    assert '.card-header-actions {' in challenge_css
    card_header_actions_css = challenge_css[
        challenge_css.find('.card-header-actions {') : challenge_css.find('.btn-action-icon {')
    ]
    assert 'flex-shrink: 0;' in card_header_actions_css
    assert 'flex-wrap: nowrap;' in card_header_actions_css

    # 6. btn-share-challenge-hub is styled uniformly as 34x34 icon button
    assert '.btn-share-challenge-hub {' in challenge_css
    share_btn_css = challenge_css[
        challenge_css.find('.btn-share-challenge-hub {') : challenge_css.find('.btn-share-challenge-hub svg {')
    ]
    assert 'width: 34px !important;' in share_btn_css
    assert 'height: 34px !important;' in share_btn_css


def test_challenge_gameplay_flow_and_label_integrity() -> None:
    """Verify that date comparison chips use true_date and reveal.js updates state.lastReveal."""
    challenge_dir = JS_DIR / 'modules' / 'challenge'
    summary_js = (challenge_dir / 'summary.js').read_text(encoding='utf-8')
    reveal_js = (challenge_dir / 'reveal.js').read_text(encoding='utf-8')
    en_us_js = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_br_js = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')

    # 1. Carousel date chip uses challenge.true_date instead of true_location
    assert '${t("challenge.true_date")}:' in summary_js
    assert '${t("challenge.true_location")}:' not in summary_js

    # 2. Grand Reveal summary does not render redundant hub/home navigation buttons
    assert 'grand-reveal-hub-btn' not in summary_js
    assert 'grand-reveal-home-btn' not in summary_js

    # 3. reveal.js updates state.lastReveal for state consistency
    assert 'state.lastReveal = formattedReveal;' in reveal_js

    # 4. Translations for true_date and challenges_hub exist in both locales
    assert '"challenge.true_date": "Actual Date"' in en_us_js
    assert '"challenge.true_date": "Data Real"' in pt_br_js
    assert '"challenge.challenges_hub": "Challenges"' in en_us_js
    assert '"challenge.challenges_hub": "Desafios"' in pt_br_js


def test_leaderboard_hidden_during_round_reviews() -> None:
    """Verify that leaderboardCard is hidden in showCard and round review screen modules."""
    common_js = (JS_DIR / 'modules' / 'screens' / 'common.js').read_text(encoding='utf-8')
    screens_reveal_js = (JS_DIR / 'modules' / 'screens' / 'reveal.js').read_text(encoding='utf-8')
    challenge_reveal_js = (JS_DIR / 'modules' / 'challenge' / 'reveal.js').read_text(encoding='utf-8')

    # 1. showCard includes el.leaderboardCard in default card hiding list
    assert 'el.leaderboardCard' in common_js

    # 2. Local reveal explicitly hides leaderboardCard
    assert 'el.leaderboardCard.classList.add("hidden");' in screens_reveal_js

    # 3. Challenge reveal explicitly hides leaderboardCard
    assert 'el.leaderboardCard.classList.add("hidden");' in challenge_reveal_js


def test_dynamic_multiplayer_live_feedback_features() -> None:
    """Verify Options 1 to 4 dynamic real-time feedback implementations across JS, CSS, and locales."""
    toast_js = (JS_DIR / 'modules' / 'components' / 'activity_toast.js').read_text(encoding='utf-8')
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')
    reveal_js = (JS_DIR / 'modules' / 'challenge' / 'reveal.js').read_text(encoding='utf-8')
    summary_js = (JS_DIR / 'modules' / 'challenge' / 'summary.js').read_text(encoding='utf-8')
    en_us_js = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_br_js = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')

    # 1. Option 1: Activity Toast Component & CSS
    assert 'export function showActivityToast' in toast_js
    assert 'export function clearActivityToasts' in toast_js
    assert '.activity-toast-container' in challenge_css
    assert '.activity-toast' in challenge_css

    # 2. Option 2: Animated Table Row Flash
    assert '.row-arrival-flash' in challenge_css
    assert '@keyframes rowArrivalPulse' in challenge_css
    assert 'flashOpponentRows' in reveal_js
    assert 'row-arrival-flash' in summary_js

    # 3. Option 3: Live Header Activity Badges
    assert '.challenge-live-pill' in challenge_css
    assert 'ensureLivePill' in reveal_js
    assert 'challenge-round-live-pill' in reveal_js
    assert 'grand-reveal-live-pill' in summary_js

    # 4. Option 4: Background Polling for Game Results (Grand Reveal)
    assert 'startSummaryPolling' in summary_js
    assert 'updateSummaryLive' in summary_js
    assert 'renderStandingsRows' in summary_js

    # 5. Locales
    assert '"challenge.player_submitted_round":' in en_us_js
    assert '"challenge.player_submitted_round":' in pt_br_js
    assert '"challenge.player_finished_challenge":' in en_us_js
    assert '"challenge.player_finished_challenge":' in pt_br_js
    assert '"challenge.live_answered_tally":' in en_us_js
    assert '"challenge.live_answered_tally":' in pt_br_js
    assert '"challenge.live_finished_tally":' in en_us_js
    assert '"challenge.live_finished_tally":' in pt_br_js


def test_past_opponent_submissions_do_not_trigger_notifications() -> None:
    """Verify past submissions during initial screen load do not fire activity toasts or row flashes."""
    reveal_js = (JS_DIR / 'modules' / 'challenge' / 'reveal.js').read_text(encoding='utf-8')
    summary_js = (JS_DIR / 'modules' / 'challenge' / 'summary.js').read_text(encoding='utf-8')

    # 1. reveal.js startPolling tracks isInitial and passes it to updateRoundReveal
    assert 'let isInitial = true;' in reveal_js
    assert 'this.updateRoundReveal(data, roundIndex, { isInitial });' in reveal_js
    assert 'isInitial = false;' in reveal_js

    # 2. reveal.js updateRoundReveal guards toasts and row flashes with !isInitial
    assert 'if (!isInitial) {' in reveal_js
    assert 'this.flashOpponentRows(newOpponents);' in reveal_js
    assert 'showActivityToast({' in reveal_js

    # 3. summary.js startSummaryPolling tracks isInitial and passes it to updateSummaryLive
    assert 'let isInitial = true;' in summary_js
    assert 'this.updateSummaryLive(data, { isInitial });' in summary_js
    assert 'if (!isInitial) {' in summary_js


def test_challenge_summary_carousel_map_preserves_view_and_avoids_zoom_resets() -> None:
    """Verify carousel round map reuses active instance and preserves zoom view during background polling."""
    summary_js = (JS_DIR / 'modules' / 'challenge' / 'summary.js').read_text(encoding='utf-8')
    session_js = (JS_DIR / 'modules' / 'challenge' / 'session.js').read_text(encoding='utf-8')

    # 1. session.js maintains carouselLayers tracking
    assert 'carouselLayers: [],' in session_js
    assert 'carouselMap.removeLayer(layer)' in session_js or 'carouselMap.removeLayer(l)' in session_js

    # 2. summary.js renderCarouselRound accepts preserveView option and reuses map instance
    assert 'renderCarouselRound(data, roundIdx, { preserveView = false } = {})' in summary_js
    assert 'needsNewMap' in summary_js
    assert 'fitMapToBounds(challengeSession.carouselMap, bounds, { padding: [50, 50], maxZoom: 15 });' in summary_js
    assert 'if (bounds.isValid() && !preserveView) {' in summary_js

    # 3. updateSummaryLive only re-renders carousel round if guesses changed, passing preserveView: true
    assert 'hasRoundGuessesChanged' in summary_js
    assert 'this.renderCarouselRound(data, activeRoundIdx, { preserveView: true });' in summary_js


def test_page_buttons_are_standard_links_and_not_toggles() -> None:
    """Verify home and challenges buttons act as normal links with hrefs, allowing open in new tab and not toggling."""
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    buttons_css = (STATIC_DIR / 'css' / 'components' / 'buttons.css').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')

    # 1. index.html uses <a> anchors with valid href targets
    assert re.search(r'<a\s+href="/"[^>]*id="home-nav-btn"', index_html) or re.search(
        r'<a\s+[^>]*id="home-nav-btn"[^>]*href="/"', index_html
    )
    assert re.search(r'<a\s+href="/challenges"[^>]*id="challenges-nav-btn"', index_html) or re.search(
        r'<a\s+[^>]*id="challenges-nav-btn"[^>]*href="/challenges"', index_html
    )

    # 2. They are no longer <button> elements
    assert '<button type="button" id="home-nav-btn"' not in index_html
    assert '<button type="button" id="challenges-nav-btn"' not in index_html

    # 3. buttons.css styles header-icon-btn anchors cleanly without text decoration
    assert 'text-decoration: none;' in buttons_css
    assert 'color: inherit;' in buttons_css

    # 4. app.js does not intercept with toggle logic or router.navigate
    assert 'current.type === RouteType.CHALLENGES' not in app_js
    assert 'bindClick(el.homeNavBtn' not in app_js
    assert 'bindClick(el.challengesNavBtn' not in app_js


def test_challenge_unshuffle_opponent_guesses_display() -> None:
    """Verify that challenge reveal groups round guesses by player and populates unshuffle_guesses."""
    reveal_js = (JS_DIR / 'modules' / 'challenge' / 'reveal.js').read_text(encoding='utf-8')
    shuffle_js = (JS_DIR / 'modules' / 'modes' / 'unshuffle.js').read_text(encoding='utf-8')

    # 1. reveal.js groups round_guesses by player and builds unshuffleGuesses for opponents
    assert 'const guessesByPlayer = new Map();' in reveal_js
    assert 'guessesByPlayer.set(guess.player_name, []);' in reveal_js
    assert 'const isUnshuffle =' in reveal_js
    assert 'unshuffle_guesses: unshuffleGuesses.length > 0 ? unshuffleGuesses : null' in reveal_js
    assert 'photo_id: g.asset_id' in reveal_js
    assert 'assigned_pin_id: g.assigned_pin_id || null' in reveal_js
    assert 'assigned_timeline_index:' in reveal_js

    # 2. unshuffle.js matches photo_id with robust string equality
    assert 'String(g.photo_id) === String(item.photo_id)' in shuffle_js


def test_challenge_pinpoint_opponent_guesses_display() -> None:
    """Verify that challenge reveal retains distance error, coordinates, and date guess for pinpoint opponents."""
    reveal_js = (JS_DIR / 'modules' / 'challenge' / 'reveal.js').read_text(encoding='utf-8')

    # 1. isUnshuffle must not misclassify pinpoint matches based on asset_id or assigned_pin_id
    assert 'Boolean(g.asset_id)' not in reveal_js
    assert 'g.assigned_pin_id !== undefined' not in reveal_js

    # 2. Pinpoint opponent result extracts distance_km, guessed coordinates, and dates
    assert 'distance_km: pp.distance_km,' in reveal_js
    assert 'guessed_latitude: pp.guessed_latitude,' in reveal_js
    assert 'guessed_longitude: pp.guessed_longitude,' in reveal_js
    assert 'guessed_year: pp.guessed_year,' in reveal_js
    assert 'guessed_month: pp.guessed_month,' in reveal_js
    assert 'date_diff_days: pp.date_diff_days,' in reveal_js
    assert 'answeredPlayers.size' in reveal_js


def test_player_name_cell_and_col_player_nowrap() -> None:
    """Verify that playerNameCell has player-cell class and col-player prevents multi-line wrapping."""
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')

    # playerNameCell assigns wrap.className = "player-cell"
    assert 'wrap.className = "player-cell";' in formatters_js

    # challenge.css .col-player has white-space: nowrap
    assert '.col-player {\n  font-weight: 600;\n  white-space: nowrap;\n}' in challenge_css


def test_format_month_error_derives_year_month_diff() -> None:
    """Verify that formatMonthError calculates year and month diffs when part breakdown is omitted."""
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')

    assert '(years === undefined || months === undefined) && p.guessed_year' in formatters_js
    assert 'Math.abs((p.guessed_year - actYear) * 12' in formatters_js
    assert 'if (p.date_diff_days >= 30)' in formatters_js


def test_summary_build_player_stats_supports_batch_modes_and_correct_flags() -> None:
    """Verify challenge summary delegates player stats to buildAwardStats, supporting batch correctness flags."""
    summary_js = (JS_DIR / 'modules' / 'challenge' / 'summary.js').read_text(encoding='utf-8')
    awards_js = (JS_DIR / 'modules' / 'summary' / 'awards.js').read_text(encoding='utf-8')

    assert 'return buildAwardStats(' in summary_js
    assert 'ash?.is_correct_location ||' in awards_js
    assert 'ash?.is_correct_date_order ||' in awards_js
    assert 'const playerRoundGuesses = new Map();' in awards_js
    assert 'allLocPerfect && allDatePerfect && (hasLoc || hasDate)' in awards_js


def test_challenge_title_auto_generation_truncation() -> None:
    """Verify that admin.js smart-truncates auto-generated challenge titles to prevent HTTP 422 errors."""
    admin_js = (JS_DIR / 'modules' / 'admin.js').read_text(encoding='utf-8')

    assert 'maxSummaryLen = 100 - suffix.length;' in admin_js
    assert 'cleanSummary.slice(0, Math.max(10, maxSummaryLen - 1)).trimEnd() + "…"' in admin_js
    assert 'if (title.length > 100)' in admin_js


def test_carousel_photo_img_fit_contain_no_scale_clipping() -> None:
    """Verify that carousel-photo-img uses object-fit: contain without hover scale clipping."""
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')

    assert 'width: auto;\n  height: auto;\n  max-width: 100%;\n  max-height: 100%;' in challenge_css
    assert '.carousel-photo-img:hover {\n  opacity: 0.95;\n}' in challenge_css
    assert '.carousel-photo-img:hover {\n  transform: scale(1.02);\n}' not in challenge_css


def test_challenge_carousel_round_date_comparison_table() -> None:
    """Verify that summary.js renders a structured comparison table instead of chips."""
    summary_js = (JS_DIR / 'modules' / 'challenge' / 'summary.js').read_text(encoding='utf-8')
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')

    # Verify table markup and sorting in summary.js
    assert 'table class="summary-table round-date-table"' in summary_js
    assert 'date-comp-truth' in summary_js
    assert 'formatMonthError(guessWithActual)' in summary_js
    assert 'formatPlayerCellHtml(g.player_name' in summary_js
    assert '(b.date_points || 0) - (a.date_points || 0)' in summary_js

    # Verify CSS rules exist for table and mobile responsiveness
    assert '.round-date-table {' in challenge_css
    assert '.date-comp-truth {' in challenge_css
    assert '.date-table-scroll {' in challenge_css
    assert '.round-date-table .player-name-text {' in challenge_css


def test_xss_escaping_and_dead_css_cleanup_regression() -> None:
    """Verify that escapeHtml is centralized and exported, formatPlayerCellHtml escapes player names,
    and obsolete challenge modal CSS is removed from modals.css.
    """
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')
    match_meta_js = (JS_DIR / 'modules' / 'components' / 'match_meta.js').read_text(encoding='utf-8')
    toast_js = (JS_DIR / 'modules' / 'components' / 'activity_toast.js').read_text(encoding='utf-8')
    challenges_js = read_challenges_page_js()
    modals_css = (STATIC_DIR / 'css' / 'components' / 'modals.css').read_text(encoding='utf-8')

    # 1. escapeHtml is exported from formatters.js and re-exported from match_meta.js
    assert 'export function escapeHtml(str)' in formatters_js
    assert 'import { escapeHtml } from "../formatters.js";' in match_meta_js
    assert 'export { escapeHtml };' in match_meta_js

    # 2. formatPlayerCellHtml escapes player name and initial
    assert 'escapeHtml(playerName)' in formatters_js
    assert 'escapeHtml(init)' in formatters_js

    # 3. activity_toast and challenges_js import and use escapeHtml
    assert 'escapeHtml' in toast_js
    assert 'escapeHtml' in challenges_js

    # 4. Dead challenge modal CSS is deleted
    assert '.active-challenge-card' not in modals_css
    assert '.active-challenges-list' not in modals_css
    assert '.challenge-status-badge' not in modals_css
    assert '.btn-deactivate-challenge:' not in modals_css


def test_focus_trap_and_dynamic_version_stamping_regression() -> None:
    """Verify that focus trap utility exists and is wired into modals, and static asset versions use template tokens."""
    focus_trap_js = (JS_DIR / 'modules' / 'components' / 'focus_trap.js').read_text(encoding='utf-8')
    admin_js = (JS_DIR / 'modules' / 'admin.js').read_text(encoding='utf-8')
    report_js = (JS_DIR / 'modules' / 'components' / 'report_modal.js').read_text(encoding='utf-8')
    sw_js = (STATIC_DIR / 'sw.js').read_text(encoding='utf-8')
    index_html = INDEX_HTML.read_text(encoding='utf-8')

    # 1. Focus trap exports and usage
    assert 'export function activateFocusTrap(' in focus_trap_js
    assert 'export function deactivateFocusTrap(' in focus_trap_js
    assert 'activateFocusTrap(_modalEl' in admin_js
    assert 'deactivateFocusTrap()' in admin_js
    assert 'activateFocusTrap(_modalEl' in report_js
    assert 'deactivateFocusTrap()' in report_js

    # 2. Dynamic version stamping in index.html
    assert 'href="/static/css/style.css?v={{APP_VERSION}}"' in index_html
    assert 'src="/static/js/app.js?v={{APP_VERSION}}"' in index_html

    # 3. Service Worker dynamic version template and ignoreSearch option
    assert "const CACHE_NAME = 'snapguess-v{{APP_VERSION}}';" in sw_js
    assert 'ignoreSearch: true' in sw_js


def test_html_data_i18n_elements_do_not_contain_child_elements() -> None:
    """Verify that elements with data-i18n in static/index.html do not have child element tags,
    except for sort-arrow spans which applyLanguage explicitly preserves.

    applyLanguage() sets element.textContent = translation, which wipes all child DOM nodes.
    If an element has child spans/icons (such as <span class="btn-icon">🎮</span>), data-i18n
    must be placed on the child text span, never on the parent container/button.
    """
    html_content = INDEX_HTML.read_text(encoding='utf-8')

    class I18nNestingValidator(HTMLParser):
        def __init__(self) -> None:
            super().__init__()
            self.stack: list[dict[str, object]] = []
            self.violations: list[dict[str, object]] = []

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            attr_dict = dict(attrs)
            child_entry = {'tag': tag, 'attrs': attr_dict}
            for ancestor in self.stack:
                ancestor['child_tags'].append(child_entry)
            self.stack.append(
                {
                    'tag': tag,
                    'attrs': attr_dict,
                    'child_tags': [],
                    'data_i18n': attr_dict.get('data-i18n'),
                }
            )

        def handle_endtag(self, tag: str) -> None:
            if self.stack:
                el_info = self.stack.pop()
                if el_info.get('data_i18n'):
                    # Allow sort-arrow since applyLanguage specifically preserves .sort-arrow
                    non_arrow_children = [
                        c
                        for c in el_info.get('child_tags', [])
                        if 'sort-arrow' not in c.get('attrs', {}).get('class', '')
                    ]
                    if non_arrow_children:
                        self.violations.append(el_info)

    validator = I18nNestingValidator()
    validator.feed(html_content)

    assert not validator.violations, (
        'Found elements with data-i18n that contain child element tags (which will be destroyed upon translation):\n'
        + '\n'.join(
            f"<{v['tag']} id='{v['attrs'].get('id')}' class='{v['attrs'].get('class')}' data-i18n='{v['data_i18n']}'>"
            for v in validator.violations
        )
    )


def test_i18n_dictionary_symmetry_and_html_keys() -> None:
    """Verify that frontend locale dictionaries (en_US.js, pt_BR.js) are strictly symmetric,
    and that all data-i18n keys referenced in static/index.html exist in both locales.
    """
    en_text = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_text = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')

    en_keys = set(re.findall(r'["\']([a-zA-Z0-9_.]+)["\']\s*:', en_text))
    pt_keys = set(re.findall(r'["\']([a-zA-Z0-9_.]+)["\']\s*:', pt_text))

    missing_in_pt = en_keys - pt_keys
    missing_in_en = pt_keys - en_keys
    assert not missing_in_pt, f'Keys defined in en_US.js but missing in pt_BR.js: {sorted(missing_in_pt)}'
    assert not missing_in_en, f'Keys defined in pt_BR.js but missing in en_US.js: {sorted(missing_in_en)}'

    # Check all data-i18n* keys in index.html exist in dictionary
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    referenced_keys = set(
        re.findall(
            r'data-i18n(?:-placeholder|-title|-aria-label)?=["\']([a-zA-Z0-9_.]+)["\']',
            index_html,
        )
    )

    missing_referenced = referenced_keys - en_keys
    assert not missing_referenced, f'Keys in static/index.html missing from locales: {sorted(missing_referenced)}'


def test_all_modals_have_localized_close_buttons() -> None:
    """Verify that modal dialog close buttons have data-i18n-title and data-i18n-aria-label attributes."""
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    close_buttons = re.findall(
        r'<button[^>]+class=["\'][^"\']*modal-close-btn[^"\']*["\'][^>]*>',
        index_html,
    )
    assert close_buttons, 'Expected modal close buttons in static/index.html'
    for btn in close_buttons:
        assert 'data-i18n-title="modal.close"' in btn, f'Modal close button missing data-i18n-title: {btn}'
        assert 'data-i18n-aria-label="modal.close"' in btn, f'Modal close button missing data-i18n-aria-label: {btn}'


def test_dynamic_language_refresh_wiring() -> None:
    """Verify that dynamic language refresh hooks are properly wired across components and controllers."""
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    multi_select_js = (JS_DIR / 'modules' / 'components' / 'multi_select.js').read_text(encoding='utf-8')
    range_slider_js = (JS_DIR / 'modules' / 'components' / 'range_slider.js').read_text(encoding='utf-8')
    setup_filters_js = (JS_DIR / 'modules' / 'setup_filters.js').read_text(encoding='utf-8')
    game_js = (JS_DIR / 'modules' / 'screens' / 'game.js').read_text(encoding='utf-8')
    reveal_js = (JS_DIR / 'modules' / 'screens' / 'reveal.js').read_text(encoding='utf-8')
    timer_js = (JS_DIR / 'modules' / 'timer.js').read_text(encoding='utf-8')
    unshuffle_js = (JS_DIR / 'modules' / 'modes' / 'unshuffle.js').read_text(encoding='utf-8')

    # 1. MultiSelect has updateLanguage method that updates placeholder & clear buttons
    assert 'updateLanguage()' in multi_select_js
    assert 'this.searchInputEl.placeholder = t(this.searchPlaceholderKey);' in multi_select_js

    # 2. DateRangeSlider re-formats boundMinEl and boundMaxEl in updateVisuals
    assert 'this.boundMinEl.textContent = this._formatMonth(this.allMonths[0]);' in range_slider_js
    assert (
        'this.boundMaxEl.textContent = this._formatMonth(this.allMonths[this.allMonths.length - 1]);'
    ) in range_slider_js

    # 3. setup_filters refreshFilterComponentsLanguage calls updateLanguage on multi-selects and renderLeaderboard
    assert 'libraryMultiSelect.updateLanguage()' in setup_filters_js
    assert 'renderLeaderboard()' in setup_filters_js
    assert 'activeMode.renderSettings(container)' in setup_filters_js

    # 4. Unshuffle mode implements refreshQuestionLanguage and localizes up/down buttons
    assert 'refreshQuestionLanguage(questionData)' in unshuffle_js
    assert 'upBtn.title = t("game.move_up");' in unshuffle_js
    assert 'downBtn.title = t("game.move_down");' in unshuffle_js

    # 5. Timer exports refreshTimerLanguage
    assert 'export function refreshTimerLanguage()' in timer_js

    # 6. Screens export refresh handlers
    assert 'export function refreshGameLanguage()' in game_js
    assert 'export function refreshRevealLanguage()' in reveal_js

    # 7. app.js refreshActiveScreenLanguage wires all components
    assert 'updateAudioUi();' in app_js
    assert 'renderSyncStatus(getLastSyncStatus());' in app_js
    assert 'renderLeaderboard();' in app_js
    assert 'refreshRoundMeta();' in app_js
    assert 'refreshMapsLanguage();' in app_js
    assert 'refreshTimerLanguage();' in app_js
    assert 'refreshGameLanguage();' in app_js
    assert 'refreshRevealLanguage();' in app_js
    assert 'renderPolaroidGallery(state.roundHistory);' in app_js


def test_all_missing_components_have_dynamic_language_support():
    """Verify all 9 components identified by user have dynamic language conversion wired:
    reveal-actual, pinpoint-actual, round-meta, reveal-table, leaflet-control-layers-list,
    timeout-notice, shuffle-help-btn, shuffle-card-meta, shuffle-reveal-table, timer-head.
    """
    html = (STATIC_DIR / 'index.html').read_text(encoding='utf-8')
    i18n_js = (JS_DIR / 'modules' / 'i18n.js').read_text(encoding='utf-8')
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')
    maps_js = (JS_DIR / 'modules' / 'maps.js').read_text(encoding='utf-8')
    timer_js = (JS_DIR / 'modules' / 'timer.js').read_text(encoding='utf-8')
    pinpoint_js = (JS_DIR / 'modules' / 'modes' / 'pinpoint.js').read_text(encoding='utf-8')
    shuffle_js = (JS_DIR / 'modules' / 'modes' / 'unshuffle.js').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')

    # 1. applyLanguage supports data-i18n-args
    assert 'element.dataset.i18nArgs' in i18n_js

    # 2. round-meta & shuffle-help-btn: renderRoundMeta tags data-i18n and exports refreshRoundMeta
    assert 'container._lastMetaOptions = options;' in formatters_js
    assert 'roundText.setAttribute("data-i18n", "game.round_label");' in formatters_js
    assert 'roundText.dataset.i18nArgs' in formatters_js
    assert 'helpBtn.setAttribute("data-i18n", "game.help_btn");' in formatters_js
    assert 'export function refreshRoundMeta' in formatters_js
    assert 'refreshRoundMeta()' in app_js

    # 3. timer-head & timeout-notice: index.html has data-i18n and timer.js synchronizes fullscreen timers
    assert 'data-i18n="game.timer_time_left"' in html
    assert 'data-i18n="game.timer_time_up_notice"' in html
    assert 'export function refreshMapsLanguage()' in maps_js
    assert 'export function refreshTimerLanguage()' in timer_js
    assert 'refreshMapsLanguage()' in app_js
    assert 'refreshTimerLanguage()' in app_js

    # 4. leaflet-control-layers-list: maps.js registers layer switcher dynamic update
    assert 'data-i18n", "map.layer_streets"' in maps_js
    assert 'data-i18n", "map.layer_hybrid"' in maps_js
    assert 'export function refreshMapsLanguage()' in maps_js

    # 5. reveal-actual & pinpoint-actual: chips render icon and value without labels
    assert 'dateChip.append(dateIcon, valSpan)' in pinpoint_js
    assert 'locChip.append(locIcon, valSpan)' in pinpoint_js
    assert 'reveal-chip-label' not in pinpoint_js

    reveal_table_js = (JS_DIR / 'modules' / 'components' / 'reveal_table.js').read_text(encoding='utf-8')

    # 6. reveal-table: reveal_table.js tags table headers with data-i18n
    assert 'data-i18n", "reveal.col_player"' in reveal_table_js
    assert 'data-i18n", col.key' in reveal_table_js

    # 7. shuffle-reveal-table & shuffle-card-meta: unshuffle.js tags table headers & card actions
    assert 'reportPhotoBtn.setAttribute("data-i18n-title", "report.btn_label");' in shuffle_js
    assert 'reportPhotoBtn.setAttribute("data-i18n-aria-label", "report.btn_label");' in shuffle_js
    assert 'refreshQuestionLanguage(questionData)' in shuffle_js
    assert 'refreshQuestionLanguage(questionData)' in pinpoint_js


def test_pinpoint_help_modal_architecture():
    """Verify Pinpoint help modal markup, state getters, mode logic, and styling integration."""
    html = (STATIC_DIR / 'index.html').read_text(encoding='utf-8')
    state_js = (JS_DIR / 'modules' / 'state.js').read_text(encoding='utf-8')
    pinpoint_js = (JS_DIR / 'modules' / 'modes' / 'pinpoint.js').read_text(encoding='utf-8')
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')
    modals_css = (STATIC_DIR / 'css' / 'components' / 'modals.css').read_text(encoding='utf-8')
    en_us_js = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_br_js = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')

    # 1. Markup verification
    assert 'id="pinpoint-help-modal"' in html
    assert 'id="pinpoint-help-title"' in html
    assert 'id="pinpoint-help-close-btn"' in html
    assert 'class="modal-card mode-help-card pinpoint-help-card"' in html
    assert 'class="modal-body mode-help-body pinpoint-help-body"' in html
    assert 'data-i18n="game.pinpoint_help_title"' in html

    # 2. State getters
    assert 'get pinpointHelpModal()' in state_js
    assert 'get pinpointHelpCloseBtn()' in state_js

    # 3. Strategy method implementations
    assert 'openPinpointHelpModal(questionData)' in pinpoint_js
    assert 'openHelp(questionData)' in pinpoint_js
    assert 'refreshHelpModal(questionData)' in pinpoint_js
    assert 'game.pinpoint_help_location_title' in pinpoint_js
    assert 'game.pinpoint_help_date_title' in pinpoint_js
    assert 'game.pinpoint_help_photo_title' in pinpoint_js

    # 4. Formatters button & icon modernization
    assert 'round-meta-help-btn mode-help-btn shuffle-help-btn' in formatters_js
    assert 'meta-pill-icon' in formatters_js

    # 5. Shared modal styling
    assert '.round-meta .round-meta-help-btn' in modals_css
    assert '.mode-help-card' in modals_css
    assert '.pinpoint-help-card' in modals_css

    # 6. Locale keys coverage
    for key in [
        'game.pinpoint_help_title',
        'game.pinpoint_help_location_title',
        'game.pinpoint_help_location_item1',
        'game.pinpoint_help_location_item2',
        'game.pinpoint_help_location_item3',
        'game.pinpoint_help_date_title',
        'game.pinpoint_help_date_item1',
        'game.pinpoint_help_date_item2',
        'game.pinpoint_help_date_item3',
        'game.pinpoint_help_photo_title',
        'game.pinpoint_help_photo_item1',
    ]:
        assert f'"{key}"' in en_us_js, f'Missing {key} in en_US.js'
        assert f'"{key}"' in pt_br_js, f'Missing {key} in pt_BR.js'


def test_multi_select_mode_btn_two_lines_wrap() -> None:
    """Verify that multi-select mode buttons wrap text in mode-text-wrap and have distinct icons."""
    common_js = (JS_DIR / 'modules' / 'modes' / 'common.js').read_text(encoding='utf-8')
    cards_css = (STATIC_DIR / 'css' / 'components' / 'cards.css').read_text(encoding='utf-8')
    index_html = INDEX_HTML.read_text(encoding='utf-8')

    # 1. index.html uses 🎯 for Pinpoint mode
    assert '🎯' in index_html
    assert '🔀' in index_html

    # 2. common.js creates and attaches mode-icon-wrap and mode-text-wrap to both location and date cards
    assert 'locIcon.textContent = "🗺️"' in common_js
    assert 'locTextWrap.className = "mode-text-wrap"' in common_js
    assert 'locTextWrap.append(locTitle, locDesc)' in common_js
    assert 'locCard.append(locCheckbox, locIcon, locTextWrap)' in common_js

    assert 'dateIcon.textContent = "📅"' in common_js
    assert 'dateTextWrap.className = "mode-text-wrap"' in common_js
    assert 'dateTextWrap.append(dateTitle, dateDesc)' in common_js
    assert 'dateCard.append(dateCheckbox, dateIcon, dateTextWrap)' in common_js

    # 3. cards.css defines column layout for mode-text-wrap and fallback for multi-select
    assert '.mode-text-wrap {' in cards_css
    assert 'flex-direction: column;' in cards_css
    assert '.mode-btn.multi-select:not(:has(.mode-text-wrap))' in cards_css


def test_local_game_round_review_no_player_pill() -> None:
    """Verify that during round review in local games, activePlayer is null and player pill is omitted."""
    pinpoint_js = (JS_DIR / 'modules' / 'modes' / 'pinpoint.js').read_text(encoding='utf-8')
    shuffle_js = (JS_DIR / 'modules' / 'modes' / 'unshuffle.js').read_text(encoding='utf-8')

    expected_pattern = (
        'const activePlayer = challenge && challenge.isActive() ? challenge.challengeSession?.sessionPlayerName : null;'
    )
    assert expected_pattern in pinpoint_js
    assert expected_pattern in shuffle_js


def test_filters_accordion_header_full_clickability() -> None:
    """Verify that the entire filters-accordion-header is clickable to toggle open/close,
    has cursor: pointer styling, and excludes sync-library-btn clicks.
    """
    setup_filters_js = (JS_DIR / 'modules' / 'setup_filters.js').read_text(encoding='utf-8')
    filters_css = (STATIC_DIR / 'css' / 'components' / 'filters.css').read_text(encoding='utf-8')

    # 1. Event listener is attached to headerEl rather than only toggleBtn
    assert 'headerEl.addEventListener("click", (e) => {' in setup_filters_js
    assert 'e.target.closest("#sync-library-btn")' in setup_filters_js

    # 2. CSS sets cursor: pointer on .filters-accordion-header
    assert '.filters-accordion-header {' in filters_css
    header_block = filters_css.split('.filters-accordion-header {')[1].split('}')[0]
    assert 'cursor: pointer;' in header_block


def test_preflight_count_updates_with_guess_mode() -> None:
    """Verify that setup_filters.js and modes/common.js listen to guess mode changes and update preflight counts."""
    setup_filters_js = (JS_DIR / 'modules' / 'setup_filters.js').read_text(encoding='utf-8')
    modes_common_js = (JS_DIR / 'modules' / 'modes' / 'common.js').read_text(encoding='utf-8')

    # 1. modes/common.js dispatches change / guess-mode-change on toggleCard
    assert 'checkbox.dispatchEvent(new Event("change", { bubbles: true }));' in modes_common_js
    assert 'containerEl.dispatchEvent(' in modes_common_js
    assert 'guess-mode-change' in modes_common_js

    # 2. setup_filters.js defines onGuessModeChanged
    assert 'export function onGuessModeChanged()' in setup_filters_js
    assert 'updatePreflightCount(_lastPreflightData);' in setup_filters_js
    assert 'triggerPreflightDebounced();' in setup_filters_js

    # 3. game-settings-container listens for change / guess-mode-change
    assert 'container.addEventListener("change"' in setup_filters_js
    assert 'container.addEventListener("guess-mode-change"' in setup_filters_js

    # 4. updatePreflightCount handles both_count and guess mode
    assert 'const bothCount = preflight.both_count;' in setup_filters_js
    assert 'setup.preflight_count_both' in setup_filters_js
    assert 'setup.preflight_count_gps' in setup_filters_js
    assert 'setup.preflight_count_date' in setup_filters_js


def test_player_autocomplete_extension_and_mobile() -> None:
    """Verify that player autocomplete dropdown extends beyond the input container,
    does not get clipped by modal pane or footer, and supports mobile viewports with
    upward flipping and touch interactions.
    """
    autocomplete_js = (JS_DIR / 'modules' / 'components' / 'player_autocomplete.js').read_text(encoding='utf-8')
    player_input_css = (STATIC_DIR / 'css' / 'components' / 'player_input.css').read_text(encoding='utf-8')
    modals_css = (STATIC_DIR / 'css' / 'components' / 'modals.css').read_text(encoding='utf-8')

    # 1. Dropdown is anchored to closest .player-input-container if present
    assert "this.inputEl.closest('.player-input-container')" in autocomplete_js
    assert 'this.anchorEl.appendChild(this.dropdownEl)' in autocomplete_js

    # 2. Dynamic upward flipping for mobile / tight viewports
    assert '_updatePosition()' in autocomplete_js
    assert 'open-upwards' in autocomplete_js
    assert '.player-autocomplete-dropdown.open-upwards' in player_input_css

    # 3. Pointer and touch handling to avoid mobile blur issues and click fall-through
    assert "el.addEventListener('pointerdown'" in autocomplete_js
    assert "el.addEventListener('click'" in autocomplete_js
    assert "this.dropdownEl.addEventListener('pointerdown'" in autocomplete_js

    # 4. CSS styling: full width, high z-index, and mobile touch targets
    assert 'z-index: 2500;' in player_input_css
    assert 'width: 100%;' in player_input_css
    assert 'min-height: 48px;' in player_input_css

    # 5. Modal & Card styling: overflow visible so dropdown floats over pane, modal footer, and challenge card
    cards_css = (STATIC_DIR / 'css' / 'components' / 'cards.css').read_text(encoding='utf-8')
    assert 'overflow: visible;' in modals_css
    assert '#pane-local-game {' in modals_css
    assert '#pane-challenge-game {' in modals_css
    assert 'z-index: 20;' in modals_css
    assert '#challenge-card {\n  overflow: visible;\n}' in cards_css


def test_modal_backdrop_drag_selection_no_close() -> None:
    """Verify that all modals only close on backdrop clicks if pointerdown started outside on the backdrop,
    preventing accidental modal dismissal when text selection drags and releases outside.
    """
    admin_js = (JS_DIR / 'modules' / 'admin.js').read_text(encoding='utf-8')
    report_js = (JS_DIR / 'modules' / 'components' / 'report_modal.js').read_text(encoding='utf-8')
    shuffle_js = (JS_DIR / 'modules' / 'modes' / 'unshuffle.js').read_text(encoding='utf-8')
    pinpoint_js = (JS_DIR / 'modules' / 'modes' / 'pinpoint.js').read_text(encoding='utf-8')

    # Prepare game modal
    assert '_isBackdropPress' in admin_js
    assert '_modalEl.addEventListener("pointerdown"' in admin_js

    # Report modal
    assert '_isBackdropPress' in report_js
    assert '_modalEl.addEventListener("pointerdown"' in report_js

    # Unshuffle help modal
    assert 'isBackdropPress' in shuffle_js
    assert 'modal.addEventListener("pointerdown"' in shuffle_js

    # Pinpoint help modal
    assert 'isBackdropPress' in pinpoint_js
    assert 'modal.addEventListener("pointerdown"' in pinpoint_js


def test_all_dropdowns_and_menus_pointer_click_isolation() -> None:
    """Verify that all floating dropdowns, autocompletes, and menu popovers across
    the entire application operate strictly on click events and do not prematurely
    destroy or close DOM elements on pointerdown/mousedown, preventing click fall-through.
    """
    autocomplete_js = (JS_DIR / 'modules' / 'components' / 'player_autocomplete.js').read_text(encoding='utf-8')
    multi_select_js = (JS_DIR / 'modules' / 'components' / 'multi_select.js').read_text(encoding='utf-8')
    settings_menu_js = (JS_DIR / 'modules' / 'components' / 'settings_menu.js').read_text(encoding='utf-8')

    # 1. PlayerAutocomplete: blur prevented on pointerdown/mousedown, selection strictly on click with stopPropagation
    assert "el.addEventListener('pointerdown'" in autocomplete_js
    assert "el.addEventListener('mousedown'" in autocomplete_js
    assert "el.addEventListener('click'" in autocomplete_js
    assert 'this._selectIndex(idx)' in autocomplete_js
    assert "el.addEventListener('pointerdown', handleSelect)" not in autocomplete_js

    # 2. MultiSelect: options and trigger interact strictly on click, no pointerdown premature close
    assert 'pointerdown' not in multi_select_js
    assert 'optEl.addEventListener("click"' in multi_select_js
    assert 'document.addEventListener("click", this._boundOnDocClick)' in multi_select_js

    # 3. SettingsMenu: gear dropdown toggles and closes strictly on click
    assert 'pointerdown' not in settings_menu_js
    assert 'toggleBtn.addEventListener("click", toggleMenu)' in settings_menu_js
    assert 'document.addEventListener("click"' in settings_menu_js


def test_gameplay_auto_scroll_to_game_card() -> None:
    """Verify that during active games, the interface scrolls automatically to #game-card,
    hiding the top app-header to maximize screen estate for gameplay.
    """
    common_js = (JS_DIR / 'modules' / 'screens' / 'common.js').read_text(encoding='utf-8')
    game_js = (JS_DIR / 'modules' / 'screens' / 'game.js').read_text(encoding='utf-8')
    challenge_game_js = (JS_DIR / 'modules' / 'challenge' / 'game.js').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    layout_css = (STATIC_DIR / 'css' / 'base' / 'layout.css').read_text(encoding='utf-8')

    # 1. common.js exports scrollToGameCard helper
    assert 'export function scrollToGameCard(' in common_js
    assert 'scrollIntoView' in common_js
    assert 'block: "start"' in common_js

    # 2. game.js calls scrollToGameCard instead of window.scrollTo(top: 0)
    assert 'import { scrollToGameCard } from "./common.js";' in game_js
    assert 'scrollToGameCard("smooth");' in game_js

    # 3. challenge/game.js calls scrollToGameCard instead of window.scrollTo(top: 0)
    assert 'scrollToGameCard' in challenge_game_js

    # 4. app.js calls scrollToGameCard in readyBtn and routeToActiveGame
    assert 'scrollToGameCard' in app_js

    # 5. layout.css specifies scroll-margin-top on #game-card for clean viewport alignment
    assert '#game-card {\n  scroll-margin-top: env(safe-area-inset-top, 0px);\n}' in layout_css


def test_match_replays_catalog_player_chips_and_styling() -> None:
    """Verify that match replay catalog items correctly extract player names (from strings or objects),
    determine winners from m.winners, and have complete CSS styling for chips and avatars.
    """
    replay_js = (JS_DIR / 'modules' / 'screens' / 'replay.js').read_text(encoding='utf-8')
    en_locale = (STATIC_DIR / 'js' / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_locale = (STATIC_DIR / 'js' / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')

    # 1. Player name extraction handles both strings and objects
    assert 'typeof a === "string"' in replay_js or 'typeof p === "string"' in replay_js
    assert 'playerInitial(playerName)' in replay_js
    assert 'winners.includes(playerName)' in replay_js

    # 2. Chips and avatar classes are rendered
    assert 'class="replay-player-chip' in replay_js
    assert 'class="replay-player-avatar' in replay_js
    assert 'class="replay-player-name"' in replay_js
    assert 'class="replay-winner-crown"' in replay_js

    # 3. CSS rules exist in replay.css
    replay_css = (STATIC_DIR / 'css' / 'components' / 'replay.css').read_text(encoding='utf-8')
    assert '.replay-catalog-item {' in replay_css
    assert '.replay-item-header {' in replay_css
    assert '.replay-item-body {' in replay_css
    assert '.replay-player-chip {' in replay_css
    assert '.replay-player-chip.is-winner {' not in replay_css
    assert '.replay-player-avatar {' in replay_css
    assert '.replay-player-name {' in replay_css
    assert '.replay-winner-crown {' in replay_css
    assert '.replay-item-footer {' in replay_css

    # 4. Locale strings exist
    assert '"replay.winner"' in en_locale
    assert '"replay.winner"' in pt_locale

    # 5. Challenge chip formatting in replay and catalog
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')

    assert 'badge-type-challenge' in replay_js
    assert '.badge-type.badge-type-challenge' in replay_css
    assert '.replay-item-badges .badge-tag.badge-type-challenge' in replay_css
    assert 'text-transform: none;' in replay_css
    assert 'border-radius: 6px;' in replay_css

    # challenge.css scopes .badge-challenge and does not have an unscoped bare `.badge-challenge {`
    assert not re.search(r'^\.badge-challenge\s*\{', challenge_css, re.MULTILINE)


def test_player_stats_translations_and_tier_rendering_parity() -> None:
    """Verify that all translation keys used in stats.js exist in both English and Portuguese
    locales, that Accuracy Tier rendering uses tier_key (preventing stats.tier_undefined),
    and that singular/plural round counters exist and are correctly used.
    """
    stats_js = (JS_DIR / 'modules' / 'screens' / 'stats.js').read_text(encoding='utf-8')
    locales_dir = Path(__file__).resolve().parents[2] / 'locales'
    en_json = json.loads((locales_dir / 'en-US.json').read_text(encoding='utf-8'))
    pt_json = json.loads((locales_dir / 'pt-BR.json').read_text(encoding='utf-8'))

    # 1. Tier key extraction must not produce 'tier_undefined'
    assert 'tier.tier_key' in stats_js
    assert 'stats.tier_${tierKey}' in stats_js
    for tier in ['stats.tier_top', 'stats.tier_great', 'stats.tier_moderate', 'stats.tier_low']:
        assert tier in en_json, f'Missing {tier} in en-US.json'
        assert tier in pt_json, f'Missing {tier} in pt-BR.json'

    # 2. Singular / plural counters exist and are used
    assert 'stats.round_single' in en_json and 'stats.round_single' in pt_json
    assert 'stats.rounds_plural' in en_json and 'stats.rounds_plural' in pt_json
    assert 't("stats.round_single"' in stats_js
    assert 't("stats.rounds_plural"' in stats_js

    # 3. KPI and profile metrics exist in locales
    for key in [
        'stats.matches_played_count',
        'stats.wins_count',
        'stats.podium_rate',
        'stats.best_match',
        'stats.perfect_guesses',
        'stats.last_played',
        'stats.speed_and_timing',
        'stats.best_date_diff',
        'stats.days_plural',
    ]:
        assert key in en_json, f'Missing {key} in en-US.json'
        assert key in pt_json, f'Missing {key} in pt-BR.json'


def test_tables_mobile_optimization_and_replay_icon_unification() -> None:
    """Verify table mobile optimizations across homepage leaderboard, recent matches, and standings:
    - Replay buttons in table rows use icon-only (🎬) with proper titles/aria-labels.
    - Playmode labels are omitted on mobile in the homepage leaderboard.
    - Recent matches table wraps in .table-scroll and fits mobile viewports without overflowing.
    - Standings tables define mobile responsive rules.
    - Dark mode styling maintains high contrast on table surfaces and text.
    """
    leaderboard_js = (JS_DIR / 'modules' / 'leaderboard.js').read_text(encoding='utf-8')
    leaderboard_css = (STATIC_DIR / 'css' / 'components' / 'leaderboard.css').read_text(encoding='utf-8')
    stats_js = (JS_DIR / 'modules' / 'screens' / 'stats.js').read_text(encoding='utf-8')
    stats_css = (STATIC_DIR / 'css' / 'components' / 'stats.css').read_text(encoding='utf-8')
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')

    # 1. Homepage leaderboard replay button: icon-only markup with aria-label
    assert 'replayBtn.innerHTML = `<span class="replay-icon" aria-hidden="true">🎬</span>`;' in leaderboard_js
    assert 'replayBtn.setAttribute("aria-label", replayTitle);' in leaderboard_js

    # 2. Homepage leaderboard mobile styles: omit playmode-label, tighten mode/replay columns, enlarge player col
    assert '.playmode-badge .playmode-label' in leaderboard_css
    assert 'display: none !important;' in leaderboard_css
    assert '#leaderboard-table th[data-sort="play_mode"]' in leaderboard_css
    assert '#leaderboard-table th[data-sort="player_name"]' in leaderboard_css
    assert '.leaderboard-player-link' in leaderboard_css

    # 3. Stats page recent matches table: icon-only button and standard Replay column header
    assert 'title="${t("replay.watch_replay")}"' in stats_js
    assert 'aria-label="${t("replay.watch_replay")}"' in stats_js
    assert '<span class="replay-icon" aria-hidden="true">🎬</span>' in stats_js
    assert 'data-i18n="leaderboard.col_replay"' in stats_js
    assert '<div class="table-scroll">' in stats_js

    # 4. Stats CSS: responsive rules for recent-matches-table and compact replay-action-btn
    assert '.recent-matches-table .col-mode .mode-label' in stats_css
    assert '.recent-matches-table th.col-replay' in stats_css
    assert '.recent-matches-table th.col-replay::after' in stats_css
    assert '.replay-action-btn' in stats_css
    assert '[data-theme="dark"] .recent-matches-table td' in stats_css

    # 5. Challenges hub standings table has mobile responsive rules
    assert '.standings-table th' in challenge_css
    assert '.standings-table .col-score .max-score' in challenge_css


def test_replay_screen_header_and_title_rendering() -> None:
    """Verify that the replay screen header omits redundant round count from subtitle and
    omits replay-badge-row, and renders challenge title and creator for challenge replays.
    """
    index_html = (STATIC_DIR / 'index.html').read_text(encoding='utf-8')
    summary_js = (JS_DIR / 'modules' / 'screens' / 'summary.js').read_text(encoding='utf-8')
    replay_js = (JS_DIR / 'modules' / 'screens' / 'replay.js').read_text(encoding='utf-8')
    replay_css = (STATIC_DIR / 'css' / 'components' / 'replay.css').read_text(encoding='utf-8')

    # 1. HTML omits replay-badge-row and retains replay-main-heading + replay-match-title
    assert '<div class="replay-badge-row">' not in index_html
    assert 'id="replay-mode-badge"' not in index_html
    assert 'id="replay-type-badge"' not in index_html
    assert '<h2 class="replay-main-heading">' in index_html
    assert '<p id="replay-match-title" class="replay-match-meta"></p>' in index_html

    # 2. summary.js implements renderReplayTitleHeader and handles challenge vs local matches, with replay.js re-export
    assert 'function renderReplayTitleHeader(' in summary_js
    assert 'const isChallenge =' in summary_js
    assert 'replay-challenge-title' in summary_js
    assert 'replay-challenge-host' in summary_js
    assert 'stats.rounds_count' not in summary_js  # Round count removed from replay subtitle
    assert 'renderReplayTitleHeader' in replay_js

    # 3. replay.css defines replay-match-meta layout and clean dark mode
    assert '.replay-match-meta {' in replay_css
    assert '.replay-challenge-title' in replay_css
    assert '.replay-challenge-host' in replay_css
    assert '.meta-separator' in replay_css
    assert '.replay-badge-row' not in replay_css


def test_sync_button_cooldown_frontend_integration() -> None:
    """Verify that sync.js and filters.css implement button cooldown states, ticker, and tooltips."""
    sync_js = (JS_DIR / 'modules' / 'sync.js').read_text(encoding='utf-8')
    filters_css = (STATIC_DIR / 'css' / 'components' / 'filters.css').read_text(encoding='utf-8')

    # 1. sync.js defines cooldown ticker and updates button state
    assert 'startCooldownTicker' in sync_js
    assert 'clearCooldownTimer' in sync_js
    assert '.classList.toggle("cooldown"' in sync_js
    assert 'setup.sync_cooldown_active' in sync_js
    assert 'setup.sync_cooldown_toast' in sync_js

    # 2. filters.css defines .sync-library-btn.cooldown
    assert '.sync-library-btn.cooldown {' in filters_css
    cooldown_block = filters_css.split('.sync-library-btn.cooldown {')[1].split('}')[0]
    assert 'cursor: not-allowed;' in cooldown_block


def test_strict_4_locale_file_parity() -> None:
    """Verify strict 4-file parity mandate: locales/en-US.json, locales/pt-BR.json,
    static/js/modules/locales/en_US.js, and static/js/modules/locales/pt_BR.js
    must maintain 100% identical top-level key counts and keys.
    """
    root_dir = STATIC_DIR.parent
    en_json_path = root_dir / 'locales' / 'en-US.json'
    pt_json_path = root_dir / 'locales' / 'pt-BR.json'
    en_js_path = JS_DIR / 'modules' / 'locales' / 'en_US.js'
    pt_js_path = JS_DIR / 'modules' / 'locales' / 'pt_BR.js'

    en_data = json.loads(en_json_path.read_text(encoding='utf-8'))
    pt_data = json.loads(pt_json_path.read_text(encoding='utf-8'))

    def parse_js_keys(path: Path) -> list[str]:
        lines = path.read_text(encoding='utf-8').splitlines()
        keys = []
        for line in lines:
            m = re.match(r'^  "([^"]+)"\s*:', line)
            if m:
                keys.append(m.group(1))
        return keys

    en_js_keys = parse_js_keys(en_js_path)
    pt_js_keys = parse_js_keys(pt_js_path)

    en_keys = set(en_data.keys())
    pt_keys = set(pt_data.keys())
    en_js_keys_set = set(en_js_keys)
    pt_js_keys_set = set(pt_js_keys)

    assert len(en_data) == len(pt_data) == len(en_js_keys) == len(pt_js_keys), (
        f'Mismatch in key counts: en-US.json={len(en_data)}, pt-BR.json={len(pt_data)}, '
        f'en_US.js={len(en_js_keys)}, pt_BR.js={len(pt_js_keys)}'
    )
    assert en_keys == pt_keys, f'Difference between en-US and pt-BR: {en_keys ^ pt_keys}'
    assert en_keys == en_js_keys_set, f'Difference between en-US.json and en_US.js: {en_keys ^ en_js_keys_set}'
    assert en_keys == pt_js_keys_set, f'Difference between en-US.json and pt_BR.js: {en_keys ^ pt_js_keys_set}'


def test_standardized_chip_and_tag_styling_parity() -> None:
    """Verify that chips and tags follow the standardized design system:
    1. Universal .badge-tag has 6px border radius, title case, no drop shadow.
    2. Challenge tags use matching vibrant purple (#7048e8 / rgba(112, 72, 232, 0.12)) across all screens.
    3. summary.css does NOT override badge-tag with 999px pills or conflicting orange.
    4. leaderboard.css .playmode-badge follows 6px border-radius and consistent challenge/local palette.
    5. summary.js, replay.js, and index.html utilize standardized badge classes.
    """
    replay_css = (STATIC_DIR / 'css' / 'components' / 'replay.css').read_text(encoding='utf-8')
    summary_css = (STATIC_DIR / 'css' / 'components' / 'summary.css').read_text(encoding='utf-8')
    leaderboard_css = (STATIC_DIR / 'css' / 'components' / 'leaderboard.css').read_text(encoding='utf-8')
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')
    summary_js = (JS_DIR / 'modules' / 'screens' / 'summary.js').read_text(encoding='utf-8')
    replay_js = (JS_DIR / 'modules' / 'screens' / 'replay.js').read_text(encoding='utf-8')
    index_html = (STATIC_DIR / 'index.html').read_text(encoding='utf-8')

    # 1. Base .badge-tag rules
    assert '.badge-tag' in replay_css
    assert 'border-radius: 6px;' in replay_css
    assert 'text-transform: none;' in replay_css
    assert 'box-shadow: none;' in replay_css

    # 2. Challenge color parity (#7048e8) across replay and challenge stylesheets
    assert '#7048e8' in replay_css
    assert 'rgba(112, 72, 232, 0.12)' in replay_css
    assert '#7048e8' in challenge_css
    assert 'rgba(112, 72, 232, 0.12)' in challenge_css

    # 3. No conflicting 999px or orange overrides on badge-tag in summary.css
    assert '.badge-tag.badge-type.badge-type-challenge' not in summary_css
    assert '.summary-header-badge-row .badge-tag.badge-type' not in summary_css

    # 4. leaderboard.css playmode badge standardized
    assert '.playmode-badge.mode-challenge' in leaderboard_css
    assert '#7048e8' in leaderboard_css
    assert '.playmode-badge.mode-local' in leaderboard_css

    # 5. JS and HTML class consistency
    assert 'badge-type-challenge' in summary_js
    assert 'badge-type-local' in summary_js
    assert 'badge-type-challenge' in replay_js
    assert 'badge-type-local' in replay_js
    assert 'id="summary-game-mode-badge" class="badge-tag badge-type badge-type-local"' in index_html


def test_match_meta_unique_emojis_and_mobile_responsive_labels() -> None:
    """Verify that match meta items have unique field emojis (no collision between MODE and GUESS),
    and match-meta-item-label is hidden on mobile screens across all stylesheets.
    """
    match_meta_js = (JS_DIR / 'modules' / 'components' / 'match_meta.js').read_text(encoding='utf-8')
    css_dir = STATIC_DIR / 'css'
    leaderboard_css = (css_dir / 'components' / 'leaderboard.css').read_text(encoding='utf-8')
    challenge_css = (css_dir / 'components' / 'challenge.css').read_text(encoding='utf-8')
    filters_css = (css_dir / 'components' / 'filters.css').read_text(encoding='utf-8')

    # 1. Targets (Guess) field has its own unique emojis, no longer hardcoded to 🎯
    assert 'targetsIcon = "🧭"' in match_meta_js
    assert 'targetsIcon = "📍"' in match_meta_js
    assert 'targetsIcon = "📅"' in match_meta_js
    assert 'type: "targets",\n      icon: targetsIcon,' in match_meta_js

    # 2. Mode emojis remain 🎯 for Pinpoint and 🔀 for Unshuffle
    assert 'modeEmoji = isShuffle ? "🔀" : "🎯"' in match_meta_js

    # 3. Mobile responsiveness hides match-meta-item-label across all relevant stylesheets
    assert '.match-meta-item-label {\n    display: none !important;\n  }' in leaderboard_css
    assert '.match-meta-item-label {\n    display: none !important;\n  }' in challenge_css
    assert (
        '@media (max-width: 640px) {\n'
        '  .filters-accordion-meta .match-meta-item-label {\n'
        '    display: none !important;\n'
        '  }\n'
        '}'
    ) in filters_css

    # 4. Dark mode styles for match meta items exist
    assert '[data-theme="dark"] .match-meta-category' in leaderboard_css
    assert '[data-theme="dark"] .match-meta-item' in leaderboard_css
    assert '[data-theme="dark"] .match-meta-item.meta-targets' in leaderboard_css


def test_standings_table_compact_badges_and_no_redundant_crown() -> None:
    """Verify that finished rounds pill omits the flag emoji to save table space,
    and winner-crown is removed from formatPlayerCellHtml since rank-medal is already present.
    """
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')

    # 1. formatRoundsBadge does not include flag emoji in finished badge
    badge_func = formatters_js.split('function formatRoundsBadge')[1].split('function formatPlayerCellHtml')[0]
    assert '🏁' not in badge_func
    assert '<span class="challenge-rounds-pill finished"' in badge_func
    assert '>${escapeHtml(progressStr)}</span>' in badge_func

    # 2. formatPlayerCellHtml does not include winner-crown
    cell_func = formatters_js.split('function formatPlayerCellHtml')[1].split('function formatDistance')[0]
    assert 'winner-crown' not in cell_func
    assert '👑' not in cell_func

    # 3. Dead .winner-crown CSS is removed from challenge.css
    assert '.winner-crown' not in challenge_css


def test_theme_and_dark_mode_improvements_and_guess_mode_leaderboard() -> None:
    """Verify theme switch is strictly light/dark without auto,
    dark mode styles for accordion, date slider, and multi-select,
    and guess mode toggles update the ranking table.
    """
    theme_js = (JS_DIR / 'modules' / 'theme.js').read_text(encoding='utf-8')
    setup_filters_js = (JS_DIR / 'modules' / 'setup_filters.js').read_text(encoding='utf-8')
    leaderboard_js = (JS_DIR / 'modules' / 'leaderboard.js').read_text(encoding='utf-8')
    filters_css = (STATIC_DIR / 'css' / 'components' / 'filters.css').read_text(encoding='utf-8')
    slider_css = (STATIC_DIR / 'css' / 'components' / 'range_slider.css').read_text(encoding='utf-8')
    multi_css = (STATIC_DIR / 'css' / 'components' / 'multi_select.css').read_text(encoding='utf-8')

    # 1. Theme toggle strictly switches between light and dark
    assert 'VALID_THEMES = ["light", "dark"]' in theme_js
    assert '"auto"' not in theme_js
    assert 'toggleTheme' in theme_js

    # 2. Guess mode change triggers leaderboard reload
    on_guess_func = setup_filters_js.split('function onGuessModeChanged')[1].split('function updatePreflightCount')[0]
    assert 'loadLeaderboardDebounced()' in on_guess_func
    assert 'triggerPreflightDebounced()' in on_guess_func

    # 3. Leaderboard scope pill reflects location / date mode
    assert 'locActive && !dateActive' in leaderboard_js
    assert '!locActive && dateActive' in leaderboard_js

    # 4. Dark mode styling for accordion title and controls
    assert '[data-theme="dark"] .accordion-title' in filters_css
    assert '[data-theme="dark"] .accordion-toggle-btn' in filters_css
    assert '[data-theme="dark"] .filters-accordion-meta .match-meta-item' in filters_css

    # 5. Dark mode styling for date range slider
    assert '[data-theme="dark"] .slider-value-readout' in slider_css
    assert '[data-theme="dark"] .range-slider-fill' in slider_css
    assert '[data-theme="dark"] .range-slider-track' in slider_css

    # 6. Dark mode styling for multi-select dropdown
    assert '[data-theme="dark"] .multi-select-actions' in multi_css
    assert '[data-theme="dark"] .btn-text-action' in multi_css
    assert '[data-theme="dark"] .multi-select-summary' in multi_css


def test_streamlined_share_direct_links_and_dead_key_removal() -> None:
    """Verify sharing logic is streamlined to direct challenge invite or match replay URLs,
    replay-share-btn uses copyToClipboard with toast feedback, and dead summary.scores_header
    translation keys are cleanly removed across all locales.
    """
    share_js = (JS_DIR / 'modules' / 'summary' / 'share.js').read_text(encoding='utf-8')
    replay_js = (JS_DIR / 'modules' / 'screens' / 'replay.js').read_text(encoding='utf-8')
    en_us_js = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_br_js = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')
    locales_dir = Path(__file__).resolve().parent.parent.parent / 'locales'
    en_json = (locales_dir / 'en-US.json').read_text(encoding='utf-8')
    pt_json = (locales_dir / 'pt-BR.json').read_text(encoding='utf-8')

    # 1. share.js imports challengeSession and generates direct replay or play URLs
    assert 'import { challengeSession } from "../challenge/session.js";' in share_js
    assert '/replay`' in share_js
    assert '/play/' in share_js
    assert 'winnerText' not in share_js
    assert 'summary.scores_header' not in share_js
    assert 'summary.meta_rounds' not in share_js

    # 2. replay.js handles replay-share-btn using copyToClipboard
    assert 'copyToClipboard' in replay_js
    assert 'replay-share-btn' in replay_js
    assert '"summary.share_copied"' in replay_js

    # 3. summary.scores_header is completely purged across all 4 locale files
    for loc_text in (en_us_js, pt_br_js, en_json, pt_json):
        assert '"summary.scores_header"' not in loc_text

    # 4. summary.share_copied is updated to reflect direct replay link copy
    assert 'Replay link copied to clipboard!' in en_us_js
    assert 'Replay link copied to clipboard!' in en_json
    assert 'Link do replay copiado para a área de transferência!' in pt_br_js
    assert 'Link do replay copiado para a área de transferência!' in pt_json


def test_player_name_prefill_and_cf_identity_standardization() -> None:
    """Verify player name defaulting, persistence, and Cloudflare Access identity lock."""
    landing_js = (JS_DIR / 'modules' / 'challenge' / 'landing.js').read_text(encoding='utf-8')
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')
    setup_filters_js = (JS_DIR / 'modules' / 'setup_filters.js').read_text(encoding='utf-8')
    state_js = (JS_DIR / 'modules' / 'state.js').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')
    replay_js = (JS_DIR / 'modules' / 'screens' / 'replay.js').read_text(encoding='utf-8')

    # 1. Shared resolver applies identity, storage, and fallback precedence
    assert 'export const LAST_PLAYER_NAME_KEY = "snapguess_last_player_name";' in landing_js
    assert 'export function resolvePlayerName(storageKey = null, fallbackFn = null)' in formatters_js
    assert 'state.auth?.name' in formatters_js
    assert 'state.auth?.email' in formatters_js
    assert 'localStorage.getItem(storageKey)' in formatters_js
    assert 'fallbackFn()' in formatters_js
    resolver_body = formatters_js.split('export function resolvePlayerName', 1)[1]
    assert resolver_body.index('if (state.auth?.name') < resolver_body.index('if (state.auth?.email')
    assert resolver_body.index('if (state.auth?.email') < resolver_body.index('if (storageKey)')
    assert resolver_body.index('if (storageKey)') < resolver_body.index('if (typeof fallbackFn')
    assert 'resolvePlayerName(LAST_PLAYER_NAME_KEY)' in landing_js
    assert 'localStorage.setItem(LAST_PLAYER_NAME_KEY, name);' in landing_js
    assert 'REPLAY_LAST_PLAYER_NAME_KEY' not in replay_js
    assert 'localStorage.getItem("snapguess_players")' not in replay_js

    # 2. Challenge landing markup supports locked identity and prefilled default
    assert 'isLocked' in landing_js
    assert 'challenge-name-locked-badge' in landing_js
    assert 'challenge.verified_identity' in landing_js
    assert 'readonly' in landing_js

    # 3. Setup filters defaults initial players to authenticated name
    assert '(state.auth?.name && state.auth.name.trim()) || "Player 1"' in setup_filters_js

    # 4. Global state tracks lock_player_name from auth/me
    assert 'lock_player_name: false' in state_js
    assert 'state.auth.lock_player_name = Boolean(authData.lock_player_name);' in app_js

    # 5. CSS styles locked name badge and readonly input styling
    assert '.challenge-name-locked-badge' in challenge_css
    assert '.challenge-form input.input[readonly]' in challenge_css


def test_standings_table_player_name_width_and_no_premature_truncation() -> None:
    """Verify that standings tables and round date tables do not choke player names
    with artificial 75px/120px/125px caps, formatPlayerCellHtml adds a title tooltip,
    and highlights the active player with the golden ring avatar without redundant text clutter.
    """
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')

    # 1. No artificial 125px or 120px cap on player cell or col-player in mobile tables
    assert '#grand-reveal-table .player-cell {\n    gap: 0.35rem;\n    max-width: 125px;' not in challenge_css
    assert '.standings-table .col-player {\n    max-width: 120px;' not in challenge_css
    assert '#grand-reveal-table .player-name-text {\n    max-width: 75px;' not in challenge_css

    # 2. Generous mobile max-width and min-width allowing full names to render cleanly
    assert '#grand-reveal-table .col-player {\n    min-width: 135px;\n  }' in challenge_css
    assert '.standings-table .col-player {\n    min-width: 135px;\n  }' in challenge_css
    assert '#grand-reveal-table .player-name-text {\n    max-width: 150px;' in challenge_css
    assert '.challenge-you-tag' not in challenge_css

    # 3. formatPlayerCellHtml includes title tooltip and user-gold-avatar highlighting without text clutter
    assert 'title="${escapeHtml(playerName)}"' in formatters_js
    assert 'user-gold-avatar' in formatters_js
    assert 'challenge-you-tag' not in formatters_js


def test_player_directory_and_profile_current_user_personalization() -> None:
    """Verify that the player directory pins the current authenticated user to the top,
    applies visual-first highlighting without adding text clutter to names,
    and displays verified and you badges in the dedicated profile view.
    """
    stats_js = (JS_DIR / 'modules' / 'screens' / 'stats.js').read_text(encoding='utf-8')
    stats_css = (STATIC_DIR / 'css' / 'components' / 'stats.css').read_text(encoding='utf-8')

    # 1. Pinned to top logic in renderPlayerDirectory
    assert 'const currentUserName = state.auth?.name?.trim() || "";' in stats_js
    assert 'players.findIndex(' in stats_js
    assert 'displayPlayers = [' in stats_js
    assert 'players[userIndex],' in stats_js

    # 2. Visual-first card recognition on directory cards without text clutter in the name
    assert 'isCurrentUser ? "is-current-user" : ""' in stats_js
    assert '<div class="player-card ${isCurrentUser ? "is-current-user" : ""}"' in stats_js
    assert '<div class="player-card-avatar ${isCurrentUser ? "is-current-user" : ""}"' in stats_js
    assert '${isCurrentUser ? `<span class="player-card-avatar-badge" aria-hidden="true">👤</span>` : ""}' in stats_js
    # Ensure card name header does NOT append (You) text
    assert '<h3 class="player-card-name">${escapeHtml(p.player_name)}</h3>' in stats_js

    # 3. Dedicated profile view badges (You & Verified Account)
    assert 'player.player_name.trim().toLowerCase() === state.auth.name.trim().toLowerCase()' in stats_js
    assert (
        '${isCurrentUser ? `<span class="player-hero-badge is-you">👤 ${t("stats.you_badge")}</span>` : ""}' in stats_js
    )
    assert (
        '${isCurrentUser ? `<span class="player-hero-badge is-verified">✓ ${t("stats.verified_account")}</span>` : ""}'
        in stats_js
    )

    # 4. CSS tokens and dark mode support
    assert '.player-card.is-current-user {' in stats_css
    assert '.player-card-avatar.is-current-user {' in stats_css
    assert '.player-card-avatar-badge {' in stats_css
    assert '.player-hero-badge.is-you {' in stats_css
    assert '.player-hero-badge.is-verified {' in stats_css
    assert '[data-theme="dark"] .player-card.is-current-user {' in stats_css


def test_user_golden_avatar_architecture() -> None:
    """Verify that the user golden avatar architecture is completely centralized,
    defined in tokens and components/avatar.css, and implemented across all views,
    tables, cards, dropdowns, headers, toasts, and inputs without ad-hoc duplication.
    """
    variables_css = (STATIC_DIR / 'css' / 'base' / 'variables.css').read_text(encoding='utf-8')
    avatar_css = (STATIC_DIR / 'css' / 'components' / 'avatar.css').read_text(encoding='utf-8')
    style_css = (STATIC_DIR / 'css' / 'style.css').read_text(encoding='utf-8')
    arch_md = (Path(__file__).parents[2] / 'docs' / 'ARCHITECTURE.md').read_text(encoding='utf-8')
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    player_input_js = (JS_DIR / 'modules' / 'components' / 'player_input.js').read_text(encoding='utf-8')
    single_player_input_js = (JS_DIR / 'modules' / 'components' / 'single_player_input.js').read_text(encoding='utf-8')
    autocomplete_js = (JS_DIR / 'modules' / 'components' / 'player_autocomplete.js').read_text(encoding='utf-8')
    landing_js = (JS_DIR / 'modules' / 'challenge' / 'landing.js').read_text(encoding='utf-8')
    challenges_js = (JS_DIR / 'modules' / 'screens' / 'challenges.js').read_text(encoding='utf-8')
    replay_js = (JS_DIR / 'modules' / 'screens' / 'replay.js').read_text(encoding='utf-8')
    activity_toast_js = (JS_DIR / 'modules' / 'components' / 'activity_toast.js').read_text(encoding='utf-8')

    # 1. CSS tokens in light and dark mode
    assert '--user-gold: #d97706;' in variables_css
    assert '--user-gold-ring:' in variables_css
    assert '--user-gold-ring-sm:' in variables_css
    assert '--user-gold-ring-lg:' in variables_css
    assert '--user-gold: #f59e0b;' in variables_css  # dark mode

    # 2. Centralized avatar stylesheet imported and documented
    assert '@import "./components/avatar.css";' in style_css
    assert 'avatar.css' in arch_md
    assert '.user-gold-avatar,' in avatar_css
    assert 'var(--user-gold-ring)' in avatar_css
    assert 'var(--user-gold-ring-sm)' in avatar_css
    assert 'var(--user-gold-ring-lg)' in avatar_css

    # 3. Tables & Badges: formatPlayerCellHtml & playerBadge
    assert 'legend-badge is-current-user user-gold-avatar' in formatters_js

    # 4. Header identity badge
    assert 'identity-avatar user-gold-avatar' in app_js

    # 5. Inputs & Setup
    assert 'this.avatarPreview.classList.toggle("user-gold-avatar", isAuth);' in single_player_input_js
    assert 'user-gold-avatar' in player_input_js
    assert "player-autocomplete-avatar${item.is_auth ? ' is-auth user-gold-avatar' : ''}" in autocomplete_js

    # 6. Challenges
    assert 'user-gold-avatar' in landing_js
    assert 'mini-podium-avatar${isCurrentUser ? " is-current-user user-gold-avatar" : ""}' in challenges_js

    # 7. Replay & Toasts
    assert 'replay-player-avatar${isCurrentUser ? " is-current-user user-gold-avatar" : ""}' in replay_js
    assert 'activity-toast-avatar${isCurrentUser ? " is-current-user user-gold-avatar" : ""}' in activity_toast_js


def test_desktop_header_navigation_and_identity_order() -> None:
    """Verify that on desktop viewports (> 760px), the player identity badge is positioned
    to the left of all navigation page buttons, with settings anchored on the far right.
    """
    layout_css = (STATIC_DIR / 'css' / 'base' / 'layout.css').read_text(encoding='utf-8')
    arch_md = (Path(__file__).parents[2] / 'docs' / 'ARCHITECTURE.md').read_text(encoding='utf-8')
    index_html = (STATIC_DIR / 'index.html').read_text(encoding='utf-8')

    # 1. HTML markup defines header elements
    assert 'id="identity-badge"' in index_html
    assert 'class="header-nav-bar"' in index_html
    assert 'id="settings-dropdown"' in index_html

    # 2. CSS order ensures identity badge is to the left of all page buttons
    assert '@media (min-width: 761px)' in layout_css
    assert '.header-utility-actions {\n    display: contents;\n  }' in layout_css
    assert '#identity-badge {\n    order: 2;\n  }' in layout_css
    assert '.header-nav-bar {\n    order: 3;\n  }' in layout_css
    assert '#settings-dropdown {\n    order: 5;\n  }' in layout_css

    # 3. Documented in ARCHITECTURE.md
    assert 'order: 2`: Player identity badge (`#identity-badge`)' in arch_md
    assert 'order: 3`: Navigation links (`.header-nav-bar`)' in arch_md
    assert 'order: 5`: Settings menu (`#settings-dropdown`)' in arch_md


def test_photo_caption_two_row_folding_layout() -> None:
    """Verify that photo captions fold into 2 clean rows when date + location do not fit
    on a single line, placing the date on row 1 (left), report flag on row 1 (right),
    and location on row 2 (left) with no third row overflow.
    """
    round_stage_css = (STATIC_DIR / 'css' / 'components' / 'round_stage.css').read_text(encoding='utf-8')
    round_stage_js = (JS_DIR / 'modules' / 'components' / 'round_stage.js').read_text(encoding='utf-8')

    # 1. CSS grid declarations for folded-two-rows layout
    assert '.reveal-actual-row.folded-two-rows' in round_stage_css
    assert 'grid-template-columns: 1fr auto !important;' in round_stage_css
    assert 'grid-template-rows: auto auto !important;' in round_stage_css
    assert 'display: contents !important;' in round_stage_css

    # 2. Row 1: Date on left, Report flag on right
    assert (
        'grid-column: 1 / 2 !important;\n  grid-row: 1 / 2 !important;\n  justify-self: start !important;'
        in round_stage_css
    )
    assert (
        'grid-column: 2 / 3 !important;\n  grid-row: 1 / 2 !important;\n  justify-self: end !important;'
        in round_stage_css
    )

    # 3. Row 2: Location on left spanning across
    assert (
        'grid-column: 1 / -1 !important;\n  grid-row: 2 / 3 !important;\n  justify-self: start !important;'
        in round_stage_css
    )

    # 4. JS controller integrates dynamic measurement and ResizeObserver
    assert 'updateCaptionFolding()' in round_stage_js
    assert 'this._captionObserver = new ResizeObserver' in round_stage_js
    assert 'this.revealActualRow.classList.toggle("folded-two-rows", shouldFold);' in round_stage_js
    assert 'this._captionObserver.disconnect()' in round_stage_js


def test_replay_round_stepper_button_sizing() -> None:
    """Verify that replay previous and next round buttons meet touch target standards (>= 38px)
    and scale with prominent icons across desktop and mobile viewports.
    """
    replay_css = (STATIC_DIR / 'css' / 'components' / 'replay.css').read_text(encoding='utf-8')

    # 1. Desktop sizing: 40px width/height and 20px icons
    assert 'width: 40px;' in replay_css
    assert 'height: 40px;' in replay_css
    assert 'width: 20px;' in replay_css
    assert 'height: 20px;' in replay_css

    # 2. Selectors include explicit replay buttons and generic icon control
    assert '.btn-icon-control,\n.replay-prev-round-btn,\n.replay-next-round-btn' in replay_css

    # 3. Mobile touch-target compliance: at least 38px
    assert 'width: 38px;' in replay_css
    assert 'height: 38px;' in replay_css


def test_summary_table_mobile_overflow_and_responsive_fit() -> None:
    """Verify that match summary and challenge standings tables use container-level horizontal touch scrolling
    and compact responsive styling on mobile screens to prevent right-edge total score truncation.
    """
    summary_css = (STATIC_DIR / 'css' / 'components' / 'summary.css').read_text(encoding='utf-8')
    table_js = (JS_DIR / 'modules' / 'summary' / 'table.js').read_text(encoding='utf-8')
    challenge_summary_js = (JS_DIR / 'modules' / 'challenge' / 'summary.js').read_text(encoding='utf-8')

    # 1. summary.css allows container-level horizontal touch scrolling instead of clipping with overflow: hidden
    assert '.review-content > .table-scroll {' in summary_css
    assert 'overflow-x: auto;' in summary_css.split('.review-content > .table-scroll')[1].split('}')[0]
    assert '-webkit-overflow-scrolling: touch;' in summary_css.split('.review-content > .table-scroll')[1].split('}')[0]
    assert 'overflow: hidden;' not in summary_css.split('.review-content > .table-scroll')[1].split('}')[0]

    # 2. Compact mobile sizing and player name ellipsis in summary.css
    assert '.col-rank {\n    width: 30px;' in summary_css
    assert '.player-name-text' in summary_css
    assert '.challenge-rounds-pill' in summary_css

    # 3. table.js and challenge/summary.js mark duplicate single-goal scores with hide-on-mobile
    assert 'isLocDuplicate ? "hide-on-mobile" : ""' in table_js
    assert 'isDateDuplicate ? "hide-on-mobile" : ""' in table_js
    assert 'isLocDuplicate ? "hide-on-mobile" : ""' in challenge_summary_js
    assert 'isDateDuplicate ? "hide-on-mobile" : ""' in challenge_summary_js


def test_mobile_header_identity_badge_flex_and_truncation() -> None:
    """Verify that on mobile viewports (<= 760px), the identity badge has expanded space
    to display fully, header-main does not monopolize width, and long player names truncate
    gracefully via .identity-name rather than clipping the entire badge.
    """
    layout_css = (STATIC_DIR / 'css' / 'base' / 'layout.css').read_text(encoding='utf-8')
    auth_css = (STATIC_DIR / 'css' / 'components' / 'auth.css').read_text(encoding='utf-8')

    # 1. layout.css header mobile flex layout
    assert '.header-main {\n    flex: 0 0 auto;\n    min-width: 0;\n  }' in layout_css
    expected_utility_actions = (
        '.header-utility-actions,\n'
        '  .header-controls {\n'
        '    display: flex;\n'
        '    align-items: center;\n'
        '    gap: 0.35rem;\n'
        '    flex: 1 1 0%;\n'
        '    justify-content: flex-end;\n'
        '    min-width: 0;\n'
        '    max-width: 100%;\n'
        '  }'
    )
    assert expected_utility_actions in layout_css

    # 2. auth.css allows identity badge to expand up to 220px and truncates on identity-name
    expected_name_ellipsis = (
        '.identity-badge .identity-name {\n'
        '  overflow: hidden;\n'
        '  text-overflow: ellipsis;\n'
        '  white-space: nowrap;\n'
        '  min-width: 0;\n'
        '  flex: 0 1 auto;\n'
        '}'
    )
    assert expected_name_ellipsis in auth_css
    assert '.identity-badge .identity-sep,\n.identity-badge .identity-role {\n  flex-shrink: 0;\n}' in auth_css
    assert '@media (max-width: 760px) {\n  .identity-badge {\n    max-width: 220px;' in auth_css


def test_image_swap_and_stale_thumbnail_lifecycle() -> None:
    """Verify that image swapping uses the off-screen preload pattern to eliminate
    stale decoded bitmap flicker and that unshuffle cards are cleared early on round start.
    """
    image_swap_file = JS_DIR / 'modules' / 'components' / 'image_swap.js'
    round_stage_file = JS_DIR / 'modules' / 'components' / 'round_stage.js'
    pinpoint_file = JS_DIR / 'modules' / 'modes' / 'pinpoint.js'
    unshuffle_file = JS_DIR / 'modules' / 'modes' / 'unshuffle.js'
    game_file = JS_DIR / 'modules' / 'screens' / 'game.js'

    assert image_swap_file.is_file(), 'image_swap.js must exist'
    image_swap_content = image_swap_file.read_text(encoding='utf-8')
    assert 'export function swapImageSrc(' in image_swap_content
    assert 'new Image()' in image_swap_content
    assert 'loader.onload =' in image_swap_content

    # RoundStage uses swapImageSrc to avoid replay photo flicker
    round_stage_content = round_stage_file.read_text(encoding='utf-8')
    assert 'import { swapImageSrc } from "./image_swap.js";' in round_stage_content
    assert 'swapImageSrc(this.photoImg, mediaUrl)' in round_stage_content

    # Pinpoint mode onReady preloads off-screen before displaying
    pinpoint_content = pinpoint_file.read_text(encoding='utf-8')
    assert 'import { swapImageSrc } from "../components/image_swap.js";' in pinpoint_content
    assert 'swapImageSrc(el.quizImage, questionData.media_url' in pinpoint_content

    # game.js loadQuestion blanks unshuffle cards before async fetch
    game_content = game_file.read_text(encoding='utf-8')
    assert 'document.getElementById("shuffle-cards-list")' in game_content
    assert 'shuffleCards.replaceChildren()' in game_content

    # unshuffle.js starts thumbnails hidden and reveals on load
    unshuffle_content = unshuffle_file.read_text(encoding='utf-8')
    assert 'img.style.opacity = "0";' in unshuffle_content
    assert 'img.onload = () => { img.style.opacity = ""; };' in unshuffle_content


def test_pwa_install_components_and_mobile_experience() -> None:
    """Verify that PWA install elements (SVG header button, mobile bottom banner,
    and iOS step-by-step guidance modal) are fully integrated in HTML, CSS, and JS.
    """
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    assert 'id="pwa-install-btn"' in index_html
    assert 'class="pwa-install-svg"' in index_html
    assert 'id="pwa-install-banner"' in index_html
    assert 'id="pwa-banner-install-btn"' in index_html
    assert 'id="pwa-banner-dismiss-btn"' in index_html
    assert 'id="pwa-ios-modal"' in index_html
    assert 'class="pwa-ios-steps"' in index_html
    assert 'id="pwa-ios-gotit-btn"' in index_html

    style_css = (STATIC_DIR / 'css' / 'style.css').read_text(encoding='utf-8')
    assert '@import "./components/pwa.css";' in style_css

    pwa_css = (STATIC_DIR / 'css' / 'components' / 'pwa.css').read_text(encoding='utf-8')
    assert '.pwa-install-svg' in pwa_css
    assert '.pwa-install-banner' in pwa_css
    assert '@keyframes pwaBannerSlideUp' in pwa_css
    assert '.pwa-ios-card' in pwa_css
    assert '[data-theme="dark"] .pwa-install-banner' in pwa_css

    pwa_js = (JS_DIR / 'modules' / 'components' / 'pwa_install.js').read_text(encoding='utf-8')
    assert 'export function isStandalone()' in pwa_js
    assert 'export function isIOS()' in pwa_js
    assert 'export function isMobile()' in pwa_js
    assert 'export function initPwaInstall()' in pwa_js
    assert 'beforeinstallprompt' in pwa_js
    assert 'appinstalled' in pwa_js

    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    assert 'import { initPwaInstall } from "./modules/components/pwa_install.js";' in app_js
    assert 'initPwaInstall();' in app_js


def test_active_game_focus_mode_header_and_install_hiding() -> None:
    """Verify that during active game mode, header-nav-bar, pwa-install-btn, and pwa-install-banner
    are hidden via CSS, and that game-mode-active class is toggled across common.js, app.js, and pwa_install.js.
    """
    layout_css = (STATIC_DIR / 'css' / 'base' / 'layout.css').read_text(encoding='utf-8')
    common_js = (JS_DIR / 'modules' / 'screens' / 'common.js').read_text(encoding='utf-8')
    pwa_js = (JS_DIR / 'modules' / 'components' / 'pwa_install.js').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    index_html = (STATIC_DIR / 'index.html').read_text(encoding='utf-8')
    arch_md = (Path(__file__).parents[2] / 'docs' / 'ARCHITECTURE.md').read_text(encoding='utf-8')

    # 1. CSS rules exist for html.game-mode-active
    assert 'html.game-mode-active .header-nav-bar' in layout_css
    assert 'html.game-mode-active #pwa-install-btn' in layout_css
    assert 'html.game-mode-active #pwa-install-banner' in layout_css
    assert 'display: none !important;' in layout_css

    # 2. showCard toggles game-mode-active on documentElement
    assert 'document.documentElement.classList.toggle("game-mode-active", cardEl === el.gameCard);' in common_js
    assert 'document.documentElement.classList.remove("game-mode-active");' in common_js

    # 3. app.js cleans up game-mode-active on non-game route transitions
    assert 'document.documentElement.classList.remove("game-mode-active");' in app_js

    # 4. pwa_install.js suppresses install banner during active game
    assert 'document.documentElement.classList.contains("game-mode-active")' in pwa_js

    # 5. index.html head script early tags active game routes
    assert 'document.documentElement.classList.add("game-mode-active");' in index_html

    # 6. Documented in ARCHITECTURE.md
    assert 'Active Gameplay Focus Mode (`html.game-mode-active`)' in arch_md


def test_header_brand_title_nowrap_and_identity_badge_bounds() -> None:
    """Verify that .header-main and .header-main h1 enforce white-space: nowrap and
    flex-shrink: 0 without word-break to prevent the brand title from breaking across
    multiple lines, while navigation and settings controls are protected with flex-shrink: 0
    allowing the identity badge to use all available horizontal space dynamically.
    """
    layout_css = (STATIC_DIR / 'css' / 'base' / 'layout.css').read_text(encoding='utf-8')
    auth_css = (STATIC_DIR / 'css' / 'components' / 'auth.css').read_text(encoding='utf-8')

    # 1. Base app-header enforces full width containment
    assert 'width: 100%;\n  max-width: 100%;\n  min-width: 0;\n  box-sizing: border-box;' in layout_css

    # 2. Base header-main has flex: 0 0 auto and h1 enforces constant 2.25rem and white-space: nowrap
    assert '.header-main {\n  min-width: 0;\n  flex: 0 0 auto;\n}' in layout_css
    assert 'font-size: 2.25rem;' in layout_css
    assert 'white-space: nowrap;' in layout_css
    assert 'word-break: break-word;' not in layout_css
    assert 'overflow-wrap: break-word;' not in layout_css

    # 3. Controls prevent flex shrinking so they are never bothered
    assert '.header-main {\n    order: 1;\n    margin-right: auto;\n    flex-shrink: 0;\n  }' in layout_css
    assert (
        '.header-nav-bar {\n  display: flex;\n  align-items: center;\n  gap: 0.5rem;\n  flex-shrink: 0;\n}'
        in layout_css
    )
    assert '#settings-dropdown,\n#pwa-install-btn {\n  flex-shrink: 0;\n}' in layout_css

    # 4. Mobile preserves mobile max-width containment
    assert '@media (max-width: 760px) {\n  .identity-badge {\n    max-width: 220px;' in auth_css


def test_stats_recent_matches_solo_and_rank_badge_handling() -> None:
    """Verify that stats.js detects solo local matches and formats rank badge accordingly."""
    stats_js = (JS_DIR / 'modules' / 'screens' / 'stats.js').read_text(encoding='utf-8')

    assert 'const isSolo = m.play_mode === "local" && (Number(m.player_count) <= 1 || !m.player_count);' in stats_js
    assert 'const rankBadge = isSolo || !m.rank' in stats_js
    assert '? formatRankBadge(null)' in stats_js
    assert ': formatRankBadge(m.rank, { dot: true });' in stats_js


def test_general_back_button_strategy_and_router_history_tracking() -> None:
    """Verify that router.js implements navigateBack with session depth appIndex tracking,
    and screens/headers use the standardized back button pattern and common.back translation.
    """
    router_js = (JS_DIR / 'modules' / 'router.js').read_text(encoding='utf-8')
    replay_js = (JS_DIR / 'modules' / 'screens' / 'replay.js').read_text(encoding='utf-8')
    stats_js = (JS_DIR / 'modules' / 'screens' / 'stats.js').read_text(encoding='utf-8')
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')

    # 1. router.js exports navigateBack and tracks appIndex
    assert 'export function navigateBack(' in router_js
    assert 'export function getAppHistoryIndex(' in router_js
    assert 'appIndex: currentAppIndex + 1' in router_js
    assert 'window.history.back();' in router_js
    assert 'navigate(fallbackPath, { replace: true });' in router_js

    # 2. replay.js and stats.js delegate back actions to app.js global [data-action='back'] (no duplicate listeners)
    assert 'navigateBack' not in replay_js
    assert 'navigateBack' not in stats_js
    assert 'data-fallback="/players"' in stats_js
    assert '${t("common.back")}' in stats_js

    # 4. index.html configures replay back buttons with common.back and fallback metadata
    assert 'id="replay-back-btn"' in index_html
    assert 'data-action="back"' in index_html
    assert 'data-fallback="/replays"' in index_html
    assert 'data-i18n="common.back"' in index_html

    # 5. app.js contains global delegated back action handler
    assert 'document.addEventListener("click", (e) => {' in app_js
    assert 'e.target.closest("[data-action=\'back\']");' in app_js
    assert 'navigateBack(fallback);' in app_js

    # 6. Dead container rows removed; back buttons integrated inline into headers
    replay_css = (STATIC_DIR / 'css' / 'components' / 'replay.css').read_text(encoding='utf-8')
    stats_css = (STATIC_DIR / 'css' / 'components' / 'stats.css').read_text(encoding='utf-8')
    assert 'replay-header-top' not in index_html
    assert 'replay-header-top' not in replay_css
    assert 'profile-header-top' not in stats_js
    assert 'player-profile-header' not in stats_js
    assert 'player-profile-header' not in stats_css
    assert 'player-profile-hero' not in stats_js
    assert 'player-profile-hero' not in stats_css
    assert '<div class="replay-header-main">\n            <button type="button" id="replay-back-btn"' in index_html
    assert 'id="profile-back-to-hub-btn"' in index_html
    assert 'id="stats-profile-header-main"' in index_html
    assert 'id="profile-hero-name"' in index_html
    assert 'id="summary-back-btn"' in index_html
    assert '<div id="review-header-summary" class="summary-page-header replay-page-header">' in index_html


def test_challenge_concluded_banners_and_live_poll_dot_finished_styling() -> None:
    """Verify concluded challenge outcome banners, settled state resolution, and finished live-poll-dot styles."""
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')
    summary_js = (JS_DIR / 'modules' / 'screens' / 'summary.js').read_text(encoding='utf-8')
    ch_summary_js = (JS_DIR / 'modules' / 'challenge' / 'summary.js').read_text(encoding='utf-8')

    # 1. Stylesheet contains .live-poll-dot.is-finished with static display and no animation
    assert '.live-poll-dot.is-finished {' in challenge_css
    assert 'animation: none;' in challenge_css
    assert '.challenge-live-pill.is-finished {' in challenge_css

    # 2. Stylesheet defines .challenge-outcome-banner (.banner-no-winners and .banner-solo-winner)
    assert '.challenge-outcome-banner {' in challenge_css
    assert '.challenge-outcome-banner.banner-no-winners {' in challenge_css
    assert '.challenge-outcome-banner.banner-solo-winner {' in challenge_css

    # 3. summary.js settles concluded challenges even with < 2 finishers
    assert 'finishedPlayers.length >= 2 || isConcluded' in summary_js
    assert 'finishedPlayers.length >= 2 || isConcluded' in ch_summary_js

    # 4. summary.js renders #grand-reveal-no-winners when concluded without winners
    assert 'id="grand-reveal-no-winners"' in summary_js
    assert 'challenge.concluded_no_winners_title' in summary_js
    assert 'challenge.concluded_no_winners_desc' in summary_js

    # 5. summary.js renders #grand-reveal-solo-winner for single-player finishes in concluded events
    assert 'id="grand-reveal-solo-winner"' in summary_js
    assert 'challenge.concluded_solo_title' in summary_js
    assert 'challenge.concluded_solo_desc' in summary_js

    # 6. Live poll pill and dot receive .is-finished when concluded
    assert 'livePill.classList.add("is-finished")' in summary_js
    assert 'dotEl.classList.add("is-finished")' in summary_js
    assert 'pillEl.classList.add("is-finished")' in ch_summary_js
    assert 'dotEl.classList.add("is-finished")' in ch_summary_js
    assert 'challenge.live_concluded_tally' in summary_js
    assert 'challenge.live_concluded_tally' in ch_summary_js


def test_summary_actions_invite_and_home_button_cleanup() -> None:
    """Verify that redundant summary-home-btn is removed and challenge-invite-btn
    is strictly hidden when a challenge has concluded, and share button in challenges hub
    is only rendered for active challenges.
    """
    index_html = (STATIC_DIR / 'index.html').read_text(encoding='utf-8')
    state_js = (JS_DIR / 'modules' / 'state.js').read_text(encoding='utf-8')
    app_js = (STATIC_DIR / 'js' / 'app.js').read_text(encoding='utf-8')
    summary_js = (JS_DIR / 'modules' / 'screens' / 'summary.js').read_text(encoding='utf-8')
    ch_summary_js = (JS_DIR / 'modules' / 'challenge' / 'summary.js').read_text(encoding='utf-8')
    challenges_page_js = read_challenges_page_js()
    ch_index_js = (JS_DIR / 'modules' / 'challenge' / 'index.js').read_text(encoding='utf-8')

    # 1. summary-home-btn is completely removed
    assert 'id="summary-home-btn"' not in index_html
    assert 'summaryHomeBtn' not in state_js
    assert 'summaryHomeBtn' not in app_js
    assert 'summary-home-btn' not in summary_js

    # 2. challenge-invite-btn in summary-actions is conditioned on !isConcluded
    assert 'isChallenge && _currentMode !== "replay" && !isConcluded' in summary_js

    # 3. Live polling conclusion in ch_summary_js hides challenge-invite-btn and summary-invite-drawer
    assert 'inviteBtn.classList.add("hidden")' in ch_summary_js
    assert 'inviteDrawer.classList.add("hidden")' in ch_summary_js

    # 4. In challenges hub, btn-share-challenge-hub and share drawer are conditioned on isActive
    assert 'isActive' in challenges_page_js
    assert 'btn-share-challenge-hub' in challenges_page_js
    assert 'challenge-hub-share-drawer' in challenges_page_js

    # 5. When challenge is concluded, handleNextRound advances to Grand Reveal directly
    assert 'this.showGrandReveal()' in ch_index_js
    assert 'this.renderInviteFriendsScreen()' in ch_index_js


def test_challenge_status_harmonization_and_landing_differentiation() -> None:
    """Verify challenge status harmonization across hub, landing, and locale parity."""
    challenges_page_js = read_challenges_page_js()
    landing_js = (JS_DIR / 'modules' / 'challenge' / 'landing.js').read_text(encoding='utf-8')

    # 1. challenges.js checks expiration before deactivation
    assert 'const isExpired = expTime !== null && expTime <= now;' in challenges_page_js
    exp_pos = challenges_page_js.find('status-expired')
    deact_pos = challenges_page_js.find('status-deactivated')
    assert exp_pos != -1 and deact_pos != -1
    assert exp_pos < deact_pos, 'status-expired must be evaluated before status-deactivated'

    # 2. Filter supports concluded tab alias
    assert '_statusFilter === "expired" || _statusFilter === "concluded"' in challenges_page_js

    # 3. landing.js differentiates expired vs deactivated challenges
    assert 'isExpired ? "challenges_page.status_expired" : "challenges_page.status_deactivated"' in landing_js
    assert 'isExpired ? "challenge.error_expired" : "challenge.error_deactivated"' in landing_js

    # 4. English banner title parity
    locales_dir = STATIC_DIR.parent / 'locales'
    en_json = json.loads((locales_dir / 'en-US.json').read_text(encoding='utf-8'))
    pt_json = json.loads((locales_dir / 'pt-BR.json').read_text(encoding='utf-8'))

    assert en_json['challenge.concluded_solo_title'] == 'Challenge Concluded'
    assert pt_json['challenge.concluded_solo_title'] == 'Desafio Concluído'
    assert 'challenge.error_deactivated' in en_json
    assert 'challenge.error_deactivated' in pt_json
    assert en_json['challenges_page.status_deactivated'] == 'Deactivated'
    assert pt_json['challenges_page.status_deactivated'] == 'Desativado'
    assert en_json['challenges_page.deactivate_btn'] == 'Deactivate'
    assert pt_json['challenges_page.deactivate_btn'] == 'Desativar'
    assert en_json['challenges_page.filter_expired'] == 'Concluded'
    assert pt_json['challenges_page.filter_expired'] == 'Concluídos'


def test_match_meta_unified_target_modes_and_locale_removal() -> None:
    """Verify that match_meta.js uniformly evaluates location_mode and date_mode
    for both pinpoint and unshuffle without hardcoded mode overrides,
    and meta.targets_shuffle is pruned across all locale files.
    """
    match_meta_js = (JS_DIR / 'modules' / 'components' / 'match_meta.js').read_text(encoding='utf-8')
    assert 'meta.targets_shuffle' not in match_meta_js
    assert 'if (locMode && dateMode)' in match_meta_js
    assert 'meta.targets_loc_date' in match_meta_js
    assert 'meta.targets_loc_only' in match_meta_js
    assert 'meta.targets_date_only' in match_meta_js

    # Verify pruned from all 4 locale files
    locales_dir = STATIC_DIR.parent / 'locales'
    for loc_file in [
        locales_dir / 'en-US.json',
        locales_dir / 'pt-BR.json',
        JS_DIR / 'modules' / 'locales' / 'en_US.js',
        JS_DIR / 'modules' / 'locales' / 'pt_BR.js',
    ]:
        content = loc_file.read_text(encoding='utf-8')
        assert 'meta.targets_shuffle' not in content
        assert 'meta.targets_loc_date' in content
        assert 'meta.targets_loc_only' in content
        assert 'meta.targets_date_only' in content


def test_recreate_challenge_creator_capability() -> None:
    """Verify that creators can recreate challenges from the Challenges Hub and Match Summary,
    preserving game mode and library selection.
    """
    admin_js = (JS_DIR / 'modules' / 'admin.js').read_text(encoding='utf-8')
    challenges_js = (JS_DIR / 'modules' / 'screens' / 'challenges.js').read_text(encoding='utf-8')
    summary_js = (JS_DIR / 'modules' / 'screens' / 'summary.js').read_text(encoding='utf-8')
    index_html = (STATIC_DIR / 'index.html').read_text(encoding='utf-8')
    challenge_css = (STATIC_DIR / 'css' / 'components' / 'challenge.css').read_text(encoding='utf-8')
    en_us = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_br = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')

    # 1. Admin module exports recreateChallenge restoring game mode and libraries
    assert 'export async function recreateChallenge' in admin_js
    assert 'libraryMultiSelect.setSelectedIds(libraries)' in admin_js
    assert 'onLibrariesChanged(false)' in admin_js
    assert 'restoreFilters' in admin_js
    assert 'restoreGameSettings' in admin_js
    assert 'openAdminModal("challenge"' in admin_js

    # 2. Challenges hub renders recreate button only for concluded/inactive challenges for creators
    assert '!isActive && state.auth?.role === "creator"' in challenges_js
    assert 'btn-recreate-challenge' in challenges_js
    assert '.btn-recreate-challenge' in challenge_css
    assert 'if (ch && !isChallengeActive(ch))' in challenges_js
    assert 'isConcluded === false' in admin_js

    # 3. Summary and replay actions render recreate button for all game modes when user is creator
    assert 'id="summary-recreate-challenge-btn"' in index_html
    assert 'id="replay-recreate-challenge-btn"' in index_html
    assert 'summary.is_concluded' in summary_js
    assert 'Boolean((!isChallenge || summary.is_concluded) && state.auth?.role === "creator")' in summary_js
    assert 'summary-recreate-challenge-btn' in summary_js
    assert 'replay-recreate-challenge-btn' in summary_js
    assert 'recreateChallenge(summary)' in summary_js
    assert 'summary.recreate_game_btn' in summary_js
    assert 'export const recreateGame = recreateChallenge' in admin_js
    assert 'openAdminModal("local"' in admin_js

    # 4. Locale parity for recreation
    for loc in (en_us, pt_br):
        assert '"challenges_page.recreate_btn"' in loc
        assert '"challenges_page.recreate_btn_title"' in loc
        assert '"summary.recreate_challenge_btn"' in loc
        assert '"summary.recreate_game_btn"' in loc
        assert '"admin.recreate_toast"' in loc
        assert '"admin.recreate_game_toast"' in loc


def test_application_dialog_component_and_pwa_popups() -> None:
    """Verify that the application dialog component replaces native alert/confirm/prompt
    dialogs with accessible, themed website popups suited for PWA.
    """
    index_html = INDEX_HTML.read_text(encoding='utf-8')
    style_css = (STATIC_DIR / 'css' / 'style.css').read_text(encoding='utf-8')
    dialog_css = (STATIC_DIR / 'css' / 'components' / 'dialog.css').read_text(encoding='utf-8')
    dialog_js = (JS_DIR / 'modules' / 'components' / 'dialog.js').read_text(encoding='utf-8')
    i18n_js = (JS_DIR / 'modules' / 'i18n.js').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    common_js = (JS_DIR / 'modules' / 'screens' / 'common.js').read_text(encoding='utf-8')
    setup_js = (JS_DIR / 'modules' / 'screens' / 'setup.js').read_text(encoding='utf-8')
    challenges_js = (JS_DIR / 'modules' / 'screens' / 'challenges.js').read_text(encoding='utf-8')
    reported_js = (JS_DIR / 'modules' / 'screens' / 'reported.js').read_text(encoding='utf-8')
    router_js = (JS_DIR / 'modules' / 'router.js').read_text(encoding='utf-8')

    # 1. HTML markup has all necessary elements and accessibility attributes
    assert 'id="app-dialog-modal"' in index_html
    assert 'id="app-dialog-card"' in index_html
    assert 'id="app-dialog-title"' in index_html
    assert 'id="app-dialog-close-btn"' in index_html
    assert 'id="app-dialog-message"' in index_html
    assert 'id="app-dialog-prompt-wrap"' in index_html
    assert 'id="app-dialog-prompt-input"' in index_html
    assert 'id="app-dialog-cancel-btn"' in index_html
    assert 'id="app-dialog-confirm-btn"' in index_html
    assert 'role="dialog"' in index_html
    assert 'aria-modal="true"' in index_html

    # 2. CSS styles imported and defined with dark mode & mobile rules
    assert '@import "./components/dialog.css";' in style_css
    assert '.dialog-card' in dialog_css
    assert '.dialog-title-icon' in dialog_css
    assert '.dialog-prompt-input' in dialog_css
    assert '@media (max-width: 480px)' in dialog_css
    assert '[data-theme="dark"]' in dialog_css

    # 3. dialog.js exports core API functions
    assert 'export function initDialogModal()' in dialog_js
    assert 'export function showConfirmDialog(' in dialog_js
    assert 'export function showAlertDialog(' in dialog_js
    assert 'export function showPromptDialog(' in dialog_js

    # 4. i18n.js routes showAlert to dialog and exports registerAlertDialogHandler
    assert 'export function registerAlertDialogHandler(' in i18n_js
    assert 'showAlertDialog' in i18n_js

    # 5. Core modules use showConfirmDialog instead of native confirm/alert
    assert 'showConfirmDialog' in common_js
    assert 'showConfirmDialog' in setup_js
    assert 'showConfirmDialog' in challenges_js
    assert 'showConfirmDialog' in reported_js
    assert 'showConfirmDialog' in app_js
    assert 'initDialogModal()' in app_js

    # 6. Router supports asynchronous navigation guards with replace on popstate
    assert 'await guardRes' in router_js
    assert 'navigate(newPath, { force: true, replace: true })' in router_js

    # 7. Alert dialog respects non-error icons and game settings normalizes rounds
    game_settings_js = (JS_DIR / 'modules' / 'game_settings.js').read_text(encoding='utf-8')
    assert 'icon !== "info" && icon !== "success"' in dialog_js
    assert 'source.rounds' in game_settings_js

    # 8. Dedicated in-game exit/restart messages used consistently
    assert 'game.abandon_exit_message' in common_js
    assert 'game.abandon_exit_message' in setup_js
    assert 'game.abandon_exit_message' in app_js


def test_map_layer_preference_persistence() -> None:
    """Verify that maps.js provides layer preference persistence with localStorage fallback."""
    maps_js = (JS_DIR / 'modules' / 'maps.js').read_text(encoding='utf-8')

    assert 'MAP_LAYER_STORAGE_KEY = "snapguess_preferred_map_layer"' in maps_js
    assert 'export function getPreferredMapLayer()' in maps_js
    assert 'export function setPreferredMapLayer(layerName)' in maps_js
    assert 'localStorage.getItem(MAP_LAYER_STORAGE_KEY)' in maps_js
    assert 'localStorage.setItem(MAP_LAYER_STORAGE_KEY, layerName)' in maps_js
    assert 'map.on("baselayerchange"' in maps_js
    assert 'getPreferredMapLayer()' in maps_js
    assert 'activeBaseLayer = prefLayer === "hybrid" ? base.hybrid : base.streets' in maps_js


def test_summary_screen_capability_scoped_replay_fetch() -> None:
    """Verify that summary.js fetches challenge replay via /play/api/{capToken}/replay with X-Player-Token."""
    summary_js = (JS_DIR / 'modules' / 'screens' / 'summary.js').read_text(encoding='utf-8')
    assert '/play/api/${encodeURIComponent(capToken)}/replay' in summary_js
    assert 'headers["X-Player-Token"] = challengeSession.sessionToken' in summary_js


def test_play_route_cloudflare_bypass_boot_endpoints() -> None:
    """Verify /play/* routes use /play/api/auth/me and /play/api/ui-config and fall back to guest role."""
    api_js = (JS_DIR / 'modules' / 'api.js').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')

    assert '"/play/api/auth/me"' in api_js
    assert 'const fallbackRole = isPlayRoute ? "guest" : "creator";' in api_js
    assert '"/play/api/ui-config"' in app_js
    assert 'const defaultRole = window.location.pathname.startsWith("/play/") ? "guest" : "creator";' in app_js


def test_sound_effects_and_tactile_cues_architecture() -> None:
    """Verify that sound effects and tactile cues are fully wired and soundtracks are removed."""
    import json

    assert not (JS_DIR / 'modules' / 'bgm.js').exists(), 'bgm.js should be removed'
    assert not (STATIC_DIR / 'audio-playground.html').exists(), 'audio-playground.html should be removed'
    assert not (STATIC_DIR / 'js' / 'audio-playground.js').exists(), 'audio-playground.js should be removed'

    audio_js = (JS_DIR / 'modules' / 'audio.js').read_text(encoding='utf-8')
    state_js = (JS_DIR / 'modules' / 'state.js').read_text(encoding='utf-8')
    common_js = (JS_DIR / 'modules' / 'screens' / 'common.js').read_text(encoding='utf-8')
    index_html = INDEX_HTML.read_text(encoding='utf-8')

    # 1. audio.js exports sound effects & tactile cues only
    assert 'export function playTapSound()' in audio_js
    assert 'export function playTransitionWhoosh()' in audio_js
    assert 'export function playCardSnapSound()' in audio_js
    assert 'export function playScrubberClick()' in audio_js
    assert 'export function playSubmitTone()' in audio_js
    assert 'export function playTick(' in audio_js
    assert 'export function playBuzzer()' in audio_js
    assert 'export function playChime()' in audio_js
    assert 'export function playVictoryFanfare()' in audio_js
    assert 'export function playPinDropSound()' in audio_js
    assert 'export function playScoreRollupTick(' in audio_js
    assert 'export function toggleAudio()' in audio_js
    assert 'setBgmMood' not in audio_js
    assert 'toggleMusic' not in audio_js

    # 2. state.js wiring
    assert 'musicEnabled' not in state_js
    assert 'musicToggleBtn' not in state_js

    # 3. Markup integration
    assert 'id="music-toggle-btn"' not in index_html
    assert 'id="music-icon"' not in index_html

    # 4. Tactile audio triggers in gameplay & replay components
    assert 'playTransitionWhoosh' in common_js
    unshuffle_js = (JS_DIR / 'modules' / 'modes' / 'unshuffle.js').read_text(encoding='utf-8')
    assert 'playCardSnapSound()' in unshuffle_js
    assert 'playChime()' in unshuffle_js
    match_replay_js = (JS_DIR / 'modules' / 'components' / 'match_replay.js').read_text(encoding='utf-8')
    assert 'playScrubberClick()' in match_replay_js

    # 5. 4-file locale parity for removed music keys
    en_json = json.loads(LOCALES_DIR.joinpath('en-US.json').read_text(encoding='utf-8'))
    pt_json = json.loads(LOCALES_DIR.joinpath('pt-BR.json').read_text(encoding='utf-8'))
    en_js = (JS_DIR / 'modules' / 'locales' / 'en_US.js').read_text(encoding='utf-8')
    pt_js = (JS_DIR / 'modules' / 'locales' / 'pt_BR.js').read_text(encoding='utf-8')
    assert len(en_json) == len(pt_json)
    for k in ('music.enabled', 'music.muted', 'music.toggle_title'):
        assert k not in en_json, f'{k} should not be in en-US.json'
        assert k not in pt_json, f'{k} should not be in pt-BR.json'
        assert f'"{k}"' not in en_js, f'"{k}" should not be in en_US.js'
        assert f'"{k}"' not in pt_js, f'"{k}" should not be in pt_BR.js'


def test_match_meta_chip_tap_tooltip_support() -> None:
    """Verify that match_meta.js and leaderboard.css support mobile/touch tap tooltips for specification chips."""
    match_meta_js = (JS_DIR / 'modules' / 'components' / 'match_meta.js').read_text(encoding='utf-8')
    leaderboard_css = (STATIC_DIR / 'css' / 'components' / 'leaderboard.css').read_text(encoding='utf-8')
    index_html = INDEX_HTML.read_text(encoding='utf-8')

    # 1. Markup contains singleton tooltip container
    assert 'id="match-meta-tooltip"' in index_html
    assert 'class="match-meta-tooltip"' in index_html

    # 2. match_meta.js provides data-tooltip, data-meta-list, and tooltip trigger handlers
    assert 'data-tooltip=' in match_meta_js
    assert 'data-meta-list=' in match_meta_js
    assert 'showMatchMetaTooltip' in match_meta_js
    assert 'hideMatchMetaTooltip' in match_meta_js
    assert 'initMatchMetaTooltips' in match_meta_js

    # 3. CSS styling defines touch cursor and floating tooltip popover
    assert '.match-meta-tooltip {' in leaderboard_css
    assert '.match-meta-tooltip.visible {' in leaderboard_css
    assert '[data-theme="dark"] .match-meta-tooltip {' in leaderboard_css
    assert 'cursor: pointer;' in leaderboard_css


def test_reported_ui_hides_immich_links_and_decodes_ids_in_local_mode() -> None:
    """Verify report_modal.js and reported.js guard Immich links and format local asset IDs."""
    report_modal_js = (JS_DIR / 'modules' / 'components' / 'report_modal.js').read_text(encoding='utf-8')
    reported_js = (JS_DIR / 'modules' / 'screens' / 'reported.js').read_text(encoding='utf-8')

    assert 'state.photoProvider && state.photoProvider !== "immich"' in report_modal_js
    assert '_immichLinkEl.classList.add("hidden")' in report_modal_js

    assert 'export function formatReportedAssetId(assetId)' in reported_js
    assert 'state.photoProvider !== "local"' in reported_js
    assert 'new TextDecoder("utf-8"' in reported_js


def test_timeout_continue_and_untouched_goal_partial_credit_guards() -> None:
    """Verify Continue button & shortcut forward state.timedOut and untouched goals omit guesses on timeout."""
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    game_js = (JS_DIR / 'modules' / 'screens' / 'game.js').read_text(encoding='utf-8')
    pinpoint_js = (JS_DIR / 'modules' / 'modes' / 'pinpoint.js').read_text(encoding='utf-8')
    unshuffle_js = (JS_DIR / 'modules' / 'modes' / 'unshuffle.js').read_text(encoding='utf-8')

    # 1. app.js forwards Boolean(state.timedOut) on both click and keyboard shortcut
    assert 'submitAnswer(false)' not in app_js
    assert 'challenge.submitAnswer(false)' not in app_js
    assert 'const isTimedOut = Boolean(state.timedOut);' in app_js

    # 2. game.js coerces Boolean(fromTimeout || state.timedOut) as defense in depth
    assert 'const isTimedOut = Boolean(fromTimeout || state.timedOut);' in game_js

    # 3. Pinpoint & Unshuffle only submit date/timeline on timeout when explicitly interacted with
    assert '(!isTimedOut || state.dateGuessDirty)' in pinpoint_js
    assert '(!isTimedOut || state.unshuffleState?.timelineDirty)' in unshuffle_js


def test_deterministic_award_stats_reconstruction_and_speed_demon_rules() -> None:
    """Verify awards.js reconstructs deterministic stats for summaries & replays and enforces Speed Demon rules."""
    awards_js = (JS_DIR / 'modules' / 'summary' / 'awards.js').read_text(encoding='utf-8')
    summary_js = (JS_DIR / 'modules' / 'screens' / 'summary.js').read_text(encoding='utf-8')
    ch_summary_js = (JS_DIR / 'modules' / 'challenge' / 'summary.js').read_text(encoding='utf-8')
    unshuffle_js = (JS_DIR / 'modules' / 'modes' / 'unshuffle.js').read_text(encoding='utf-8')
    timer_js = (JS_DIR / 'modules' / 'timer.js').read_text(encoding='utf-8')

    # 1. Shared buildAwardStats helper used by both unified summary/replay and challenge summary
    assert 'export function buildAwardStats(' in awards_js
    assert 'parseRoundDurationSeconds(' in awards_js
    assert 'roundDurationSec / 2' in awards_js
    assert 'roundLength === "unlimited"' in awards_js
    assert 'buildAwardStats(' in summary_js
    assert 'buildAwardStats(' in ch_summary_js
    assert 'time_taken_seconds <= 30' not in ch_summary_js

    # 2. Unshuffle increments timedOutCount and timer resets timerTotalSeconds in unlimited mode
    assert 'state.playerStats[pRes.player_name].timedOutCount += 1' in unshuffle_js
    assert 'state.timerTotalSeconds = 0;' in timer_js


def test_pinpoint_neutral_date_placeholders_and_submit_gating() -> None:
    """Verify Pinpoint date dropdowns start on neutral Year/Month placeholders and gate Submit until selected."""
    pinpoint_js = (JS_DIR / 'modules' / 'modes' / 'pinpoint.js').read_text(encoding='utf-8')
    maps_js = (JS_DIR / 'modules' / 'maps.js').read_text(encoding='utf-8')
    game_js = (JS_DIR / 'modules' / 'screens' / 'game.js').read_text(encoding='utf-8')

    # 1. Neutral Year/Month placeholders initialized empty and refreshed on language switch
    assert 'yearPlaceholder.value = "";' in pinpoint_js
    assert 'yearPlaceholder.textContent = t("game.select_year");' in pinpoint_js
    assert 'monthPlaceholder.value = "";' in pinpoint_js
    assert 'monthPlaceholder.textContent = t("game.select_month");' in pinpoint_js
    assert 'el.dateGuessYear.value = "";' in pinpoint_js
    assert 'el.dateGuessMonth.value = keep ? String(previous) : "";' in pinpoint_js

    # 2. Submit button requires explicit Year & Month when date_mode is active
    assert 'const missingDate = needsDate && (!el.dateGuessYear?.value || !el.dateGuessMonth?.value);' in maps_js
    assert 'el.submitAnswer.title = t("game.date_required");' in maps_js
    assert 'el.submitAnswer.title = t("game.pin_and_date_required");' in maps_js

    # 3. Local question loader keeps inputs disabled during async fetch until renderQuestion resets them
    assert 'getActiveMode()?.setDisabled?.(true);' in game_js
    assert 'activeMode?.setDisabled?.(false);' in game_js

    # 4. Challenge personal reveal guards empty/untouched date & timeline guesses on timeout
    ch_reveal_js = (JS_DIR / 'modules' / 'challenge' / 'reveal.js').read_text(encoding='utf-8')
    assert 'guessed_year: hasGuessedDate ? Number(el.dateGuessYear.value) : null' in ch_reveal_js
    assert 'assigned_timeline_index: includeShuffleTimeline ? idx : null' in ch_reveal_js
    assert 'activeMode.renderReveal(el.revealUi, challengeSession.currentRevealData, true)' in ch_reveal_js

    # 5. Pinpoint year dropdown reaches back to 1826 and awards.js Path 1/Path 2 share perfectRounds logic
    assert 'const EARLIEST_YEAR = 1826;' in pinpoint_js
    assert 'if (isFullRoundPerfect)' in pinpoint_js
    awards_js = (JS_DIR / 'modules' / 'summary' / 'awards.js').read_text(encoding='utf-8')
    assert awards_js.count('if (allLocPerfect && allDatePerfect && (hasLoc || hasDate))') == 2

    # 6. api.js preserves HTTP status codes and Challenge submit computes elapsed time from timerEndTimeMs
    api_js = (JS_DIR / 'modules' / 'api.js').read_text(encoding='utf-8')
    ch_game_js = (JS_DIR / 'modules' / 'challenge' / 'game.js').read_text(encoding='utf-8')
    assert 'err.status = response.status;' in api_js
    assert 'state.timerEndTimeMs && !isTimedOut' in ch_game_js
    assert 'map._isDisposed = true;' in maps_js
    assert 'map.stop?.();' in maps_js

    # 7. applyUiConfig refreshes imperative components when startup ui-config overrides browser locale
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')
    apply_ui_block = app_js.split('function applyUiConfig(config) {')[1].split('\nlet isLobbyInitialized')[0]
    assert 'languageChanged = lang !== state.language;' in apply_ui_block
    assert 'refreshActiveScreenLanguage();' in apply_ui_block


def test_router_query_parameter_clearing_and_active_shortcuts() -> None:
    """Verify router compares full path+query, directories keep appIndex, and app.js binds only active shortcuts."""
    router_js = (JS_DIR / 'modules' / 'router.js').read_text(encoding='utf-8')
    stats_js = (JS_DIR / 'modules' / 'screens' / 'stats.js').read_text(encoding='utf-8')
    replay_js = (JS_DIR / 'modules' / 'screens' / 'replay.js').read_text(encoding='utf-8')
    app_js = (JS_DIR / 'app.js').read_text(encoding='utf-8')

    # 1. router.js tracks pathname + search and does not short-circuit on pathname alone
    assert 'window.location.pathname !== targetPath' not in router_js
    assert 'currentBrowserPath !== targetPath' in router_js
    assert 'normalizePath(window.location.pathname + window.location.search)' in router_js

    # 2. stats.js and replay.js preserve router appIndex via navigate(..., replace/silent/force)
    assert 'window.history.replaceState({ path: newPath }' not in stats_js
    assert 'window.history.replaceState({ path: newPath }' not in replay_js
    assert 'navigate(newPath, { replace: true, silent: true, force: true })' in stats_js
    assert 'navigate(newPath, { replace: true, silent: true, force: true })' in replay_js

    # 3. app.js binds only shortcuts wired by shortcuts.js (onToggleFullscreen, onTogglePhotoFullscreen)
    shortcuts_block = app_js.split('bindGlobalShortcuts({')[1].split('\n});')[0]
    assert 'onToggleFullscreen' in shortcuts_block
    assert 'onTogglePhotoFullscreen' in shortcuts_block
    for dead_cb in (
        'onSubmitAnswer',
        'onNextRound',
        'onPlayerReady',
        'onToggleAudio',
        'onToggleLanguage',
        'onReturnToLobby',
        'onRestartMatch',
        'onToggleMapLayer',
    ):
        assert dead_cb not in shortcuts_block


def test_unshuffle_cluster_hint_cleanup_spiderfy_timing_and_sticky_timer_cascade() -> None:
    """Verify cluster hint cleanup across rounds, moveend timing before fitMapToBounds, and timer cascade order."""
    unshuffle_js = (JS_DIR / 'modules' / 'modes' / 'unshuffle.js').read_text(encoding='utf-8')
    maps_js = (JS_DIR / 'modules' / 'maps.js').read_text(encoding='utf-8')
    timer_css = (STATIC_DIR / 'css' / 'components' / 'timer.css').read_text(encoding='utf-8')

    # 1. unshuffle.js cleans prior hints, hides at CLUSTER_ZOOM_MAX, and registers moveend before fitMapToBounds
    assert 'mapShell.querySelectorAll(".shuffle-cluster-hint").forEach((node) => node.remove());' in unshuffle_js
    assert 'map.getZoom() < CLUSTER_ZOOM_MAX' in unshuffle_js
    shuffle_map_block = unshuffle_js.split('function renderShuffleMap(')[1].split('function renderBatchRevealMap(')[0]
    assert shuffle_map_block.index('map.once("moveend", updateClusterSpiderfy)') < shuffle_map_block.index(
        'fitMapToBounds(map, bounds'
    )
    reveal_map_block = unshuffle_js.split('function renderBatchRevealMap(')[1]
    assert reveal_map_block.index('map.once("moveend", updateRevealSpiderfy)') < reveal_map_block.index(
        'fitMapToBounds(map, bounds'
    )

    # 2. maps.js guards disposed maps on anchor clicks (maxZoom: 18) and registers moveend before fitMapToBounds
    assert '!map._isDisposed && window.L && targetCoords.length > 0' in maps_js
    assert '{ padding: [60, 60], maxZoom: 18 }' in maps_js
    journey_block = maps_js.split('export function renderJourneyMap(')[1].split('export function fitMapToBounds(')[0]
    assert journey_block.index('mapInstance.once("moveend", triggerSpiderfy)') < journey_block.index(
        'fitMapToBounds(mapInstance, points'
    )

    # 3. timer.css places scroll-state(stuck: top) after dark-mode .timer-row so cascade applies in both themes
    assert timer_css.index('[data-theme="dark"] .timer-row {') < timer_css.index(
        '@container game-timer scroll-state(stuck: top)'
    )


def test_summary_back_navigation_history_replace_and_role_fallback() -> None:
    """Verify summary transitions replace active game history and #summary-back-btn uses role-aware fallback."""
    reveal_js = (JS_DIR / 'modules' / 'screens' / 'reveal.js').read_text(encoding='utf-8')
    setup_js = (JS_DIR / 'modules' / 'screens' / 'setup.js').read_text(encoding='utf-8')
    ch_game_js = (JS_DIR / 'modules' / 'challenge' / 'game.js').read_text(encoding='utf-8')
    summary_js = (JS_DIR / 'modules' / 'screens' / 'summary.js').read_text(encoding='utf-8')

    # 1. Local match finish replaces /game/:id rather than pushing /game/:id/summary on top of it
    assert (
        'navigate(`/game/${encodeURIComponent(state.matchId)}/summary`, { replace: true, force: true });' in reveal_js
    )

    # 2. restartSameGame replaces the active or finished match URL instead of stacking history entries
    restart_block = setup_js.split('export async function restartSameGame()')[1].split(
        'export async function handleAbandonGame'
    )[0]
    assert 'navigate(`/game/${encodeURIComponent(state.matchId)}`, { replace: true, force: true });' in restart_block

    # 3. Challenge 409 conflict summary fallback uses replace: true
    assert (
        'navigate(`/play/${encodeURIComponent(challengeSession.challengeData.capability_token)}/summary`, '
        '{ replace: true });' in ch_game_js
    )

    # 4. summary.js uses role-aware fallback and delegates click handling to app.js global [data-action='back']
    assert 'import { api, hasRole } from "../api.js";' in summary_js
    assert 'navigateBack' not in summary_js
    assert 'backBtn.setAttribute("data-fallback", isChallenge && hasRole("user") ? "/challenges" : "/");' in summary_js
    assert 'listenerAttached' not in summary_js


def test_navigation_audit_fixes_popstate_exit_play_now_and_role_ux() -> None:
    """Verify popstate history tracking, exit replace, SPA Play Now, and role-aware links/CTAs."""
    router_js = (JS_DIR / 'modules' / 'router.js').read_text(encoding='utf-8')
    setup_js = (JS_DIR / 'modules' / 'screens' / 'setup.js').read_text(encoding='utf-8')
    admin_js = (JS_DIR / 'modules' / 'admin.js').read_text(encoding='utf-8')
    formatters_js = (JS_DIR / 'modules' / 'formatters.js').read_text(encoding='utf-8')
    podium_js = (JS_DIR / 'modules' / 'summary' / 'podium.js').read_text(encoding='utf-8')
    replay_js = (JS_DIR / 'modules' / 'screens' / 'replay.js').read_text(encoding='utf-8')
    stats_js = (JS_DIR / 'modules' / 'screens' / 'stats.js').read_text(encoding='utf-8')

    # 1. router.js tracks _trackedAppIndex and drains _pendingProgrammaticPops before _onProgrammaticPop
    assert '_trackedAppIndex' in router_js
    assert '_pendingProgrammaticPops' in router_js
    assert '_onProgrammaticPop' in router_js
    assert router_js.index('if (_pendingProgrammaticPops > 0)') < router_js.index('if (_onProgrammaticPop)')
    assert 'history.pushState(event.state, "", currentPath)' not in router_js

    # 2. setup.js replaces history when abandoning a match via returnToSetup
    abandon_block = setup_js.split('export async function handleAbandonGame')[1]
    assert 'returnToSetup({ replace: true });' in abandon_block

    # 3. admin.js navigates via SPA navigate(), closes modal on Play Now, and clears stale lastMatchConfig
    assert 'import { navigate } from "./router.js";' in admin_js
    assert 'closeAdminModal();' in admin_js
    assert 'navigate(parsed.pathname + parsed.search);' in admin_js
    gen_block = admin_js.split('async function handleGenerateChallenge')[1].split('function displayShareResult')[0]
    assert 'state.lastMatchConfig = null;' in gen_block

    # 4. formatters.js and podium.js gate player-profile-link on user/creator role
    assert 'canViewProfile' in formatters_js
    assert 'canViewProfile' in podium_js

    # 5. replay.js and stats.js gate empty-state play/start CTA on creator role
    assert 'hasRole("creator")' in replay_js
    assert 'hasRole("creator")' in stats_js
