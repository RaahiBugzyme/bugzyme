from app import models, journey_policy as policy
from test_journey import client, people, headers, ready, patch


def test_separate_screen_preserves_existing_career_and_lifestyle(client, people):
    db, users = people; user = users[0]; row = ready(db, user)
    assert patch(client, user, 'lifestyle', {'education': 'Bachelors', 'profession': 'Engineer', 'company': 'Original', 'values': ['kindness']}, True).status_code == 200
    draft = client.get('/api/v1/journey', headers=headers(user)).json()
    assert draft['steps'].index('education_work') + 1 == draft['steps'].index('lifestyle')
    assert draft['data']['education_work']['education'] == 'Bachelors'
    assert 'values' not in draft['data']['education_work']
    assert 'education_work' in draft['completed']  # Existing completed members need no migration.
    result = patch(client, user, 'education_work', {'education': 'Masters', 'profession': 'Designer', 'company': 'Updated'}, True)
    assert result.status_code == 200, result.text
    saved = result.json(); assert saved['published'] is True
    assert saved['data']['lifestyle']['values'] == ['kindness']
    assert saved['data']['lifestyle']['education'] == 'Masters'
    assert saved['data']['education_work']['company'] == 'Updated'
    db.expire_all(); profile = db.query(models.UserProfile).filter_by(user_id=user.id).one()
    assert profile.education == 'Masters' and profile.profession == 'Designer'
    assert not saved['data']['privacy'].get('share_education')
    assert patch(client, user, 'education_work', {'values': ['kindness']}).status_code == 422


def test_optional_screen_can_be_skipped_without_losing_other_details(client, people):
    db, users = people; user = users[0]; ready(db, user)
    assert patch(client, user, 'lifestyle', {'values': ['honesty']}, True).status_code == 200
    result = patch(client, user, 'education_work', {}, True)
    assert result.status_code == 200, result.text
    assert result.json()['data']['lifestyle']['values'] == ['honesty']
    assert result.json()['published'] is True
    assert 'education_work' in result.json()['completed']


def test_legacy_edits_remain_visible_on_separate_screen(client, people):
    db, users = people; user = users[0]; ready(db, user)
    assert patch(client, user, 'education_work', {'work': 'Designer', 'institute': 'College'}, True).status_code == 200
    result = patch(client, user, 'lifestyle', {'work': 'Lead designer', 'institute': 'College', 'lifestyle': ['calm']}, True)
    assert result.json()['data']['education_work']['work'] == 'Lead designer'
    assert result.json()['data']['lifestyle']['lifestyle'] == ['calm']
