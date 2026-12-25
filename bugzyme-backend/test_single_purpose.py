import copy
from itertools import combinations
import pytest
from app import models, journey_policy as p, journey_service as service
from test_journey import client, people, ready, headers, patch


@pytest.mark.parametrize('selected', list(combinations(sorted(p.PURPOSES), 2)))
@pytest.mark.parametrize('complete', [False, True])
def test_api_rejects_two_purposes_without_changing_saved_choice(client, people, selected, complete):
    db, users = people
    ready(db, users[0], 'dating')
    before = client.get('/api/v1/journey', headers=headers(users[0])).json()
    response = patch(client, users[0], 'purposes', {'selected': list(selected)}, complete)
    assert response.status_code == 422, response.text
    assert 'one connection purpose' in response.text
    after = client.get('/api/v1/journey', headers=headers(users[0])).json()
    assert after['revision'] == before['revision']
    assert after['data']['purposes']['selected'] == ['dating']


def test_previous_multiple_choices_require_owner_to_choose_one(client, people):
    db, users = people
    user = users[0]
    row = ready(db, user)
    data = copy.deepcopy(row.data)
    data['purposes']['selected'] = ['dating', 'marriage', 'friendship']
    scoped = {'marriage': {'criteria': {'age': {'mode': 'required', 'min': 25, 'max': 35}}}}
    data['preferences']['by_intent'] = scoped
    data['preferences']['criteria'] = {'languages': {'mode': 'required', 'values': ['en']}}
    row.data = data; db.commit()
    assert service.readiness(db, row) == 'Choose exactly one connection purpose before publishing'
    assert client.get('/api/v1/journey/discovery?purpose=dating', headers=headers(user)).status_code == 403
    result = client.get('/api/v1/journey', headers=headers(user)).json()
    assert result['data']['purposes']['selected'] == []
    assert not result['published'] and not result['can_publish']
    assert result['next_step'] == 'purposes'
    assert 'exactly one' in result['purpose_update_message']
    assert '_retired_multi_purpose_data' not in result['data']
    assert result['data']['preferences']['criteria'] == data['preferences']['criteria']
    db.expire_all()
    archived = db.get(models.JourneyState, user.id).data['_retired_multi_purpose_data']
    assert archived['selected'] == ['dating', 'marriage', 'friendship']
    assert archived['preferences'] == scoped
    assert client.get('/api/v1/journey', headers=headers(user)).json()['revision'] == result['revision']
    assert patch(client, user, 'purposes', {'selected': ['marriage']}, True).status_code == 200
    saved = client.get('/api/v1/journey', headers=headers(user)).json()
    assert saved['data']['purposes']['selected'] == ['marriage']


def test_a_saved_single_choice_is_not_reset(client, people):
    db, users = people
    ready(db, users[0], 'marriage')
    first = client.get('/api/v1/journey', headers=headers(users[0])).json()
    second = client.get('/api/v1/journey', headers=headers(users[0])).json()
    assert first['published'] and second['published']
    assert second['data']['purposes']['selected'] == ['marriage']
    assert second['revision'] == first['revision']


def test_multiple_choice_candidate_is_hidden_before_owner_opens_setup(client, people):
    db, users = people
    ready(db, users[0], 'dating')
    target = ready(db, users[1], 'dating')
    target.data = {**target.data, 'purposes': {'selected': ['dating', 'marriage']}}
    db.commit()
    feed = client.get('/api/v1/journey/discovery?purpose=dating', headers=headers(users[0]))
    assert feed.status_code == 200 and feed.json()['profiles'] == []
