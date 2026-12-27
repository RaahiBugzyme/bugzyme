import pytest
from app import models, journey_service as service, social_links
from test_journey import client, people, headers, ready


@pytest.mark.parametrize('platform,url', [
    ('linkedin', 'https://www.linkedin.com/in/member'),
    ('facebook', 'https://www.facebook.com/member'),
    ('facebook', 'https://www.facebook.com/profile.php?id=123'),
    ('instagram', 'https://instagram.com/member.name'),
    ('threads', 'https://www.threads.com/@member'),
])
def test_supported_profiles(platform, url):
    assert social_links.validate(platform, url, 'private')['url'] == url


@pytest.mark.parametrize('url', [
    'javascript:alert(1)', 'http://linkedin.com/in/member',
    'https://linkedin.com.evil.test/in/member', 'https://evil.test/in/member',
    'https://linkedin.com@evil.test/in/member', 'https://user:pass@linkedin.com/in/member',
    'https://linkedin.com:443/in/member', 'https://linkedin.com/',
    'https://linkedin.com/login', 'https://linkedin.com/in/member\n',
    'https://linkedin.com/in/a b', 'https://linkedin.com\\@evil.test/in/member',
])
def test_unsafe_or_wrong_profiles_rejected(url):
    # Outer whitespace is normalized; embedded control characters are rejected.
    if url.endswith('\n'):
        url = url.replace('member\n', 'mem\nber')
    with pytest.raises(ValueError):
        social_links.validate('linkedin', url, 'public')


def test_tracking_removed_and_platform_visibility_checked():
    assert social_links.validate('linkedin', 'https://linkedin.com/in/member?token=secret#fragment', 'private')['url'] == 'https://linkedin.com/in/member'
    for platform, visibility in [('unknown', 'private'), ('linkedin', 'everyone')]:
        with pytest.raises(ValueError): social_links.validate(platform, '', visibility)


def save(client, user, visibility='private', url='https://linkedin.com/in/member'):
    draft = client.get('/api/v1/journey', headers=headers(user)).json()
    return client.put('/api/v1/journey/social-profile', headers=headers(user), json={'revision': draft['revision'], 'platform': 'linkedin', 'url': url, 'visibility': visibility})


def test_optional_owner_save_remove_conflict_and_auth(client, people):
    db, users = people
    original = client.get('/api/v1/journey', headers=headers(users[0])).json()
    body = {'revision': original['revision'], 'platform': 'linkedin', 'url': 'https://linkedin.com/in/member'}
    assert client.put('/api/v1/journey/social-profile', json=body).status_code == 401
    response = client.put('/api/v1/journey/social-profile', headers=headers(users[0]), json=body)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved['data']['social_profile']['visibility'] == 'private'
    assert saved['upload_requirements'] == original['upload_requirements']
    assert saved['completed'] == original['completed']
    assert client.put('/api/v1/journey/social-profile', headers=headers(users[0]), json=body).status_code == 200
    body['visibility'] = 'public'
    assert client.put('/api/v1/journey/social-profile', headers=headers(users[0]), json=body).status_code == 409
    assert 'social_profile' not in client.get('/api/v1/journey', headers=headers(users[1])).json()['data']
    assert save(client, users[0], 'public').status_code == 200
    assert save(client, users[0], url='').json()['data']['social_profile']['url'] == ''


@pytest.mark.parametrize('visibility', ['private', 'public', 'connections'])
def test_server_filters_discovery_details_connections_and_revocation(client, people, visibility):
    db, users = people
    viewer, owner = users[:2]
    ready(db, viewer); ready(db, owner)
    assert save(client, owner, visibility).status_code == 200
    first, second = sorted([viewer.id, owner.id])
    connection = models.JourneyConnection(first_id=first, second_id=second, requester_id=viewer.id, purpose='friendship', discovery_purpose='friendship', priority=1, status='pending', request_key='social-profile-test')
    db.add(connection); db.commit()
    def visible(expected):
        detail = client.get(f'/api/v1/journey/profiles/{owner.id}?purpose=friendship', headers=headers(viewer))
        assert detail.status_code == 200, detail.text
        feed = client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(viewer)).json()
        cards = [row for row in feed['profiles'] if row['user_id'] == owner.id]
        connection_view = client.get('/api/v1/journey/connections', headers=headers(viewer)).json()[0]
        # Accepted connections are intentionally removed from the discovery feed.
        if connection.status == 'accepted': assert cards == []
        else: assert len(cards) == 1
        for value in [detail.json(), *cards, connection_view]:
            assert bool(value.get('social_profile')) is expected
            if not expected: assert 'linkedin.com' not in str(value)
    visible(visibility == 'public')
    connection.status = 'accepted'; db.commit()
    visible(visibility in {'public', 'connections'})
    connection.status = 'revoked'; db.commit()
    visible(visibility == 'public')
    db.add(models.UserBlock(blocker_id=owner.id, blocked_id=viewer.id)); db.commit()
    assert client.get(f'/api/v1/journey/profiles/{owner.id}?purpose=friendship', headers=headers(viewer)).status_code == 404
    assert client.get('/api/v1/journey/connections', headers=headers(viewer)).json()[0]['social_profile'] is None


def test_private_change_immediately_hides_existing_public_link(client, people):
    db, users = people
    ready(db, users[0]); target = ready(db, users[1])
    assert save(client, users[1], 'public').status_code == 200
    assert client.get(f'/api/v1/journey/profiles/{users[1].id}?purpose=friendship', headers=headers(users[0])).json()['social_profile']
    assert save(client, users[1], 'private').status_code == 200
    assert client.get(f'/api/v1/journey/profiles/{users[1].id}?purpose=friendship', headers=headers(users[0])).json()['social_profile'] is None
