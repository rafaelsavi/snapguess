"""Automated test suite for Challenge Mode REST API, ChallengeService & Fog of War engine."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from conftest import FakeImmichClient, build_client, make_asset, seed_test_metadata
from fastapi.testclient import TestClient

from src.config import AppSettings
from src.main import create_app
from src.models import UnshuffleAnswerItem
from src.storage.challenge import deterministic_player_color


def _create_mock_assets(count: int = 25) -> list[dict]:
    """Generate mock assets with distinct coordinates and dates."""
    assets = []
    for i in range(count):
        lat = 10.0 + i * 2.0
        lng = 20.0 + i * 2.0
        year = 2020 + (i % 4)
        month = 1 + (i % 12)
        assets.append(
            make_asset(
                f'photo-{i + 1}',
                latitude=lat,
                longitude=lng,
                captured=f'{year:04d}-{month:02d}-15T12:00:00Z',
            )
        )
    return assets


def test_challenge_create_pinpoint(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    payload = {
        'creator_name': 'Host',
        'title': 'Test Pinpoint Challenge',
        'game_mode': 'pinpoint',
        'round_count': 5,
        'round_length': '1m',
        'location_mode': True,
        'date_mode': True,
        'expires_in_hours': 24,
    }

    res = client.post('/api/challenge/create', json=payload)
    assert res.status_code == 200
    data = res.json()

    assert data['challenge_id'].startswith('ch_')
    assert len(data['capability_token']) > 10
    assert data['play_url'].endswith(f'/play/{data["capability_token"]}')
    assert data['title'] == 'Test Pinpoint Challenge'
    assert data['creator_name'] == 'Host'
    assert data['rounds'] == 5
    assert data['game_mode'] == 'pinpoint'
    assert data['created_at'] is not None
    assert data['expires_at'] is not None


def test_challenge_create_auto_title_when_omitted(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    payload = {
        'creator_name': 'Alice',
        'game_mode': 'pinpoint',
        'round_count': 5,
        'round_length': '1m',
        'location_mode': True,
        'date_mode': True,
    }

    res = client.post('/api/challenge/create', json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "Alice's" in data['title']


def test_challenge_create_unshuffle(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    payload = {
        'creator_name': 'Host',
        'title': 'Shuffle Match',
        'game_mode': 'unshuffle',
        'round_count': 5,  # 5 rounds * 3 photos = 15 photos needed
        'round_length': '1m',
        'location_mode': True,
        'date_mode': True,
    }

    res = client.post('/api/challenge/create', json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data['rounds'] == 5
    assert data['game_mode'] == 'unshuffle'


def test_challenge_create_insufficient_photos(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(3))
    client = build_client(tmp_path, immich)

    payload = {
        'creator_name': 'Host',
        'game_mode': 'pinpoint',
        'round_count': 5,  # Needs 5, only 3 available
    }

    res = client.post('/api/challenge/create', json=payload)
    assert res.status_code == 400
    assert 'Insufficient eligible photos' in res.json()['detail']


def test_challenge_detail_public_endpoint(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    # 1. Create challenge
    create_res = client.post(
        '/api/challenge/create',
        json={
            'creator_name': 'Host',
            'title': 'Public View Test',
            'game_mode': 'pinpoint',
            'round_count': 5,
        },
    )
    token = create_res.json()['capability_token']

    # 2. Query public detail
    detail_res = client.get(f'/play/api/{token}')
    assert detail_res.status_code == 200
    detail = detail_res.json()

    assert detail['title'] == 'Public View Test'
    assert detail['creator_name'] == 'Host'
    assert detail['rounds'] == 5
    assert detail['game_mode'] == 'pinpoint'
    assert detail['total_participants'] == 0

    # 3. Non-existent token returns 404
    not_found = client.get('/play/api/invalid-token-123')
    assert not_found.status_code == 404


def test_challenge_start_and_deduplicated_resumption(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 5},
    )
    token = create_res.json()['capability_token']

    # 1. Start new session
    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'Bob'})
    assert start_res.status_code == 200
    s_data = start_res.json()

    assert s_data['player_name'] == 'Bob'
    assert s_data['current_round'] == 0
    assert s_data['total_rounds'] == 5
    assert s_data['is_resumed'] is False
    session_token = s_data['session_token']

    # 2. Starting again with same player name WITH valid X-Player-Token resumes same session
    resume_res = client.post(
        f'/play/api/{token}/start',
        json={'player_name': '  bob  '},
        headers={'X-Player-Token': session_token},
    )
    assert resume_res.status_code == 200
    r_data = resume_res.json()
    assert r_data['session_token'] == session_token

    # 3. Attempting to start as 'Bob' WITHOUT X-Player-Token or with wrong token returns 409 Conflict
    hijack_no_token = client.post(f'/play/api/{token}/start', json={'player_name': 'Bob'})
    assert hijack_no_token.status_code == 409
    assert 'already taken' in hijack_no_token.json()['detail'].lower()
    assert 'session_token' not in hijack_no_token.json()

    hijack_wrong_token = client.post(
        f'/play/api/{token}/start',
        json={'player_name': 'BOB'},
        headers={'X-Player-Token': 'forged_token_value'},
    )
    assert hijack_wrong_token.status_code == 409


def test_challenge_start_prevents_completed_replay_token_theft(tmp_path: Path) -> None:
    """Verify an attacker cannot steal a finisher's session_token via POST /start to bypass Fog of War."""
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 3, 'date_mode': False},
    )
    token = create_res.json()['capability_token']

    # Alice joins and finishes all 3 rounds
    alice_start = client.post(f'/play/api/{token}/start', json={'player_name': 'Alice'}).json()
    alice_token = alice_start['session_token']
    for r in range(3):
        client.post(
            f'/play/api/{token}/answer',
            headers={'X-Player-Token': alice_token},
            json={
                'round_index': r,
                'pinpoint': {'guessed_latitude': 10.0, 'guessed_longitude': 20.0},
                'time_taken_seconds': 5.0,
            },
        )

    # Challenge is still active: unauthenticated replay access is blocked by Fog of War (403)
    assert client.get(f'/play/api/{token}/replay').status_code == 403

    # Attacker tries to claim 'Alice' via POST /start without Alice's token -> 409 Conflict
    steal_attempt = client.post(f'/play/api/{token}/start', json={'player_name': 'alice'})
    assert steal_attempt.status_code == 409
    assert 'session_token' not in steal_attempt.json()

    # Alice herself can still view the replay using her legitimate session token
    alice_replay = client.get(f'/play/api/{token}/replay', headers={'X-Player-Token': alice_token})
    assert alice_replay.status_code == 200


def test_challenge_map_bounds_uses_candidate_pool_without_answer_spoilers(tmp_path: Path) -> None:
    """Verify challenge map_bounds uses the broader candidate pool with padded 2-decimal bounds."""
    assets = [
        make_asset(
            f'paris-{i}',
            latitude=48.810123 + i * 0.015,
            longitude=2.250456 + i * 0.02,
            captured=f'2024-06-{(i % 28) + 1:02d}T12:00:00Z',
        )
        for i in range(15)
    ]
    immich = FakeImmichClient(assets)
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 3, 'location_mode': True},
    )
    assert create_res.status_code == 200
    token = create_res.json()['capability_token']

    detail = client.get(f'/play/api/{token}').json()
    bounds = detail['map_bounds']
    assert bounds is not None

    # Bounds are quantized to 2 decimals and strictly wider than every selected answer coordinate
    assert round(bounds['min_lat'], 2) == bounds['min_lat']
    assert round(bounds['max_lat'], 2) == bounds['max_lat']
    assert round(bounds['min_lng'], 2) == bounds['min_lng']
    assert round(bounds['max_lng'], 2) == bounds['max_lng']

    ch_record = client.app.state.challenge_store.get_challenge_by_token(token)
    assert ch_record is not None
    for aid in ch_record['asset_ids']:
        ans = client.app.state.metadata_store.get_asset_answer(aid)
        assert ans is not None and ans.latitude is not None and ans.longitude is not None
        assert bounds['min_lat'] < ans.latitude < bounds['max_lat']
        assert bounds['min_lng'] < ans.longitude < bounds['max_lng']


def test_challenge_creation_records_times_played_and_rotates_unplayed_assets(tmp_path: Path) -> None:
    """Verify creating back-to-back challenges increments times_played and selects unplayed photos first."""
    assets = [
        make_asset(
            f'rot-{i}',
            latitude=35.0 + i * 0.5,
            longitude=135.0 + i * 0.5,
            captured=f'2024-03-{(i % 20) + 1:02d}T12:00:00Z',
        )
        for i in range(6)
    ]
    immich = FakeImmichClient(assets)
    client = build_client(tmp_path, immich)

    res1 = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 3},
    )
    assert res1.status_code == 200
    ch1 = client.app.state.challenge_store.get_challenge_by_token(res1.json()['capability_token'])
    assert ch1 is not None
    first_ids = set(ch1['asset_ids'])
    assert len(first_ids) == 3

    for aid in first_ids:
        row = client.app.state.metadata_store.db.fetch_one(
            'SELECT times_played, last_played_at FROM assets WHERE id = ?',
            (aid,),
        )
        assert row is not None
        assert row['times_played'] == 1
        assert row['last_played_at'] is not None

    # Second 3-round challenge from the 6-photo pool MUST draw the 3 remaining unplayed photos
    res2 = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 3},
    )
    assert res2.status_code == 200
    ch2 = client.app.state.challenge_store.get_challenge_by_token(res2.json()['capability_token'])
    assert ch2 is not None
    second_ids = set(ch2['asset_ids'])
    assert len(second_ids) == 3
    assert first_ids.isdisjoint(second_ids)


def test_challenge_question_sequencing_and_security(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 5},
    )
    token = create_res.json()['capability_token']

    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'Charlie'})
    p_token = start_res.json()['session_token']

    # 1. Valid request for round 0
    q0_res = client.get(
        f'/play/api/{token}/question/0',
        headers={'X-Player-Token': p_token},
    )
    assert q0_res.status_code == 200
    q0 = q0_res.json()
    assert q0['round_index'] == 0
    assert q0['total_rounds'] == 5
    assert 'media_url' in q0
    assert 'actual_latitude' not in q0
    assert 'actual_date' not in q0

    # 2. Skipping ahead to round 1 without answering round 0 -> 400 Bad Request
    q1_res = client.get(
        f'/play/api/{token}/question/1',
        headers={'X-Player-Token': p_token},
    )
    assert q1_res.status_code == 400
    assert 'Must complete round 0 first' in q1_res.json()['detail']

    # 3. Invalid session token -> 401 Unauthorized
    bad_token_res = client.get(
        f'/play/api/{token}/question/0',
        headers={'X-Player-Token': 'wrong_token'},
    )
    assert bad_token_res.status_code == 401


def test_challenge_answer_pinpoint_and_personal_reveal(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 5},
    )
    token = create_res.json()['capability_token']

    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'Dave'})
    p_token = start_res.json()['session_token']

    # Get question 0 first
    q0_res = client.get(
        f'/play/api/{token}/question/0',
        headers={'X-Player-Token': p_token},
    )
    assert q0_res.status_code == 200
    q0 = q0_res.json()
    asset = client.app.state.metadata_store.get_asset_answer(q0['asset_id'])
    assert asset is not None

    # Submit round 0 with exact coordinates and date
    ans0_res = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 0,
            'pinpoint': {
                'guessed_latitude': asset.latitude,
                'guessed_longitude': asset.longitude,
                'guessed_year': asset.capture_date.year,
                'guessed_month': asset.capture_date.month,
            },
            'time_taken_seconds': 9.2,
        },
    )
    assert ans0_res.status_code == 200
    ans0 = ans0_res.json()

    assert ans0['round_index'] == 0
    assert ans0['round_score'] == 200
    assert ans0['location_score'] == 100
    assert ans0['date_score'] == 100
    assert ans0['pinpoint_deviation'] is not None
    assert ans0['pinpoint_deviation']['distance_km'] == 0.0
    assert ans0['pinpoint_deviation']['date_diff_days'] == 0
    assert ans0['pinpoint_deviation']['date_diff_months'] == 0
    assert ans0['pinpoint_deviation']['date_diff_years_part'] == 0
    assert ans0['pinpoint_deviation']['date_diff_months_part'] == 0
    assert ans0['pinpoint_deviation']['date_diff_days_part'] == 0

    # Personal reveal returns true coordinates/dates
    assert ans0['pinpoint_reveal'] is not None
    assert ans0['pinpoint_reveal']['actual_latitude'] == asset.latitude
    assert ans0['pinpoint_reveal']['actual_longitude'] == asset.longitude
    assert ans0['pinpoint_reveal']['actual_year'] == asset.capture_date.year
    assert ans0['is_game_over'] is False

    # Now round 1 question can be retrieved
    q1_res = client.get(
        f'/play/api/{token}/question/1',
        headers={'X-Player-Token': p_token},
    )
    assert q1_res.status_code == 200

    # Submit rounds 1, 2, 3
    for r in range(1, 4):
        client.post(
            f'/play/api/{token}/answer',
            headers={'X-Player-Token': p_token},
            json={
                'round_index': r,
                'pinpoint': {
                    'guessed_latitude': 12.0,
                    'guessed_longitude': 22.0,
                    'guessed_year': 2021,
                    'guessed_month': 2,
                },
                'time_taken_seconds': 7.0,
            },
        )

    # Submit round 4 (final round)
    ans4_res = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 4,
            'pinpoint': {
                'guessed_latitude': 14.0,
                'guessed_longitude': 24.0,
                'guessed_year': 2022,
                'guessed_month': 3,
            },
            'time_taken_seconds': 6.5,
        },
    )
    assert ans4_res.status_code == 200
    ans4 = ans4_res.json()
    assert ans4['round_index'] == 4
    assert ans4['is_game_over'] is True
    assert ans4['total_score'] >= ans4['round_score']

    # Further question requests after completion return 409 Conflict
    conflict_q = client.get(
        f'/play/api/{token}/question/4',
        headers={'X-Player-Token': p_token},
    )
    assert conflict_q.status_code == 409


def test_challenge_answer_unshuffle(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'unshuffle', 'round_count': 5},
    )
    token = create_res.json()['capability_token']

    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'Emma'})
    p_token = start_res.json()['session_token']

    # Get question 0
    q0_res = client.get(
        f'/play/api/{token}/question/0',
        headers={'X-Player-Token': p_token},
    )
    assert q0_res.status_code == 200
    q0 = q0_res.json()
    assert len(q0['batch_photos']) == 3
    assert len(q0['batch_pins']) == 3

    p_ids = [p['photo_id'] for p in q0['batch_photos']]
    pin_ids = [pin['pin_id'] for pin in q0['batch_pins']]

    # Submit answers for round 0
    ans_res = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 0,
            'unshuffle': [
                UnshuffleAnswerItem(
                    photo_id=p_ids[0],
                    assigned_pin_id=pin_ids[0],
                    assigned_timeline_index=0,
                ).model_dump(),
                UnshuffleAnswerItem(
                    photo_id=p_ids[1],
                    assigned_pin_id=pin_ids[1],
                    assigned_timeline_index=1,
                ).model_dump(),
                UnshuffleAnswerItem(
                    photo_id=p_ids[2],
                    assigned_pin_id=pin_ids[2],
                    assigned_timeline_index=2,
                ).model_dump(),
            ],
            'time_taken_seconds': 14.0,
        },
    )
    assert ans_res.status_code == 200
    ans = ans_res.json()
    assert ans['game_mode'] == 'unshuffle'
    assert ans['batch_reveal'] is not None
    assert len(ans['batch_reveal']) == 3
    assert ans['is_game_over'] is False

    # Check leaderboard round_history contains batch_reveal
    lb_res = client.get(
        f'/play/api/{token}/leaderboard',
        headers={'X-Player-Token': p_token},
    )
    assert lb_res.status_code == 200
    lb_data = lb_res.json()
    assert lb_data['game_mode'] == 'unshuffle'
    assert lb_data['location_mode'] is True
    assert lb_data['date_mode'] is True
    assert len(lb_data['round_history']) == 1
    r0_hist = lb_data['round_history'][0]
    assert r0_hist['round_number'] == 1
    assert 'batch_reveal' in r0_hist
    assert len(r0_hist['batch_reveal']) == 3
    pins = [item['true_pin_id'] for item in r0_hist['batch_reveal']]
    assert sorted(pins) == ['A', 'B', 'C']


def test_challenge_timer_grace_window(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 5, 'round_length': '30s'},
    )
    token = create_res.json()['capability_token']

    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'SlowPlayer'})
    p_token = start_res.json()['session_token']

    # 30s round length + 5s grace = 35s max. Submitting with 40s should mark timed_out = True
    ans_res = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 0,
            'guessed_latitude': 10.0,
            'guessed_longitude': 20.0,
            'guessed_year': 2020,
            'guessed_month': 1,
            'time_taken_seconds': 40.0,
            'timed_out': False,
        },
    )
    assert ans_res.status_code == 200
    assert ans_res.json()['timed_out'] is True

    # Check that leaderboard round_guesses for opponents also exposes timed_out
    lead_res = client.get(f'/play/api/{token}/leaderboard', headers={'X-Player-Token': p_token})
    assert lead_res.status_code == 200
    guesses = lead_res.json()['round_guesses']
    assert len(guesses) == 1
    assert guesses[0]['timed_out'] is True


def test_challenge_fog_of_war_leaderboard_route(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 5},
    )
    token = create_res.json()['capability_token']

    # Player 1 finishes round 0
    s1 = client.post(f'/play/api/{token}/start', json={'player_name': 'Player1'}).json()
    t1 = s1['session_token']
    client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': t1},
        json={
            'round_index': 0,
            'guessed_latitude': 10.0,
            'guessed_longitude': 20.0,
            'guessed_year': 2020,
            'guessed_month': 1,
            'time_taken_seconds': 5.0,
        },
    )

    # Player 2 finishes round 0 and round 1
    s2 = client.post(f'/play/api/{token}/start', json={'player_name': 'Player2'}).json()
    t2 = s2['session_token']
    client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': t2},
        json={
            'round_index': 0,
            'guessed_latitude': 10.0,
            'guessed_longitude': 20.0,
            'guessed_year': 2020,
            'guessed_month': 1,
            'time_taken_seconds': 4.0,
        },
    )
    client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': t2},
        json={
            'round_index': 1,
            'guessed_latitude': 12.0,
            'guessed_longitude': 22.0,
            'guessed_year': 2021,
            'guessed_month': 2,
            'time_taken_seconds': 4.0,
        },
    )

    # Player 1 queries leaderboard with Player 1's token (completed round 0, currently on round 1)
    # Fog of war: Player 1 should ONLY see guesses for round 0!
    lb_res_p1 = client.get(
        f'/play/api/{token}/leaderboard',
        headers={'X-Player-Token': t1},
    )
    assert lb_res_p1.status_code == 200
    lb_p1 = lb_res_p1.json()

    assert lb_p1['up_to_round'] == 0
    assert len(lb_p1['leaderboard']) == 2
    assert len(lb_p1['round_history']) == 1
    # All returned round guesses must be round_index <= 0
    for g in lb_p1['round_guesses']:
        assert g['round_index'] <= 0

    # Player 1 now completes round 1
    client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': t1},
        json={
            'round_index': 1,
            'guessed_latitude': 12.0,
            'guessed_longitude': 22.0,
            'guessed_year': 2021,
            'guessed_month': 2,
            'time_taken_seconds': 5.0,
        },
    )

    # Player 1 queries leaderboard again: now sees up to round 1
    lb_res_p1_r1 = client.get(
        f'/play/api/{token}/leaderboard',
        headers={'X-Player-Token': t1},
    )
    lb_p1_r1 = lb_res_p1_r1.json()
    assert lb_p1_r1['up_to_round'] == 1
    assert len(lb_p1_r1['round_history']) == 2
    round_indices = {g['round_index'] for g in lb_p1_r1['round_guesses']}
    assert 1 in round_indices

    # Unauthenticated / anonymous caller on active challenge:
    # Fog of War MUST conceal round_guesses and round_history (no secret coordinates/dates leaked)
    # but still provide player standings list for the Challenges Hub drawer.
    lb_res_anon = client.get(f'/play/api/{token}/leaderboard')
    assert lb_res_anon.status_code == 200
    lb_anon = lb_res_anon.json()
    assert lb_anon['round_guesses'] == [], 'Active challenge round guesses must be empty for anonymous callers'
    assert lb_anon['round_history'] == [], 'Active challenge round history must be empty for anonymous callers'
    assert lb_anon['is_game_over'] is False
    assert len(lb_anon['leaderboard']) == 2, 'Leaderboard standings should remain accessible for Challenges Hub'


def test_media_proxy_authorization_for_challenge_assets(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    # 1. Challenge asset should be accessible
    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 5},
    )
    token = create_res.json()['capability_token']
    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'Alice'}).json()

    q0 = client.get(
        f'/play/api/{token}/question/0',
        headers={'X-Player-Token': start_res['session_token']},
    ).json()

    media_res = client.get(q0['media_url'])
    assert media_res.status_code == 200

    # 2. Completely unknown random asset returns 404
    unknown_res = client.get('/api/media/unknown-nonexistent-photo-id')
    assert unknown_res.status_code == 404


def test_challenge_expired_and_deactivated_returns_404(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Admin', 'game_mode': 'pinpoint', 'round_count': 5, 'expires_in_hours': 1},
    )
    token = create_res.json()['capability_token']
    ch_id = create_res.json()['challenge_id']

    # Backdate expiration in DB
    db_mgr = client.app.state.leaderboard_db_manager
    past_iso = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    with db_mgr.connection() as conn:
        conn.execute('UPDATE challenges SET expires_at = ? WHERE challenge_id = ?', (past_iso, ch_id))

    # Gameplay endpoints should return 404 for expired challenge,
    # but metadata/standings remain accessible with is_active=False
    detail_res = client.get(f'/play/api/{token}')
    assert detail_res.status_code == 200
    assert detail_res.json()['is_active'] is False
    assert client.post(f'/play/api/{token}/start', json={'player_name': 'Test'}).status_code == 404
    assert client.get(f'/play/api/{token}/question/0', headers={'X-Player-Token': 'tok'}).status_code == 404
    assert (
        client.post(
            f'/play/api/{token}/answer',
            headers={'X-Player-Token': 'tok'},
            json={'round_index': 0, 'time_taken_seconds': 1.0},
        ).status_code
        == 404
    )
    exp_lb_res = client.get(f'/play/api/{token}/leaderboard')
    assert exp_lb_res.status_code == 200
    assert exp_lb_res.json()['challenge_id'] == ch_id
    assert exp_lb_res.json()['is_game_over'] is True

    # Non-existent token still returns 404
    assert client.get('/api/challenge/invalid_non_existent_token/leaderboard').status_code == 404


def test_challenge_list_and_deactivate_endpoints(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    # 1. Create two challenges (one pinpoint, one shuffle)
    c1 = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host1', 'title': 'First Challenge', 'game_mode': 'pinpoint', 'round_count': 5},
    ).json()

    c2 = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host2', 'title': 'Shuffle Match', 'game_mode': 'unshuffle', 'round_count': 3},
    ).json()

    # 2. Add player to c1 to test participant count
    client.post(f'/play/api/{c1["capability_token"]}/start', json={'player_name': 'PlayerA'})

    # 3. Call GET /api/challenge/list
    list_res = client.get('/api/challenge/list')
    assert list_res.status_code == 200
    data = list_res.json()
    assert 'challenges' in data
    challenges = data['challenges']
    assert len(challenges) >= 2

    # Check first item (c2 was created last so appears first)
    c2_item = next(c for c in challenges if c['challenge_id'] == c2['challenge_id'])
    assert c2_item['title'] == 'Shuffle Match'
    assert c2_item['game_mode'] == 'unshuffle'
    assert c2_item['rounds'] == 3
    assert c2_item['is_active'] is True
    assert c2_item['total_participants'] == 0

    c1_item = next(c for c in challenges if c['challenge_id'] == c1['challenge_id'])
    assert c1_item['title'] == 'First Challenge'
    assert c1_item['game_mode'] == 'pinpoint'
    assert c1_item['rounds'] == 5
    assert c1_item['total_participants'] == 1
    assert isinstance(c1_item['libraries'], list)
    assert c1_item['location_mode'] is True
    assert c1_item['date_mode'] is True
    assert isinstance(c1_item['config'], dict)

    # 4. Deactivate c1
    deact_res = client.post(f'/api/challenge/{c1["challenge_id"]}/deactivate')
    assert deact_res.status_code == 200
    assert deact_res.json()['success'] is True
    assert deact_res.json()['challenge_id'] == c1['challenge_id']

    # 5. Verify c1 is now inactive in list
    list_res2 = client.get('/api/challenge/list')
    challenges2 = list_res2.json()['challenges']
    c1_updated = next(c for c in challenges2 if c['challenge_id'] == c1['challenge_id'])
    assert c1_updated['is_active'] is False

    # 6. Verify accessing c1 gameplay returns 404, but detail shows inactive and standings/leaderboard returns 200
    detail_res2 = client.get(f'/play/api/{c1["capability_token"]}')
    assert detail_res2.status_code == 200
    assert detail_res2.json()['is_active'] is False
    c1_token = c1['capability_token']
    assert client.post(f'/play/api/{c1_token}/start', json={'player_name': 'Test'}).status_code == 404
    deact_lb_res = client.get(f'/play/api/{c1_token}/leaderboard')
    assert deact_lb_res.status_code == 200
    assert len(deact_lb_res.json()['leaderboard']) == 1
    assert deact_lb_res.json()['leaderboard'][0]['player_name'] == 'PlayerA'
    assert deact_lb_res.json()['is_game_over'] is True

    # 7. Deactivating non-existent challenge returns 404
    bad_res = client.post('/api/challenge/non_existent_id/deactivate')
    assert bad_res.status_code == 404


def test_challenge_answer_invalid_round_index_returns_400(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    # Create 3-round pinpoint challenge
    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 3},
    )
    token = create_res.json()['capability_token']

    # Start player
    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'Tester'})
    p_token = start_res.json()['session_token']

    # Question for round 99 returns 400
    q_res = client.get(
        f'/play/api/{token}/question/99',
        headers={'X-Player-Token': p_token},
    )
    assert q_res.status_code == 400

    # Answer for round 99 returns 400
    ans_res = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 99,
            'guessed_latitude': 10.0,
            'guessed_longitude': 20.0,
            'guessed_year': 2022,
            'guessed_month': 5,
            'time_taken_seconds': 5.0,
        },
    )
    assert ans_res.status_code == 400


def test_challenge_individual_player_colors_api(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    # 1. Create challenge
    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 3},
    )
    token = create_res.json()['capability_token']

    # Initial detail has empty participants
    detail0 = client.get(f'/play/api/{token}').json()
    assert detail0['total_participants'] == 0
    assert detail0['participants'] == []

    # 2. Player 1 starts
    p1_res = client.post(f'/play/api/{token}/start', json={'player_name': 'Alice'}).json()
    assert p1_res['player_name'] == 'Alice'
    assert p1_res['participant_index'] == 0
    assert p1_res['participants'] == ['Alice']

    # Detail now reflects Player 1
    detail1 = client.get(f'/play/api/{token}').json()
    assert detail1['total_participants'] == 1
    assert detail1['participants'] == ['Alice']

    # 3. Player 2 starts
    p2_res = client.post(f'/play/api/{token}/start', json={'player_name': 'Bob'}).json()
    assert p2_res['player_name'] == 'Bob'
    assert p2_res['participant_index'] == 1
    assert p2_res['participants'] == ['Alice', 'Bob']

    # Deterministic colors are distinct
    assert deterministic_player_color('Alice') != deterministic_player_color('Bob')

    # 4. Player 1 submits answer for round 0
    ans_res = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p1_res['session_token']},
        json={
            'round_index': 0,
            'guessed_latitude': 10.0,
            'guessed_longitude': 20.0,
            'guessed_year': 2022,
            'guessed_month': 5,
            'time_taken_seconds': 5.0,
        },
    )
    assert ans_res.status_code == 200

    # 5. Leaderboard returns entries and round guesses
    lb_res = client.get(f'/play/api/{token}/leaderboard', headers={'X-Player-Token': p1_res['session_token']})
    assert lb_res.status_code == 200
    lb_data = lb_res.json()
    alice_entry = next(e for e in lb_data['leaderboard'] if e['player_name'] == 'Alice')
    bob_entry = next(e for e in lb_data['leaderboard'] if e['player_name'] == 'Bob')
    assert alice_entry['player_name'] == 'Alice'
    assert bob_entry['player_name'] == 'Bob'

    assert len(lb_data['round_guesses']) >= 1
    assert lb_data['round_guesses'][0]['player_name'] == 'Alice'


def test_challenge_unshuffle_opponent_guesses_retrieval(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    # 1. Create Unshuffle Challenge
    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'unshuffle', 'round_count': 3},
    )
    assert create_res.status_code == 200
    token = create_res.json()['capability_token']

    # 2. Host and Bob start challenge
    host_start = client.post(f'/play/api/{token}/start', json={'player_name': 'Host'}).json()
    bob_start = client.post(f'/play/api/{token}/start', json={'player_name': 'Bob'}).json()

    host_token = host_start['session_token']
    bob_token = bob_start['session_token']

    # 3. Fetch round 0 question to get batch photo and pin IDs
    q0_res = client.get(
        f'/play/api/{token}/question/0',
        headers={'X-Player-Token': host_token},
    )
    assert q0_res.status_code == 200
    q0 = q0_res.json()
    photo_ids = [p['photo_id'] for p in q0['batch_photos']]
    pin_ids = [pin['pin_id'] for pin in q0['batch_pins']]
    assert len(photo_ids) == 3
    assert len(pin_ids) == 3

    # 4. Host submits round 0
    ans_host = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': host_token},
        json={
            'round_index': 0,
            'unshuffle': [
                {'photo_id': photo_ids[0], 'assigned_pin_id': pin_ids[0], 'assigned_timeline_index': 0},
                {'photo_id': photo_ids[1], 'assigned_pin_id': pin_ids[1], 'assigned_timeline_index': 1},
                {'photo_id': photo_ids[2], 'assigned_pin_id': pin_ids[2], 'assigned_timeline_index': 2},
            ],
            'time_taken_seconds': 10.0,
        },
    )
    assert ans_host.status_code == 200

    # 5. Bob submits round 0 with different assignments
    ans_bob = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': bob_token},
        json={
            'round_index': 0,
            'unshuffle': [
                {'photo_id': photo_ids[0], 'assigned_pin_id': pin_ids[1], 'assigned_timeline_index': 2},
                {'photo_id': photo_ids[1], 'assigned_pin_id': pin_ids[2], 'assigned_timeline_index': 0},
                {'photo_id': photo_ids[2], 'assigned_pin_id': pin_ids[0], 'assigned_timeline_index': 1},
            ],
            'time_taken_seconds': 12.0,
        },
    )
    assert ans_bob.status_code == 200

    # 6. Bob queries leaderboard to observe Host's guesses
    lb_res = client.get(
        f'/play/api/{token}/leaderboard',
        headers={'X-Player-Token': bob_token},
    )
    assert lb_res.status_code == 200
    lb_data = lb_res.json()
    assert lb_data['game_mode'] == 'unshuffle'

    # Verify round_guesses contains both players' 3 photo guesses each (total 6)
    round_guesses = lb_data['round_guesses']
    assert len(round_guesses) == 6

    host_guesses = [g for g in round_guesses if g['player_name'] == 'Host']
    bob_guesses = [g for g in round_guesses if g['player_name'] == 'Bob']
    assert len(host_guesses) == 3
    assert len(bob_guesses) == 3

    # Check Host's assigned pins and timeline indexes are accurately preserved
    host_map = {g['unshuffle']['asset_id']: g['unshuffle'] for g in host_guesses}
    assert host_map[photo_ids[0]]['assigned_pin_id'] == pin_ids[0]
    assert host_map[photo_ids[0]]['assigned_timeline_index'] == 0
    assert host_map[photo_ids[1]]['assigned_pin_id'] == pin_ids[1]
    assert host_map[photo_ids[1]]['assigned_timeline_index'] == 1
    assert host_map[photo_ids[2]]['assigned_pin_id'] == pin_ids[2]
    assert host_map[photo_ids[2]]['assigned_timeline_index'] == 2

    # Check Bob's assigned pins and timeline indexes are accurately preserved
    bob_map = {g['unshuffle']['asset_id']: g['unshuffle'] for g in bob_guesses}
    assert bob_map[photo_ids[0]]['assigned_pin_id'] == pin_ids[1]
    assert bob_map[photo_ids[0]]['assigned_timeline_index'] == 2
    assert bob_map[photo_ids[1]]['assigned_pin_id'] == pin_ids[2]
    assert bob_map[photo_ids[1]]['assigned_timeline_index'] == 0
    assert bob_map[photo_ids[2]]['assigned_pin_id'] == pin_ids[0]
    assert bob_map[photo_ids[2]]['assigned_timeline_index'] == 1


def test_challenge_standings_completion_status_for_in_progress_viewer(tmp_path: Path) -> None:
    """Verify that an in-progress player (e.g. at round 0) sees actual completion status of finished players."""
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    # 1. Create a 3-round challenge
    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 3, 'round_length': 'unlimited'},
    )
    token = create_res.json()['capability_token']

    # 2. Player 1 joins and completes all 3 rounds
    p1_join = client.post(f'/play/api/{token}/start', json={'player_name': 'Player1'}).json()
    t1 = p1_join['session_token']
    for r in range(3):
        client.post(
            f'/play/api/{token}/answer',
            headers={'X-Player-Token': t1},
            json={'round_index': r, 'guessed_latitude': 10.0, 'guessed_longitude': 10.0, 'time_taken_seconds': 5.0},
        )

    # 3. Player 2 joins and completes all 3 rounds
    p2_join = client.post(f'/play/api/{token}/start', json={'player_name': 'Player2'}).json()
    t2 = p2_join['session_token']
    for r in range(3):
        client.post(
            f'/play/api/{token}/answer',
            headers={'X-Player-Token': t2},
            json={'round_index': r, 'guessed_latitude': 10.0, 'guessed_longitude': 10.0, 'time_taken_seconds': 6.0},
        )

    # 4. Player 3 joins but has not answered any rounds (current_round = 0)
    p3_join = client.post(f'/play/api/{token}/start', json={'player_name': 'Player3'}).json()
    t3 = p3_join['session_token']

    # 5. Player 3 queries leaderboard:
    # Player 1 and Player 2 MUST be reported with completed_rounds=3 and is_finished=True
    # Player 3 MUST be reported with completed_rounds=0 and is_finished=False
    lb_res = client.get(f'/play/api/{token}/leaderboard', headers={'X-Player-Token': t3})
    assert lb_res.status_code == 200
    lb = lb_res.json()
    assert lb['is_game_over'] is False
    assert len(lb['leaderboard']) == 3

    p_map = {p['player_name']: p for p in lb['leaderboard']}
    assert p_map['Player1']['is_finished'] is True
    assert p_map['Player1']['completed_rounds'] == 3
    assert p_map['Player2']['is_finished'] is True
    assert p_map['Player2']['completed_rounds'] == 3
    assert p_map['Player3']['is_finished'] is False
    assert p_map['Player3']['completed_rounds'] == 0
    # No winner crowned during in-progress match
    assert p_map['Player1']['is_winner'] is False
    assert p_map['Player2']['is_winner'] is False
    assert p_map['Player3']['is_winner'] is False


def test_challenge_unshuffle_timeout(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'unshuffle', 'round_count': 3},
    )
    assert create_res.status_code == 200
    token = create_res.json()['capability_token']

    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'ShufflePlayer'})
    p_token = start_res.json()['session_token']

    # Submit empty answers with timed_out=True
    ans_res = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 0,
            'unshuffle_answers': [],
            'time_taken_seconds': 60.0,
            'timed_out': True,
        },
    )
    assert ans_res.status_code == 200
    ans = ans_res.json()
    assert ans['timed_out'] is True
    assert ans['round_score'] == 0

    # Verify leaderboard exposes timed_out
    lead_res = client.get(f'/play/api/{token}/leaderboard', headers={'X-Player-Token': p_token})
    assert lead_res.status_code == 200
    guesses = lead_res.json()['round_guesses']
    assert len(guesses) == 3  # 3 photos in round 0
    assert all(g['timed_out'] is True for g in guesses)


def test_play_media_scoped_and_flagging(tmp_path: Path) -> None:
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 3},
    )
    assert create_res.status_code == 200
    c_data = create_res.json()
    token = c_data['capability_token']

    # 1. Fetch round question to get asset_id and verify media_url points to /play/media/...
    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'MediaTester'})
    p_token = start_res.json()['session_token']

    q_res = client.get(f'/play/api/{token}/question/0', headers={'X-Player-Token': p_token})
    assert q_res.status_code == 200
    q_data = q_res.json()
    valid_asset_id = q_data['asset_id']
    assert q_data['media_url'] == f'/play/media/{token}/{valid_asset_id}'

    # 2. Fetch scoped media for valid asset
    media_res = client.get(f'/play/media/{token}/{valid_asset_id}')
    assert media_res.status_code == 200
    assert media_res.headers['content-type'] == 'image/jpeg'

    # 3. Fetch media with unknown/unrelated asset -> 404
    media_fail = client.get(f'/play/media/{token}/random-unknown-asset-id')
    assert media_fail.status_code == 404

    # 4. Fetch media with invalid token -> 404
    token_fail = client.get(f'/play/media/invalid-token/{valid_asset_id}')
    assert token_fail.status_code == 404

    # 5. Flag asset without X-Player-Token or with invalid token -> 401 Unauthorized
    unauth_flag = client.post(
        f'/play/api/{token}/flag',
        json={'asset_id': valid_asset_id, 'flag_coordinates': True},
    )
    assert unauth_flag.status_code == 401

    bad_tok_flag = client.post(
        f'/play/api/{token}/flag',
        headers={'X-Player-Token': 'forged-token'},
        json={'asset_id': valid_asset_id, 'flag_coordinates': True},
    )
    assert bad_tok_flag.status_code == 401

    # 6. Flag asset via challenge endpoint (/play/api/{token}/flag) with valid session token
    #    Even if a spoofed reported_by is sent in payload, server enforces session['player_name'].
    flag_res = client.post(
        f'/play/api/{token}/flag',
        headers={'X-Player-Token': p_token},
        json={
            'asset_id': valid_asset_id,
            'flag_coordinates': True,
            'flag_date': False,
            'other': 'GPS seems off by 50km',
            'reported_by': 'SpoofedReporter',
        },
    )
    assert flag_res.status_code == 200
    assert flag_res.json()['success'] is True
    assert flag_res.json()['reported_by'] == 'MediaTester'

    # 7. Flag unknown asset via challenge endpoint -> 404
    flag_fail = client.post(
        f'/play/api/{token}/flag',
        headers={'X-Player-Token': p_token},
        json={
            'asset_id': 'unknown-asset-id',
            'flag_coordinates': True,
        },
    )
    assert flag_fail.status_code == 404


def test_flagging_and_ui_config_redact_immich_url_for_non_creators(tmp_path: Path) -> None:
    """Verify Guests and non-Creator Users never receive private Immich URLs and cannot flag unplayed assets."""
    from starlette.testclient import TestClient

    from src.config import AppSettings
    from src.main import create_app

    creator_email = 'creator@example.com'
    user_email = 'player@example.com'
    settings = AppSettings(
        immich_server_url='https://private-immich.internal:2283/api',
        immich_libraries={'family': 'token'},
        data_path=tmp_path,
        auth_mode='cloudflare',
        cf_creator_emails=frozenset({creator_email}),
        auto_sync_on_startup=False,
    )
    immich = FakeImmichClient(_create_mock_assets(10))
    app = create_app(settings=settings)
    app.state.photo_provider = immich
    seed_test_metadata(app.state.metadata_store, 'family', immich)

    creator_headers = {'cf-access-authenticated-user-email': creator_email}
    user_headers = {'cf-access-authenticated-user-email': user_email}

    with TestClient(app) as cf_client:
        # 1. Guest & User receive empty immich_web_url; Creator receives private URL
        assert cf_client.get('/play/api/ui-config').json()['immich_web_url'] == ''
        assert cf_client.get('/api/ui-config', headers=user_headers).json()['immich_web_url'] == ''
        assert (
            cf_client.get('/api/ui-config', headers=creator_headers).json()['immich_web_url']
            == 'https://private-immich.internal:2283'
        )

        # 2. Guest cannot call /api/assets/flag (403 Forbidden)
        guest_flag = cf_client.post('/api/assets/flag', json={'asset_id': 'mock-asset-0', 'flag_date': True})
        assert guest_flag.status_code == 403

        # 3. Non-creator User cannot flag arbitrary unplayed library assets (404 Not Found)
        user_unplayed_flag = cf_client.post(
            '/api/assets/flag',
            headers=user_headers,
            json={'asset_id': 'mock-asset-0', 'flag_date': True},
        )
        assert user_unplayed_flag.status_code == 404

        # 4. Create challenge as Creator; Guest joins and flags an active challenge photo: immich_url is redacted
        ch_res = cf_client.post(
            '/api/challenge/create',
            headers=creator_headers,
            json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 3},
        )
        cap_token = ch_res.json()['capability_token']
        guest_session = cf_client.post(f'/play/api/{cap_token}/start', json={'player_name': 'GuestAlice'}).json()
        q0 = cf_client.get(
            f'/play/api/{cap_token}/question/0',
            headers={'X-Player-Token': guest_session['session_token']},
        ).json()

        play_flag = cf_client.post(
            f'/play/api/{cap_token}/flag',
            headers={'X-Player-Token': guest_session['session_token']},
            json={'asset_id': q0['asset_id'], 'flag_coordinates': True},
        )
        assert play_flag.status_code == 200
        assert play_flag.json()['immich_url'] == ''
        assert play_flag.json()['reported_by'] == 'GuestAlice'

        # 5. Authenticated User CAN flag an active challenge asset via /api/assets/flag, with redacted immich_url
        user_played_flag = cf_client.post(
            '/api/assets/flag',
            headers=user_headers,
            json={'asset_id': q0['asset_id'], 'flag_date': True},
        )
        assert user_played_flag.status_code == 200
        assert user_played_flag.json()['immich_url'] == ''


def test_challenge_start_normalizes_player_name(tmp_path: Path) -> None:
    """Verify that challenge start normalizes surrounding and multiple internal spaces."""
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 5},
    )
    token = create_res.json()['capability_token']

    start_res = client.post(f'/play/api/{token}/start', json={'player_name': '   Alice    Wonderland   '})
    assert start_res.status_code == 200
    assert start_res.json()['player_name'] == 'Alice Wonderland'


def test_challenge_start_locks_player_name_when_configured(tmp_path: Path) -> None:
    """Verify that when CF_LOCK_PLAYER_NAME is enabled, authenticated user names override body."""
    from starlette.testclient import TestClient

    from src.config import AppSettings
    from src.main import create_app

    creator_email = 'creator@example.com'
    user_email = 'verified_player@example.com'
    settings = AppSettings(
        immich_server_url='https://placeholder.example.com/api',
        immich_libraries={'family': 'token'},
        data_path=tmp_path,
        auth_mode='cloudflare',
        cf_creator_emails=frozenset({creator_email}),
        cf_lock_player_name=True,
        auto_sync_on_startup=False,
    )
    immich = FakeImmichClient(_create_mock_assets(25))
    app = create_app(settings=settings)
    app.state.photo_provider = immich
    seed_test_metadata(app.state.metadata_store, 'family', immich)

    with TestClient(app) as test_client:
        # Create challenge as creator
        creator_headers = {
            'cf-access-authenticated-user-email': creator_email,
            'cf-access-user-name': 'Boss Creator',
        }
        create_res = test_client.post(
            '/api/challenge/create',
            json={'creator_name': 'Boss Creator', 'game_mode': 'pinpoint', 'round_count': 5},
            headers=creator_headers,
        )
        assert create_res.status_code == 200
        token = create_res.json()['capability_token']

        # Attempt to start with a forged/different player name in body as user
        user_headers = {
            'cf-access-authenticated-user-email': user_email,
            'cf-access-user-name': 'Verified Hero',
        }
        start_res = test_client.post(
            f'/play/api/{token}/start',
            json={'player_name': 'Sneaky Impostor'},
            headers=user_headers,
        )
        assert start_res.status_code == 200
        # Overridden to verified name
        assert start_res.json()['player_name'] == 'Verified Hero'
        hero_token = start_res.json()['session_token']

        # Verified locked user can resume their own session across devices without X-Player-Token
        resume_res = test_client.post(
            f'/play/api/{token}/start',
            json={'player_name': 'Verified Hero'},
            headers=user_headers,
        )
        assert resume_res.status_code == 200
        assert resume_res.json()['session_token'] == hero_token


def test_challenge_pinpoint_date_scoring_precision(tmp_path: Path) -> None:
    """Verify that exact-month guesses yield 100 points (0 days error) and adjacent months measure from boundaries."""
    assets = [
        make_asset('photo-1', latitude=10.0, longitude=20.0, captured='2024-05-15T12:00:00Z'),
        make_asset('photo-2', latitude=12.0, longitude=22.0, captured='2024-08-10T12:00:00Z'),
        make_asset('photo-3', latitude=14.0, longitude=24.0, captured='2024-11-20T12:00:00Z'),
    ]
    immich = FakeImmichClient(assets)
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={
            'creator_name': 'Host',
            'game_mode': 'pinpoint',
            'round_count': 3,
            'date_mode': True,
            'location_mode': True,
        },
    )
    token = create_res.json()['capability_token']
    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'Player1'})
    p_token = start_res.json()['session_token']

    # Round 0: Look up actual asset and guess exact month
    q0 = client.get(f'/play/api/{token}/question/0', headers={'X-Player-Token': p_token}).json()
    asset0 = client.app.state.metadata_store.get_asset_answer(q0['asset_id'])
    assert asset0 is not None and asset0.capture_date is not None
    d0 = asset0.capture_date

    ans0 = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 0,
            'pinpoint': {
                'guessed_latitude': asset0.latitude or 10.0,
                'guessed_longitude': asset0.longitude or 20.0,
                'guessed_year': d0.year,
                'guessed_month': d0.month,
            },
            'time_taken_seconds': 5.0,
        },
    ).json()

    assert ans0['date_score'] == 100
    assert ans0['pinpoint_deviation']['date_diff_days'] == 0
    assert ans0['pinpoint_deviation']['date_diff_months'] == 0
    assert ans0['pinpoint_deviation']['date_diff_years_part'] == 0
    assert ans0['pinpoint_deviation']['date_diff_months_part'] == 0
    assert ans0['pinpoint_deviation']['date_diff_days_part'] == 0

    # Round 1: Guess exactly one month earlier than actual capture date
    q1 = client.get(f'/play/api/{token}/question/1', headers={'X-Player-Token': p_token}).json()
    asset1 = client.app.state.metadata_store.get_asset_answer(q1['asset_id'])
    assert asset1 is not None and asset1.capture_date is not None
    d1 = asset1.capture_date
    guessed_year = d1.year if d1.month > 1 else d1.year - 1
    guessed_month = d1.month - 1 if d1.month > 1 else 12

    ans1 = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 1,
            'pinpoint': {
                'guessed_latitude': asset1.latitude or 12.0,
                'guessed_longitude': asset1.longitude or 22.0,
                'guessed_year': guessed_year,
                'guessed_month': guessed_month,
            },
            'time_taken_seconds': 5.0,
        },
    ).json()

    assert ans1['pinpoint_deviation']['date_diff_days'] == d1.day
    assert ans1['pinpoint_deviation']['date_diff_months'] == 1
    assert ans1['pinpoint_deviation']['date_diff_years_part'] == 0
    assert ans1['pinpoint_deviation']['date_diff_months_part'] == 0
    assert ans1['pinpoint_deviation']['date_diff_days_part'] == d1.day
    assert ans1['date_score'] < 100


def test_challenge_unshuffle_multiplayer_perfect_score_round_and_standings(tmp_path: Path) -> None:
    """Verify that when 2 players get perfect unshuffle scores, both see 100 for themselves and opponents."""
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    # Create unshuffle challenge with 1 round (3 photos), location only
    create_res = client.post(
        '/api/challenge/create',
        json={
            'creator_name': 'Alice',
            'title': 'Perfect Unshuffle Match',
            'game_mode': 'unshuffle',
            'round_count': 3,
            'round_length': '1m',
            'location_mode': True,
            'date_mode': False,
        },
    )
    assert create_res.status_code == 200
    token = create_res.json()['capability_token']

    # Alice and Bob join
    alice_session = client.post(f'/play/api/{token}/start', json={'player_name': 'Alice'}).json()
    bob_session = client.post(f'/play/api/{token}/start', json={'player_name': 'Bob'}).json()

    alice_token = alice_session['session_token']
    bob_token = bob_session['session_token']

    # Fetch round 0 question
    q0 = client.get(f'/play/api/{token}/question/0', headers={'X-Player-Token': alice_token}).json()
    batch_photos = q0['batch_photos']
    batch_pins = q0['batch_pins']
    assert len(batch_photos) == 3
    assert len(batch_pins) == 3

    # Match each photo to its exact coordinate pin
    perfect_answers = []
    for photo in batch_photos:
        p_asset = client.app.state.metadata_store.get_asset_answer(photo['photo_id'])
        assert p_asset is not None
        matched_pin = None
        for pin in batch_pins:
            if (
                abs(pin['latitude'] - (p_asset.latitude or 0.0)) < 1e-4
                and abs(pin['longitude'] - (p_asset.longitude or 0.0)) < 1e-4
            ):
                matched_pin = pin['pin_id']
                break
        assert matched_pin is not None, f'Could not find pin matching photo {photo["photo_id"]}'
        perfect_answers.append(
            {
                'photo_id': photo['photo_id'],
                'assigned_pin_id': matched_pin,
                'assigned_timeline_index': None,
            }
        )

    # Alice submits perfect answer
    alice_ans = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': alice_token},
        json={
            'round_index': 0,
            'unshuffle': perfect_answers,
            'time_taken_seconds': 4.5,
        },
    ).json()
    assert alice_ans['round_score'] == 100
    assert alice_ans['location_score'] == 100

    # Bob submits perfect answer
    bob_ans = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': bob_token},
        json={
            'round_index': 0,
            'unshuffle': perfect_answers,
            'time_taken_seconds': 5.5,
        },
    ).json()
    assert bob_ans['round_score'] == 100
    assert bob_ans['location_score'] == 100

    # Alice fetches leaderboard
    lb_alice = client.get(f'/play/api/{token}/leaderboard', headers={'X-Player-Token': alice_token}).json()

    # Verify authoritative rounds in leaderboard response
    rounds = lb_alice.get('rounds', [])
    assert len(rounds) == 2
    alice_round = next(r for r in rounds if r['player_name'] == 'Alice')
    bob_round = next(r for r in rounds if r['player_name'] == 'Bob')
    assert alice_round['round_score'] == 100
    assert alice_round['location_score'] == 100
    assert bob_round['round_score'] == 100
    assert bob_round['location_score'] == 100

    # Verify standings in leaderboard response
    standings = lb_alice['leaderboard']
    assert len(standings) == 2
    alice_standing = next(s for s in standings if s['player_name'] == 'Alice')
    bob_standing = next(s for s in standings if s['player_name'] == 'Bob')
    assert alice_standing['total_score'] == 100
    assert alice_standing['location_score'] == 100
    assert bob_standing['total_score'] == 100
    assert bob_standing['location_score'] == 100

    # Verify photo guesses sum strictly to 100 via largest-remainder apportionment
    guesses = lb_alice['round_guesses']
    alice_photo_scores = [g['round_score'] for g in guesses if g['player_name'] == 'Alice']
    bob_photo_scores = [g['round_score'] for g in guesses if g['player_name'] == 'Bob']
    assert sum(alice_photo_scores) == 100
    assert sum(bob_photo_scores) == 100
    assert sorted(alice_photo_scores) == [33, 33, 34]
    assert sorted(bob_photo_scores) == [33, 33, 34]


def test_challenge_replay_capability_endpoint_and_fog_of_war(tmp_path: Path) -> None:
    """Verify capability-scoped replay endpoint, Fog of War, and media proxy URL rewriting."""
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 3},
    )
    assert create_res.status_code == 200
    ch_data = create_res.json()
    token = ch_data['capability_token']
    ch_id = ch_data['challenge_id']

    # 1. Non-existent challenge returns 404
    assert client.get('/play/api/nonexistent_token/replay').status_code == 404

    # 2. Start Alice and Bob
    alice = client.post(f'/play/api/{token}/start', json={'player_name': 'Alice'}).json()
    alice_token = alice['session_token']
    bob = client.post(f'/play/api/{token}/start', json={'player_name': 'Bob'}).json()
    _ = bob['session_token']

    # 3. Active challenge: anonymous request without player token returns 403
    res_anon = client.get(f'/play/api/{token}/replay')
    assert res_anon.status_code == 403
    assert 'Challenge is still active' in res_anon.json()['detail']

    # 4. Active challenge: invalid player token returns 401
    res_invalid = client.get(
        f'/play/api/{token}/replay',
        headers={'X-Player-Token': 'bogus-token-123'},
    )
    assert res_invalid.status_code == 401

    # 5. Alice completes only round 0 and 1 (out of 3): replay request returns 403
    client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': alice_token},
        json={
            'round_index': 0,
            'guessed_latitude': 10.0,
            'guessed_longitude': 20.0,
            'guessed_year': 2020,
            'guessed_month': 1,
            'time_taken_seconds': 5.0,
        },
    )
    client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': alice_token},
        json={
            'round_index': 1,
            'guessed_latitude': 12.0,
            'guessed_longitude': 22.0,
            'guessed_year': 2020,
            'guessed_month': 1,
            'time_taken_seconds': 4.0,
        },
    )
    res_alice_incomplete = client.get(
        f'/play/api/{token}/replay',
        headers={'X-Player-Token': alice_token},
    )
    assert res_alice_incomplete.status_code == 403
    assert 'Must complete all challenge rounds' in res_alice_incomplete.json()['detail']

    # 6. Alice completes round 2 (now finished all 3 rounds): replay request succeeds
    client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': alice_token},
        json={
            'round_index': 2,
            'guessed_latitude': 14.0,
            'guessed_longitude': 24.0,
            'guessed_year': 2020,
            'guessed_month': 1,
            'time_taken_seconds': 3.5,
        },
    )
    res_alice_complete = client.get(
        f'/play/api/{token}/replay',
        headers={'X-Player-Token': alice_token},
    )
    assert res_alice_complete.status_code == 200
    replay = res_alice_complete.json()
    assert replay['challenge_id'] == ch_id
    assert replay['capability_token'] == token
    assert len(replay['rounds_data']) == 3
    # Verify media URLs are capability-scoped for reverse proxy compatibility
    for rd in replay['rounds_data']:
        assert rd['media_url'].startswith(f'/play/media/{token}/')

    # 7. Also works with query parameter ?token=
    res_query = client.get(f'/play/api/{token}/replay?token={alice_token}')
    assert res_query.status_code == 200

    # 8. Deactivated or concluded challenge allows public access
    db_mgr = client.app.state.leaderboard_db_manager
    with db_mgr.connection() as conn:
        conn.execute('UPDATE challenges SET is_active = 0 WHERE challenge_id = ?', (ch_id,))

    res_concluded = client.get(f'/play/api/{token}/replay')
    assert res_concluded.status_code == 200
    assert res_concluded.json()['challenge_id'] == ch_id


def test_challenge_replay_guest_access_vs_direct_replay(tmp_path: Path) -> None:
    """Invited guests can view replay via capability endpoint even when blocked on /api/match."""
    immich = FakeImmichClient(_create_mock_assets(25))
    settings = AppSettings(
        immich_server_url='https://placeholder.example.com/api',
        immich_libraries={'family': 'token'},
        data_path=tmp_path,
        auth_mode='cloudflare',
        cf_creator_emails=frozenset({'admin@example.com'}),
    )
    app = create_app(settings=settings)
    app.state.photo_provider = immich
    if hasattr(app.state, 'sync_engine'):
        app.state.sync_engine._provider = immich
    if hasattr(app.state, 'metadata_store'):
        seed_test_metadata(app.state.metadata_store, 'family', immich)

    with TestClient(app) as cf_client:
        # Create challenge as admin
        create_res = cf_client.post(
            '/api/challenge/create',
            headers={'cf-access-authenticated-user-email': 'admin@example.com', 'cf-access-user-name': 'Admin'},
            json={'creator_name': 'Admin', 'game_mode': 'pinpoint', 'round_count': 3},
        )
        assert create_res.status_code == 200
        token = create_res.json()['capability_token']
        ch_id = create_res.json()['challenge_id']

        # Guest joins and plays all 3 rounds
        guest_start = cf_client.post(f'/play/api/{token}/start', json={'player_name': 'GuestBob'}).json()
        guest_token = guest_start['session_token']

        for r_idx in range(3):
            cf_client.post(
                f'/play/api/{token}/answer',
                headers={'X-Player-Token': guest_token},
                json={
                    'round_index': r_idx,
                    'guessed_latitude': 10.0 + r_idx,
                    'guessed_longitude': 20.0 + r_idx,
                    'guessed_year': 2020,
                    'guessed_month': 1,
                    'time_taken_seconds': 5.0,
                },
            )

        # 1. Calling /api/match/{ch_id}/replay without user role yields 403 Forbidden
        direct_res = cf_client.get(f'/api/match/{ch_id}/replay')
        assert direct_res.status_code == 403

        # 2. Calling capability-scoped /play/api/{token}/replay with player token yields 200 OK
        cap_res = cf_client.get(
            f'/play/api/{token}/replay',
            headers={'X-Player-Token': guest_token},
        )
        assert cap_res.status_code == 200
        assert cap_res.json()['challenge_id'] == ch_id


def test_leaderboard_cross_challenge_token_does_not_bypass_fog_of_war(tmp_path: Path) -> None:
    """A completed X-Player-Token from Challenge A must not reveal Fog of War data on Challenge B."""
    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    c_a = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'title': 'Challenge A', 'game_mode': 'pinpoint', 'round_count': 3},
    )
    assert c_a.status_code == 200
    cap_a = c_a.json()['capability_token']

    c_b = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'title': 'Challenge B', 'game_mode': 'pinpoint', 'round_count': 3},
    )
    assert c_b.status_code == 200
    cap_b = c_b.json()['capability_token']

    # Player 1 joins and completes all rounds of Challenge A
    start_a = client.post(f'/play/api/{cap_a}/start', json={'player_name': 'Alice'})
    assert start_a.status_code == 200
    token_a = start_a.json()['session_token']

    for r_idx in range(3):
        ans_a = client.post(
            f'/play/api/{cap_a}/answer',
            headers={'X-Player-Token': token_a},
            json={
                'round_index': r_idx,
                'guessed_latitude': 10.0,
                'guessed_longitude': 20.0,
                'guessed_year': 2020,
                'guessed_month': 1,
                'time_taken_seconds': 5.0,
            },
        )
        assert ans_a.status_code == 200

    # Player 2 joins Challenge B and submits round 0 so round guesses exist on Challenge B
    start_b = client.post(f'/play/api/{cap_b}/start', json={'player_name': 'Bob'})
    assert start_b.status_code == 200
    token_b = start_b.json()['session_token']

    ans_b = client.post(
        f'/play/api/{cap_b}/answer',
        headers={'X-Player-Token': token_b},
        json={
            'round_index': 0,
            'guessed_latitude': 12.0,
            'guessed_longitude': 22.0,
            'guessed_year': 2021,
            'guessed_month': 2,
            'time_taken_seconds': 4.0,
        },
    )
    assert ans_b.status_code == 200

    # Using token_a on Challenge B's leaderboard must NOT unlock Fog of War
    lb_res = client.get(
        f'/play/api/{cap_b}/leaderboard',
        headers={'X-Player-Token': token_a},
    )
    assert lb_res.status_code == 200
    lb = lb_res.json()
    assert lb['is_game_over'] is False
    assert lb['up_to_round'] == -1
    assert lb['round_guesses'] == []
    assert lb['round_history'] == []
    assert lb['rounds'] == []


def test_challenge_server_round_started_at_persistence_and_anti_spoof(tmp_path: Path) -> None:
    """Verify server-side round_started_at persists remaining_seconds across reloads and blocks timer spoofing."""
    from datetime import UTC, datetime, timedelta

    immich = FakeImmichClient(_create_mock_assets(25))
    client = build_client(tmp_path, immich)

    create_res = client.post(
        '/api/challenge/create',
        json={'creator_name': 'Host', 'game_mode': 'pinpoint', 'round_count': 5, 'round_length': '30s'},
    )
    assert create_res.status_code == 200
    token = create_res.json()['capability_token']

    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'TimerTester'})
    p_token = start_res.json()['session_token']

    # 1. First load initializes round_started_at (~30s remaining)
    q0_first = client.get(f'/play/api/{token}/question/0', headers={'X-Player-Token': p_token})
    assert q0_first.status_code == 200
    rem_initial = q0_first.json()['remaining_seconds']
    assert rem_initial is not None and 28.0 <= rem_initial <= 30.0

    # Simulate 20s elapsed on server clock by backdating round_started_at in SQLite
    ch_store = client.app.state.challenge_store  # type: ignore[attr-defined]
    twenty_sec_ago = (datetime.now(UTC) - timedelta(seconds=20)).isoformat()
    with ch_store._db.connection() as conn:
        conn.execute(
            'UPDATE challenge_sessions SET round_started_at = ? WHERE session_token = ?',
            (twenty_sec_ago, p_token),
        )

    # 2. Reloading round 0 preserves server timer (~10s remaining, NOT reset to 30s)
    q0_reload = client.get(f'/play/api/{token}/question/0', headers={'X-Player-Token': p_token})
    assert q0_reload.status_code == 200
    rem_reload = q0_reload.json()['remaining_seconds']
    assert rem_reload is not None and 8.0 <= rem_reload <= 11.0

    # 3. Spoofing fast time_taken_seconds=0.3s after 20s elapsed gets clamped to server elapsed (~20s)
    ans0 = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 0,
            'pinpoint': {'guessed_latitude': 10.0, 'guessed_longitude': 20.0, 'guessed_year': 2020, 'guessed_month': 1},
            'time_taken_seconds': 0.3,
            'timed_out': False,
        },
    )
    assert ans0.status_code == 200
    assert ans0.json()['timed_out'] is False
    assert ans0.json()['total_time_seconds'] >= 19.0

    # 4. Advancing to round 1 resets round_started_at cleanly (~30s remaining)
    q1 = client.get(f'/play/api/{token}/question/1', headers={'X-Player-Token': p_token})
    assert q1.status_code == 200
    rem_r1 = q1.json()['remaining_seconds']
    assert rem_r1 is not None and 28.0 <= rem_r1 <= 30.0

    # 5. Backdate round 1 start by 42s (> 30s + 5s grace) and spoof time_taken_seconds=4.0, timed_out=False
    forty_two_sec_ago = (datetime.now(UTC) - timedelta(seconds=42)).isoformat()
    with ch_store._db.connection() as conn:
        conn.execute(
            'UPDATE challenge_sessions SET round_started_at = ? WHERE session_token = ?',
            (forty_two_sec_ago, p_token),
        )

    q1_expired = client.get(f'/play/api/{token}/question/1', headers={'X-Player-Token': p_token})
    assert q1_expired.json()['remaining_seconds'] == 0.0

    ans1 = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 1,
            'pinpoint': {'guessed_latitude': 10.0, 'guessed_longitude': 20.0, 'guessed_year': 2020, 'guessed_month': 1},
            'time_taken_seconds': 4.0,
            'timed_out': False,
        },
    )
    assert ans1.status_code == 200
    assert ans1.json()['timed_out'] is True
    # Round 1 duration clamped to 30.0s on timeout
    lb_after = client.get(f'/play/api/{token}/leaderboard', headers={'X-Player-Token': p_token}).json()
    r1_guess = [g for g in lb_after['round_guesses'] if g['round_index'] == 1][0]
    assert r1_guess['timed_out'] is True
    assert r1_guess['time_taken_seconds'] == 30.0


def test_challenge_unshuffle_uses_per_round_batch_decay_matching_local_mode(tmp_path: Path) -> None:
    """Verify Challenge Unshuffle freezes and applies per-round 3-photo batch decay rather than pool-wide decay."""
    paris_assets = [
        make_asset('paris-1', latitude=48.8584, longitude=2.2945, captured='2024-06-01T10:00:00Z'),
        make_asset('paris-2', latitude=48.8530, longitude=2.3499, captured='2024-06-05T10:00:00Z'),
        make_asset('paris-3', latitude=48.8867, longitude=2.3431, captured='2024-06-10T10:00:00Z'),
    ]
    global_coords = [
        (35.6762, 139.6503),
        (-33.8688, 151.2093),
        (40.7128, -74.0060),
        (-34.6037, -58.3816),
        (1.3521, 103.8198),
        (-22.9068, -43.1729),
        (51.5074, -0.1278),
        (37.7749, -122.4194),
        (-33.9249, 18.4241),
        (19.4326, -99.1332),
        (55.7558, 37.6173),
        (28.6139, 77.2090),
    ]
    world_assets = [
        make_asset(
            f'world-{idx}',
            latitude=lat,
            longitude=lng,
            captured=f'20{10 + idx:02d}-01-15T12:00:00Z',
        )
        for idx, (lat, lng) in enumerate(global_coords)
    ]
    immich = FakeImmichClient([*paris_assets, *world_assets])
    client = build_client(tmp_path, immich)

    # Mark world assets as played once so Round 0 deterministically draws the 3 unplayed Paris assets
    meta_store = client.app.state.metadata_store
    meta_store.record_assets_played([a['id'] for a in world_assets])

    create_res = client.post(
        '/api/challenge/create',
        json={
            'creator_name': 'Host',
            'game_mode': 'unshuffle',
            'round_count': 5,
            'round_length': '1m',
            'location_mode': True,
            'date_mode': True,
        },
    )
    assert create_res.status_code == 200
    token = create_res.json()['capability_token']

    ch_record = client.app.state.challenge_store.get_challenge_by_token(token)
    assert ch_record is not None
    cfg = ch_record['config']
    assert cfg['location_decay_km'] == 200.0
    assert cfg['batch_location_decay_km']['0'] < 2.0
    assert cfg['batch_date_decay_days']['0'] < 5.0

    start = client.post(f'/play/api/{token}/start', json={'player_name': 'Alice'}).json()
    p_token = start['session_token']
    q0 = client.get(f'/play/api/{token}/question/0', headers={'X-Player-Token': p_token}).json()
    photo_ids = [p['photo_id'] for p in q0['batch_photos']]
    assert set(photo_ids) == {'paris-1', 'paris-2', 'paris-3'}

    raw_pins = cfg['batch_pins']['0']
    true_pin_by_asset = {str(p['true_asset_id']): str(p['pin_id']) for p in raw_pins}
    ordered_true_pins = [true_pin_by_asset[pid] for pid in photo_ids]
    # Duplicate assigned_pin_id is rejected with 422
    dup_res = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 0,
            'time_taken_seconds': 8.0,
            'unshuffle': [
                {
                    'photo_id': photo_ids[idx],
                    'assigned_pin_id': ordered_true_pins[0],
                    'assigned_timeline_index': idx,
                }
                for idx in range(3)
            ],
        },
    )
    assert dup_res.status_code == 422

    # Derange all 3 Paris pins so 0/3 pins are exact (~3.5-4.5 km off each)
    deranged_pins = [ordered_true_pins[1], ordered_true_pins[2], ordered_true_pins[0]]

    ans0 = client.post(
        f'/play/api/{token}/answer',
        headers={'X-Player-Token': p_token},
        json={
            'round_index': 0,
            'time_taken_seconds': 8.0,
            'unshuffle': [
                {
                    'photo_id': photo_ids[idx],
                    'assigned_pin_id': deranged_pins[idx],
                    'assigned_timeline_index': idx,
                }
                for idx in range(3)
            ],
        },
    )
    assert ans0.status_code == 200
    ans_data = ans0.json()
    # Under pool-wide 200km decay, deranging 3.5km pins would have scored 98/100;
    # with tuned per-batch Unshuffle decay (~0.9 km), getting 0/3 Paris pins right scores very low.
    assert ans_data['location_score'] < 15
    assert {b['photo_id']: b['true_timeline_index'] for b in ans_data['batch_reveal']} == {
        'paris-1': 0,
        'paris-2': 1,
        'paris-3': 2,
    }
    assert all(b['media_url'] == f'/play/media/{token}/{b["photo_id"]}' for b in ans_data['batch_reveal'])


def test_legacy_v456_challenge_backward_compatibility(tmp_path: Path) -> None:
    """Verify legacy v4.5.6 Unshuffle challenges (no batch_*_decay, NULL round_started_at/true_timeline_index) work."""
    import json

    assets = [
        make_asset(
            f'leg-{idx}',
            latitude=-20.0 + idx * 5.0,
            longitude=-40.0 + idx * 5.0,
            captured=f'202{idx % 4}-06-{10 + idx:02d}T12:00:00Z',
        )
        for idx in range(9)
    ]
    client = build_client(tmp_path, FakeImmichClient(assets))

    create_res = client.post(
        '/api/challenge/create',
        json={
            'creator_name': 'Host',
            'game_mode': 'unshuffle',
            'round_count': 3,
            'round_length': '1m',
            'location_mode': True,
            'date_mode': True,
        },
    )
    assert create_res.status_code == 200
    token = create_res.json()['capability_token']

    ch_store = client.app.state.challenge_store
    lb_store = client.app.state.leaderboard_store
    ch_rec = ch_store.get_challenge_by_token(token)
    assert ch_rec is not None

    # Strip v4.6.0 config keys to mimic a v4.5.6 challenge record stored in SQLite
    legacy_cfg = dict(ch_rec['config'])
    legacy_cfg.pop('batch_location_decay_km', None)
    legacy_cfg.pop('batch_date_decay_days', None)
    with lb_store.db.connection() as conn:
        conn.execute(
            'UPDATE challenges SET config_json = ? WHERE challenge_id = ?',
            (json.dumps(legacy_cfg), ch_rec['challenge_id']),
        )

    start_res = client.post(f'/play/api/{token}/start', json={'player_name': 'LegacyPlayer'})
    assert start_res.status_code == 200
    p_token = start_res.json()['session_token']

    # Simulate an existing mid-round session from v4.5.6 with NULL round_started_at
    with lb_store.db.connection() as conn:
        conn.execute('UPDATE challenge_sessions SET round_started_at = NULL WHERE session_token = ?', (p_token,))

    for r_idx in range(3):
        q_res = client.get(f'/play/api/{token}/question/{r_idx}', headers={'X-Player-Token': p_token})
        assert q_res.status_code == 200
        q_data = q_res.json()
        assert q_data['remaining_seconds'] is not None and q_data['remaining_seconds'] > 0
        raw_pins = legacy_cfg['batch_pins'][str(r_idx)]
        pin_by_asset = {str(p['true_asset_id']): str(p['pin_id']) for p in raw_pins}
        ans_res = client.post(
            f'/play/api/{token}/answer',
            headers={'X-Player-Token': p_token},
            json={
                'round_index': r_idx,
                'time_taken_seconds': 5.0,
                'unshuffle': [
                    {
                        'photo_id': bp['photo_id'],
                        'assigned_pin_id': pin_by_asset[bp['photo_id']],
                        'assigned_timeline_index': idx,
                    }
                    for idx, bp in enumerate(q_data['batch_photos'])
                ],
            },
        )
        assert ans_res.status_code == 200

    # Simulate legacy NULL true_timeline_index in match_round_guesses
    session_match_id = start_res.json()['match_id']
    with lb_store.db.connection() as conn:
        conn.execute(
            'UPDATE match_round_guesses SET true_timeline_index = NULL WHERE match_id = ?',
            (session_match_id,),
        )

    lb_res = client.get(f'/play/api/{token}/leaderboard', headers={'X-Player-Token': p_token})
    assert lb_res.status_code == 200
    replay_res = client.get(f'/play/api/{token}/replay', headers={'X-Player-Token': p_token})
    assert replay_res.status_code == 200
    replay_body = replay_res.json()
    assert len(replay_body['rounds_data']) == 3
    assert all(p['true_timeline_index'] is None for p in replay_body['rounds_data'][0]['batch_photos'])
