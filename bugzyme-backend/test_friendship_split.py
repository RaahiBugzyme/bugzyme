import copy
import uuid
import pytest
from app import models, journey_policy as p
from test_journey import client, people, ready, headers


@pytest.mark.parametrize('purpose', sorted(p.PURPOSES))
def test_every_purpose_discovers_and_connects_with_same_purpose(client, people, purpose):
    db, users = people
    a, b = users[:2]
    ready(db, a, purpose); ready(db, b, purpose)
    feed = client.get(f'/api/v1/journey/discovery?purpose={purpose}', headers=headers(a))
    assert feed.status_code == 200, feed.text
    assert [item['user_id'] for item in feed.json()['profiles']] == [b.id]
    response = client.post('/api/v1/journey/connections', headers=headers(a), json={'request_id': uuid.uuid4().hex, 'candidate_id': b.id, 'purpose': purpose})
    assert response.status_code == 201, response.text
    connection = response.json()
    accepted = client.post(f"/api/v1/journey/connections/{connection['id']}/respond", headers=headers(b), json={'action': 'accept'})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()['status'] == 'accepted'
    assert accepted.json()['purpose'] == purpose
    chat_id = accepted.json()['chat_id']
    assert client.post('/messages', headers=headers(a), json={'chat_id': chat_id, 'content': 'Hello after mutual acceptance'}).status_code == 201


@pytest.mark.parametrize('first,second', [('friendship', 'friendship_online'), ('friendship_online', 'friendship')])
def test_friendship_types_do_not_imply_each_other(client, people, first, second):
    db, users = people
    a, b = users[:2]
    ready(db, a, first); ready(db, b, second)
    feed = client.get(f'/api/v1/journey/discovery?purpose={first}', headers=headers(a))
    assert feed.status_code == 200 and feed.json()['profiles'] == []
    result = client.post('/api/v1/journey/connections', headers=headers(a), json={'request_id': uuid.uuid4().hex, 'candidate_id': b.id, 'purpose': first})
    assert result.status_code == 404


def test_old_combined_friendship_requires_explicit_new_selection(client, people):
    db, users = people
    row = ready(db, users[0])
    data = copy.deepcopy(row.data)
    data['purpose_catalog_version'] = 'journey-3'
    data['preferences']['by_intent'] = {'friendship': {'criteria': {'age': {'mode': 'required', 'min': 25, 'max': 35}}}}
    row.data = data; db.commit()
    result = client.get('/api/v1/journey', headers=headers(users[0])).json()
    assert result['data']['purposes']['selected'] == []
    assert not result['published'] and not result['can_publish']
    assert result['next_step'] == 'purposes'
    assert result['data']['preferences']['by_intent'] == {}
    assert '_retired_purpose_data' not in result['data']
    db.expire_all()
    assert db.get(models.JourneyState, users[0].id).data['_retired_purpose_data']['preferences'] == data['preferences']['by_intent']
    assert client.get('/api/v1/journey', headers=headers(users[0])).json()['revision'] == result['revision']


def test_new_friendship_pass_does_not_hide_conversation_choice(client, people):
    db, users = people
    a, b = users[:2]
    for user in (a, b):
        row = ready(db, user)
    db.commit()
    result = client.post('/api/v1/journey/interactions', headers=headers(a), json={'event_id': uuid.uuid4().hex, 'candidate_id': b.id, 'purpose': 'friendship', 'action': 'PASS'})
    assert result.status_code == 200
    assert client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(a)).json()['profiles'] == []
    for user in (a, b):
        row = db.get(models.JourneyState, user.id)
        row.data = {**row.data, 'purposes': {'selected': ['friendship_online']}}
    db.commit()
    assert [card['user_id'] for card in client.get('/api/v1/journey/discovery?purpose=friendship_online', headers=headers(a)).json()['profiles']] == [b.id]
