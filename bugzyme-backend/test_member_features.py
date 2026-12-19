"""Real PostgreSQL integration checks for persisted member features and isolation."""
from datetime import date
import pytest
from fastapi.testclient import TestClient
from app import database, models
from app.main import app, create_token
from app.member_features import apply_move, preference_filters


@pytest.fixture
def members():
    with database.SessionLocal() as db:
        users = [models.User(username=f"member_feature_{n}", email=f"feature{n}@example.test", hashed_password="unused") for n in range(3)]
        db.add_all(users)
        db.flush()
        for user in users:
            db.add(models.UserProfile(user_id=user.id, date_of_birth=date(1995, 1, 1), gender="female", city="Pune", era="millennial", target_gender_preference="any", match_era_preference="any"))
        chat = models.Chat(user1_id=users[0].id, user2_id=users[1].id)
        db.add(chat)
        db.flush()
        match = models.Match(user1_id=users[0].id, user2_id=users[1].id, chat_id=chat.id, is_active=True)
        db.add(match)
        db.commit()
        yield db, users, chat, match


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


def headers(user):
    return {"Authorization": f"Bearer {create_token(user.id)}"}


def test_optional_preferences_filter_before_pagination_and_global_bypasses(members, client):
    db, users, _, _ = members
    own, candidate, other = users
    payload = {"details": {"region": "Maharashtra", "religion": "Optional", "interests": ["Books", "Music"]}, "preferences": {"global_discovery": True}}
    assert client.put('/api/v1/member/preferences', json=payload, headers=headers(candidate)).status_code == 200
    payload = {"details": {}, "preferences": {"global_discovery": False, "cities": ["PUNE"], "regions": ["maharashtra"], "religions": ["optional"], "interests": ["books"]}}
    assert client.put('/api/v1/member/preferences', json=payload, headers=headers(own)).status_code == 200
    db.expire_all()
    results = db.query(models.UserProfile).filter(*preference_filters(db, own.id)).all()
    assert [p.user_id for p in results] == [candidate.id]
    feed = client.get('/api/v1/feed?limit=1', headers=headers(own))
    assert feed.status_code == 200, feed.text
    assert [p['user_id'] for p in feed.json()['profiles']] == [candidate.id]
    assert feed.json()['total'] == 1
    payload['preferences']['global_discovery'] = True
    assert client.put('/api/v1/member/preferences', json=payload, headers=headers(own)).status_code == 200
    db.expire_all()
    assert preference_filters(db, own.id) == []
    assert client.get('/api/v1/member/preferences', headers=headers(other)).json()['details']['region'] == ''


def test_details_private_preferences_and_blocked_profiles(members, client):
    _, users, _, _ = members
    a, b, _ = users
    payload = {"details": {"region": "Punjab", "languages": ["Punjabi", "English"]}, "preferences": {"religions": ["private preference"]}}
    assert client.put('/api/v1/member/preferences', json=payload, headers=headers(a)).status_code == 200
    public = client.get(f'/api/v1/member/{a.id}/details', headers=headers(b))
    assert public.status_code == 200 and public.json()['region'] == 'Punjab'
    assert 'preferences' not in public.json()
    assert client.post('/api/v1/blocks', json={"blocked_id": a.id}, headers=headers(b)).status_code in (200, 201)
    assert client.get(f'/api/v1/member/{a.id}/details', headers=headers(b)).status_code == 404


def test_photo_survives_absent_disk_and_delete_removes_public_access(members, client, monkeypatch, tmp_path):
    from app import main
    db, users, _, _ = members
    monkeypatch.setattr(main, 'UPLOAD_PROFILES_DIR', tmp_path)
    content = b'\x89PNG\r\n\x1a\n' + b'profile-bytes'
    uploaded = client.post('/api/v1/profile/photos', files={'file': ('photo.png', content, 'image/png')}, headers=headers(users[0]))
    assert uploaded.status_code == 201, uploaded.text
    photo = uploaded.json()
    assert not list(tmp_path.iterdir())
    db.expire_all()
    assert db.get(models.ProfilePhotoAsset, photo['id']).content == content
    public = client.get(photo['photo_url'])
    assert public.status_code == 200 and public.content == content
    assert public.headers['content-type'] == 'image/png'
    assert client.delete(f"/api/v1/profile/photos/{photo['id']}", headers=headers(users[1])).status_code == 404
    assert client.delete(f"/api/v1/profile/photos/{photo['id']}", headers=headers(users[0])).status_code in (200, 204)
    assert client.get(photo['photo_url']).status_code == 404
    db.expire_all()
    assert db.get(models.ProfilePhotoAsset, photo['id']) is None


@pytest.mark.parametrize('kind', ['tic-tac-toe', 'connect-four'])
def test_games_persist_enforce_turn_revision_and_membership(members, client, kind):
    _, users, chat, _ = members
    a, b, outsider = users
    base = f'/api/v1/chats/{chat.id}/games'
    assert client.get(base, headers=headers(outsider)).status_code == 403
    result = client.post(base, json={'kind': kind}, headers=headers(a))
    assert result.status_code == 201, result.text
    game = result.json()
    moves = f"{base}/{game['id']}/moves"
    assert client.post(base, json={'kind': kind}, headers=headers(a)).status_code == 409
    assert client.post(moves, json={'cell': 0, 'revision': 0}, headers=headers(b)).status_code == 409
    assert client.post(moves, json={'cell': 0, 'revision': 0}, headers=headers(a)).status_code == 200
    assert client.post(moves, json={'cell': 1, 'revision': 0}, headers=headers(b)).status_code == 409
    assert client.post(moves, json={'cell': 1, 'revision': 1}, headers=headers(b)).status_code == 200
    board = client.get(base, headers=headers(b)).json()[0]
    assert board['revision'] == 2 and board['turn'] == a.id
    assert client.post('/api/v1/blocks', json={'blocked_id': b.id}, headers=headers(a)).status_code in (200, 201)
    assert client.post(moves, json={'cell': 2, 'revision': 2}, headers=headers(a)).status_code == 403
    assert client.get(base, headers=headers(b)).status_code == 403


@pytest.mark.parametrize('kind,sequence', [('tic-tac-toe', [0, 3, 1, 4, 2]), ('connect-four', [0, 1, 0, 1, 0, 1, 0])])
def test_winning_board_games(kind, sequence):
    state = {'kind': kind, 'players': [1, 2], 'turn': 1, 'status': 'playing', 'winner': None, 'revision': 0, 'board': [0] * (9 if kind == 'tic-tac-toe' else 42)}
    for cell in sequence:
        state = apply_move(state, state['turn'], cell)
    assert state['status'] == 'won' and state['winner'] == 1
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        apply_move(state, 2, 8)


def test_community_membership_posts_and_block_visibility(members, client):
    _, users, _, _ = members
    a, b, outsider = users
    base = '/api/v1/communities/books'
    assert client.get(base + '/posts', headers=headers(a)).status_code == 403
    assert client.post(base + '/posts', json={'body': 'Hello'}, headers=headers(a)).status_code == 403
    for user in (a, b):
        assert client.put(base + '/membership', headers=headers(user)).status_code == 200
    assert client.post(base + '/posts', json={'body': '   '}, headers=headers(a)).status_code == 422
    assert client.post(base + '/posts', json={'body': 'What are you reading?'}, headers=headers(a)).status_code == 201
    assert client.get(base + '/posts', headers=headers(b)).json()[0]['body'] == 'What are you reading?'
    assert client.get(base + '/posts', headers=headers(outsider)).status_code == 403
    assert client.post('/api/v1/blocks', json={'blocked_id': a.id}, headers=headers(b)).status_code in (200, 201)
    assert client.get(base + '/posts', headers=headers(b)).json() == []
    assert client.delete(base + '/membership', headers=headers(a)).status_code == 200
    assert client.post(base + '/posts', json={'body': 'After leaving'}, headers=headers(a)).status_code == 403


def test_feed_preserves_real_verification_flags(members, client):
    _, users, _, _ = members
    response = client.get('/api/v1/feed', headers=headers(users[0]))
    assert response.status_code == 200, response.text
    assert response.json()['profiles']
    assert all(not p['is_face_verified'] and not p['is_id_verified'] for p in response.json()['profiles'])
