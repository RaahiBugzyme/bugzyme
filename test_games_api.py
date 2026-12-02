from datetime import date, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import database, models
from app.main import app, get_current_user


@pytest.fixture
def games_client():
    with database.SessionLocal() as db:
        tag = uuid4().hex[:12]
        users = [
            models.User(
                username=f"games_{tag}_{index}",
                email=f"games_{tag}_{index}@example.test",
                hashed_password="unused",
                full_name=f"Player {index}",
            )
            for index in range(3)
        ]
        db.add_all(users)
        db.flush()
        db.add_all([
            models.UserProfile(
                user_id=user.id,
                date_of_birth=date.today() - timedelta(days=365 * (25 + index)),
                gender="female" if index % 2 == 0 else "male",
                city="Mumbai",
                era="genz",
                target_gender_preference="any",
                match_era_preference="any",
            )
            for index, user in enumerate(users)
        ])
        low, high = sorted((users[0].id, users[1].id))
        chat = models.Chat(user1_id=low, user2_id=high)
        db.add(chat)
        db.flush()
        match = models.Match(
            user1_id=low,
            user2_id=high,
            chat_id=chat.id,
        )
        db.add(match)
        db.commit()
        db.refresh(match)

        state = {"user": users[0]}
        app.dependency_overrides[database.get_db] = lambda: db
        app.dependency_overrides[get_current_user] = lambda: state["user"]

        def as_user(user):
            state["user"] = user

        try:
            with TestClient(app) as client:
                yield client, db, users, match, as_user
        finally:
            app.dependency_overrides.clear()


def _answers_for(detail, same=True, different_count=0):
    answers = []
    for index, question in enumerate(detail["questions"]):
        option = question["options"][0]
        if not same and index >= len(detail["questions"]) - different_count:
            option = question["options"][-1]
        answers.append({"question_id": question["id"], "answer": option["value"]})
    return answers


def test_challenge_flow_scores_and_reveals_answers(games_client):
    client, db, users, match, as_user = games_client

    created = client.post(
        "/api/v1/games/challenges",
        json={"match_id": match.id, "game_type": "this_or_that"},
    )
    assert created.status_code == 201, created.text
    game = created.json()
    assert game["status"] == "active"
    assert game["role"] == "creator"
    assert game["partner"]["user_id"] == users[1].id
    assert len(game["questions"]) == 10
    assert game["awaiting_me"] is True
    assert game["result"] == []
    game_id = game["id"]

    as_user(users[1])
    listed = client.get("/api/v1/games")
    assert listed.status_code == 200
    assert listed.json()["incoming_count"] == 1
    incoming = next(item for item in listed.json()["games"] if item["id"] == game_id)
    assert incoming["role"] == "invitee"
    assert incoming["awaiting_me"] is True

    as_user(users[0])
    first_submit = client.post(
        f"/api/v1/games/{game_id}/answers",
        json={"answers": _answers_for(game)},
    )
    assert first_submit.status_code == 200, first_submit.text
    first_payload = first_submit.json()
    assert first_payload["status"] == "active"
    assert first_payload["my_answered"] is True
    assert first_payload["partner_answered"] is False
    # Partner answers are not revealed before both players finish.
    assert first_payload["result"] == []

    as_user(users[1])
    second_submit = client.post(
        f"/api/v1/games/{game_id}/answers",
        json={"answers": _answers_for(game, same=False, different_count=3)},
    )
    assert second_submit.status_code == 200, second_submit.text
    completed = second_submit.json()
    assert completed["status"] == "completed"
    assert completed["score"] == 7
    assert completed["total"] == 10
    assert completed["score_percent"] == 70
    assert len(completed["result"]) == 10
    assert sum(1 for row in completed["result"] if row["same"]) == 7
    assert completed["icebreakers"]

    duplicate = client.post(
        f"/api/v1/games/{game_id}/answers",
        json={"answers": _answers_for(game)},
    )
    assert duplicate.status_code == 409

    as_user(users[0])
    reloaded = client.get(f"/api/v1/games/{game_id}")
    assert reloaded.status_code == 200
    assert reloaded.json()["status"] == "completed"
    assert reloaded.json()["score_percent"] == 70


def test_decline_disabled_invites_and_history_cleanup(games_client):
    client, db, users, match, as_user = games_client

    created = client.post(
        "/api/v1/games/challenges",
        json={"match_id": match.id, "game_type": "emoji_battle"},
    )
    assert created.status_code == 201
    game_id = created.json()["id"]
    assert len(created.json()["questions"]) == 10

    # The creator cannot decline their own challenge.
    declined_by_creator = client.post(f"/api/v1/games/{game_id}/decline")
    assert declined_by_creator.status_code == 403

    as_user(users[1])
    declined = client.post(f"/api/v1/games/{game_id}/decline")
    assert declined.status_code == 200
    assert declined.json()["status"] == "declined"

    as_user(users[0])
    deleted = client.delete("/api/v1/games/history")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] >= 1

    # A user who opted out of invites cannot be challenged.
    as_user(users[1])
    settings = client.patch(
        "/api/v1/games/settings",
        json={"invites_enabled": False},
    )
    assert settings.status_code == 200
    assert settings.json()["invites_enabled"] is False

    as_user(users[0])
    blocked = client.post(
        "/api/v1/games/challenges",
        json={"match_id": match.id, "game_type": "this_or_that"},
    )
    assert blocked.status_code == 403


def test_only_one_active_game_per_match_and_participant_scope(games_client):
    client, db, users, match, as_user = games_client

    first = client.post(
        "/api/v1/games/challenges",
        json={"match_id": match.id, "game_type": "this_or_that"},
    )
    assert first.status_code == 201

    duplicate = client.post(
        "/api/v1/games/challenges",
        json={"match_id": match.id, "game_type": "emoji_battle"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["game_id"] == first.json()["id"]

    as_user(users[2])
    not_mine = client.get(f"/api/v1/games/{first.json()['id']}")
    assert not_mine.status_code == 404

    # Invalid option values are rejected without storing partial answers.
    as_user(users[0])
    invalid = client.post(
        f"/api/v1/games/{first.json()['id']}/answers",
        json={"answers": [
            {"question_id": question["id"], "answer": "not-an-option"}
            for question in first.json()["questions"]
        ]},
    )
    assert invalid.status_code == 422

    # Partial answer sets are rejected.
    partial = client.post(
        f"/api/v1/games/{first.json()['id']}/answers",
        json={"answers": _answers_for(first.json())[:3]},
    )
    assert partial.status_code == 422


def test_blocking_a_match_deletes_game_data(games_client):
    client, db, users, match, as_user = games_client

    created = client.post(
        "/api/v1/games/challenges",
        json={"match_id": match.id, "game_type": "this_or_that"},
    )
    assert created.status_code == 201
    game_id = created.json()["id"]

    blocked = client.post("/api/v1/blocks", json={"blocked_id": users[1].id})
    assert blocked.status_code == 200, blocked.text

    db.expire_all()
    assert db.get(models.Game, game_id) is None
    db.refresh(match)
    assert match.is_active is False

    as_user(users[1])
    hidden = client.get(f"/api/v1/games/{game_id}")
    assert hidden.status_code in (404, 410)


def test_game_settings_default_and_update(games_client):
    client, db, users, match, as_user = games_client

    default = client.get("/api/v1/games/settings")
    assert default.status_code == 200
    assert default.json() == {"invites_enabled": True, "sounds_enabled": True}

    updated = client.patch(
        "/api/v1/games/settings",
        json={"sounds_enabled": False},
    )
    assert updated.status_code == 200
    assert updated.json() == {"invites_enabled": True, "sounds_enabled": False}

    reloaded = client.get("/api/v1/games/settings")
    assert reloaded.json()["sounds_enabled"] is False
