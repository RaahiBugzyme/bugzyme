import io
from PIL import Image
from test_journey import client, people, headers, patch, ready
from app import models, journey_service as service


def test_fresh_member_photo_required_then_discovers_and_publishes(client, people):
    db, users = people; user, other = users[:2]; ready(db, other)
    assert patch(client, user, 'identity', {'display_name': 'Fresh Member', 'date_of_birth': '1995-01-01', 'gender': 'female'}, True).status_code == 200
    assert patch(client, user, 'welcome', {'theme': 'genz'}, True).status_code == 200
    assert patch(client, user, 'purposes', {'selected': ['friendship']}, True).status_code == 200
    assert patch(client, user, 'privacy', {'discoverable': True}, True).status_code == 200
    assert patch(client, user, 'photos', {}, True).status_code == 422
    draft = client.get('/api/v1/journey', headers=headers(user)).json()
    assert draft['can_discover'] is False and draft['can_publish'] is False
    assert client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(user)).status_code == 403
    output = io.BytesIO(); Image.new('RGB', (300, 400), 'purple').save(output, 'PNG')
    uploaded = client.post('/api/v1/journey/photos', headers=headers(user), files={'file': ('profile.png', output.getvalue(), 'image/png')})
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()['photos'][0]['status'] == 'pending'
    assert uploaded.json()['can_discover'] is True
    assert patch(client, user, 'photos', {}, True).status_code == 200
    draft = client.get('/api/v1/journey', headers=headers(user)).json()
    assert draft['auto_publish_ready'] is True
    published = client.post('/api/v1/journey/publish', headers=headers(user), json={'revision': draft['revision']})
    assert published.status_code == 200, published.text
    feed = client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(user))
    assert feed.status_code == 200 and any(row['user_id'] == other.id for row in feed.json()['profiles'])
    reverse = client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(other)).json()
    assert any(row['user_id'] == user.id for row in reverse['profiles'])
    photo_id = uploaded.json()['photos'][0]['id']
    removed = client.delete(f'/api/v1/journey/photos/{photo_id}', headers=headers(user)).json()
    assert removed['published'] is False and removed['can_discover'] is False
    assert patch(client, user, 'photos', {}, True).status_code == 422


def test_rejected_photo_does_not_satisfy_requirement(client, people):
    db, users = people; row = ready(db, users[0])
    photo, review = service.photos(db, users[0].id)[0]
    review.status = 'rejected'; db.commit()
    draft = client.get('/api/v1/journey', headers=headers(users[0])).json()
    assert draft['can_discover'] is False and draft['can_publish'] is False
