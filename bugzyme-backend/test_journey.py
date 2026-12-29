"""Unit cases and real PostgreSQL/API integration for the journey stories."""
import copy
import io
import json
import uuid
from datetime import date, timedelta
from types import SimpleNamespace
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from app import database, models, journey_policy as p, journey_service as s
from app.main import app, create_token


@pytest.mark.parametrize('theme', ['genz', 'zillenial', 'millennial'])
@pytest.mark.parametrize('purpose', sorted(p.PURPOSES))
def test_theme_never_changes_canonical_purpose(theme, purpose):
    data = {'welcome': {'theme': theme}, 'purposes': {'selected': [purpose]}}
    assert p.validate_section('purposes', {'selected': [purpose]}, data, complete=True)['selected'] == [purpose]
    assert ('boundaries' in p.visible_steps(data)) == (purpose in p.ROMANTIC)
    assert p.catalog_for(purpose) == p.catalog_for(purpose, False)


@pytest.mark.parametrize('field', sorted(p.OPTIONS))
def test_all_curated_fields_reject_unknown_duplicate_and_over_limit(field):
    first = p.OPTIONS[field][0]
    assert p.choices(field, [first]) == [first]
    for invalid in [['unrecognized-canonical-id'], [first, first], [first] * 21, 'string', [1]]:
        with pytest.raises(ValueError): p.choices(field, invalid)


@pytest.mark.parametrize('value', [0, 20017, -1, float('inf'), float('nan'), True, '25'])
def test_invalid_radius(value):
    with pytest.raises(ValueError): p.discovery({'mode': 'radius', 'radius_km': value})


@pytest.mark.parametrize('value', [1, 5, 25, 100, 1000, 10000, 20016])
def test_free_radius_boundaries(value):
    assert p.discovery({'mode': 'radius', 'radius_km': value})['radius_km'] == value


@pytest.mark.parametrize('purpose', sorted(p.PURPOSES))
def test_catalog_paid_fields_authoritative_and_sensitive_not_released(purpose):
    for field in p.catalog_for(purpose, True):
        if field['field'] in p.SENSITIVE: assert field['enabled'] is False
    for field in p.catalog_for(purpose, False):
        if field['premium']: assert field['enabled'] is False


@pytest.mark.parametrize('field', ['age', 'height'])
@pytest.mark.parametrize('mode', ['exclude', 'invalid'])
def test_ranges_reject_exclusion(field, mode):
    with pytest.raises(ValueError): p.criteria({field: {'mode': mode, 'min': 18, 'max': 30}}, [field], True)


def test_purpose_limit_exploring_and_private_scope_cleanup_policy():
    with pytest.raises(ValueError): p.validate_section('purposes', {'selected': ['dating', 'long_term', 'marriage', 'friendship']}, {})
    with pytest.raises(ValueError): p.validate_section('purposes', {'selected': []}, {}, complete=True)
    assert p.validate_section('purposes', {'selected': [], 'exploring_confirmed': True}, {}, complete=True)['selected'] == ['exploring']
    assert {'skills'} <= p.relevant_lifestyle(['friendship_online'])
    assert {'travel_style', 'travel_budget'} <= p.relevant_lifestyle(['travel'])


def test_hard_limits_unknown_exclusion_and_soft_never_remove():
    assert not p.hard_criteria({'languages': {'mode': 'exclude', 'values': ['en']}}, {}, False)
    assert p.hard_criteria({'age': {'mode': 'preferred', 'min': 18, 'max': 25}}, {'age': 40}, False)
    assert not p.hard_criteria({'age': {'mode': 'required', 'min': 18, 'max': 25}}, {'age': 40}, False)


def test_p2_default_off_and_never_romantic():
    a = {'purposes': {'selected': ['exploring']}, 'privacy': {}}
    b = {'purposes': {'selected': ['dating']}, 'privacy': {}}
    assert p.routes(a, b, 'exploring') is None
    a['privacy']['friendship_fallback'] = True
    b['privacy']['friendship_discovery'] = True
    assert p.routes(a, b, 'exploring') == (2, 'friendship')
    a['purposes']['selected'] = ['dating']
    assert p.routes(a, b, 'dating') is None


@pytest.mark.parametrize('days', [None, -1, 0, 7, 29, 30, 31])
def test_recency_missing_future_and_thirty_day_cutoff(days):
    now = s.now(); stamp = None if days is None else now - timedelta(days=days)
    assert p.saved_constraints({}, {}, False, SimpleNamespace(last_active_at=stamp), False, 'friendship', now) == (days is not None and 0 <= days < 30)


@pytest.fixture
def client():
    import asyncio
    from app.main import _bg_tasks
    async def drain_background():
        if _bg_tasks:
            await asyncio.gather(*tuple(_bg_tasks), return_exceptions=True)
    with TestClient(app) as c:
        yield c
        # Message acknowledgements deliberately precede background processing.
        # Join that work before the global fixture truncates the test tables.
        c.portal.call(drain_background)


@pytest.fixture
def people(monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setenv('RAAHI_VERIFICATION_FERNET_KEY', Fernet.generate_key().decode())
    with database.SessionLocal() as db:
        users = [models.User(username=f'journey{n}', email=f'journey{n}@example.test', hashed_password='unused', full_name=f'Member {n}', ai_provider_processing_enabled=False) for n in range(5)]
        db.add_all(users); db.commit()
        monkeypatch.setenv('RAAHI_VERIFICATION_REVIEWER_IDS', str(users[-1].id))
        yield db, users


def headers(user): return {'Authorization': 'Bearer ' + create_token(user.id)}
def patch(client, user, section, value, complete=False, **kwargs):
    old = client.get('/api/v1/journey', headers=headers(user)); assert old.status_code == 200, old.text
    return client.patch('/api/v1/journey', headers=headers(user), json={'request_id': uuid.uuid4().hex, 'revision': old.json()['revision'], 'section': section, 'value': value, 'complete': complete, **kwargs})


def ready(db, user, purpose='friendship'):
    profile = models.UserProfile(user_id=user.id, date_of_birth=date(1995, 1, 1), gender='female', era='genz', city='')
    proof = models.UserVerification(user_id=user.id, verification_type='id_govt', status='passed', details_json=json.dumps({'review': {'decision': 'approve', 'date_of_birth': '1995-01-01'}}))
    db.add_all([profile, proof]); db.flush()
    photo = models.ProfilePhoto(profile_id=profile.id, storage_key=uuid.uuid4().hex, photo_url='/uploads/profiles/test-'+str(user.id)+'.jpg', is_primary=True, display_order=1)
    db.add(photo); db.flush()
    db.add(models.JourneyPhotoReview(photo_id=photo.id, status='approved'))
    data = {'welcome': {'theme': 'genz'}, 'identity': {'display_name': user.full_name, 'date_of_birth': '1995-01-01', 'gender': 'female'}, 'introduction': {'bio': 'A reviewed introduction', 'languages': ['en']}, 'purposes': {'selected': [purpose]}, 'boundaries': {'romantic_genders': ['everyone']}, 'interests': {'interests': ['books']}, 'privacy': {}, 'preferences': {'criteria': {}, 'discovery': {'mode': 'global'}, 'by_intent': {}}}
    data['purpose_catalog_version'] = p.CATALOG['version']
    data['review'] = {'confirmed': True}
    row = models.JourneyState(user_id=user.id, data=data, completed=p.visible_steps(data), published=True, assured_dob=date(1995, 1, 1), verification_id=proof.id, safety_state='clear', content_status='approved', last_active_at=s.now())
    db.add(row); db.commit(); return row


def test_auth_required_pending_no_discovery_and_client_cannot_grant_flags(client, people):
    _, users = people; user = users[0]
    assert client.get('/api/v1/journey').status_code == 401
    assert client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(user)).status_code == 403
    assert patch(client, user, 'privacy', {'training': True}).status_code == 422
    assert patch(client, user, 'identity', {'display_name': 'Hi', 'date_of_birth': '2015-01-01', 'gender': 'female'}, True).status_code == 422
    assert client.post('/api/v1/journey/publish', headers=headers(user), json={'revision': 0}).status_code == 403


def test_draft_idempotence_cross_session_and_conflict(client, people):
    _, users = people; user = users[0]; h = headers(user)
    old = client.get('/api/v1/journey', headers=h).json()
    body = {'request_id': uuid.uuid4().hex, 'revision': old['revision'], 'section': 'welcome', 'value': {'theme': 'millennial'}, 'complete': True}
    first = client.patch('/api/v1/journey', headers=h, json=body); assert first.status_code == 200, first.text
    assert client.patch('/api/v1/journey', headers=h, json=body).json()['revision'] == first.json()['revision']
    changed = {**body, 'request_id': uuid.uuid4().hex, 'value': {'theme': 'genz'}}
    assert client.patch('/api/v1/journey', headers=h, json=changed).status_code == 409
    assert client.get('/api/v1/journey', headers=h).json()['data']['welcome']['theme'] == 'millennial'


def test_scope_removal_atomic_confirmation_and_private_retention(client, people):
    db, users = people; user = users[0]
    assert patch(client, user, 'purposes', {'selected': ['friendship_online']}, True).status_code == 200
    assert patch(client, user, 'lifestyle', {'skills': ['coding']}, True).status_code == 200
    assert patch(client, user, 'purposes', {'selected': ['dating']}, True).status_code == 409
    result = patch(client, user, 'purposes', {'selected': ['dating']}, True, confirm_scope_removal=True)
    assert result.status_code == 200 and 'skills' not in result.json()['data']['lifestyle']


def test_photos_real_decode_private_pending_moderation_and_durable_bytes(client, people):
    db, users = people; a, b, *_, reviewer = users
    assert patch(client, a, 'identity', {'display_name': 'Alice', 'date_of_birth': '1995-01-01', 'gender': 'female'}, True).status_code == 200
    invalid = client.post('/api/v1/journey/photos', headers=headers(a), files={'file': ('fake.jpg', b'not an image', 'image/jpeg')}); assert invalid.status_code == 422
    image = Image.new('RGB', (60, 60), 'purple'); output = io.BytesIO(); image.save(output, 'PNG')
    uploaded = client.post('/api/v1/journey/photos', headers=headers(a), files={'file': ('photo.png', output.getvalue(), 'image/png')}); assert uploaded.status_code == 201, uploaded.text
    photo = uploaded.json()['photos'][0]; assert photo['status'] == 'pending'
    assert client.get(photo['url'], headers=headers(b)).status_code == 404
    private = client.get(photo['url'], headers=headers(a)); assert private.status_code == 200
    assert not Image.open(io.BytesIO(private.content)).getexif()
    assert client.post(f"/api/v1/journey/review/photos/{photo['id']}", headers=headers(a), json={'decision': 'approve', 'reason': 'Looks fine'}).status_code == 403
    assert client.post(f"/api/v1/journey/review/photos/{photo['id']}", headers=headers(reviewer), json={'decision': 'approve', 'reason': 'Photo reviewed'}).status_code == 200
    assert client.put('/api/v1/journey/photos/order', headers=headers(a), json={'ids': [photo['id']]}).status_code == 200
    assert client.delete(f"/api/v1/journey/photos/{photo['id']}", headers=headers(a)).status_code == 200
    assert client.get(photo['url'], headers=headers(a)).status_code == 404


def test_discovery_privacy_cursor_binding_and_fresh_block(client, people):
    db, users = people; a, b, c = users[:3]
    for u in [a, b, c]: ready(db, u)
    first = client.get('/api/v1/journey/discovery?purpose=friendship&limit=1', headers=headers(a)); assert first.status_code == 200, first.text
    result = first.json(); assert len(result['profiles']) == 1 and result['next_cursor']
    card = result['profiles'][0]
    assert not {'date_of_birth', 'preferences', 'latitude', 'longitude', 'score', 'compatibility_score'} & set(card)
    assert card['interests'] == [] and card['languages'] == []
    assert 'total' not in result
    url = '/api/v1/journey/discovery?purpose=friendship&limit=1&cursor=' + result['next_cursor']
    assert client.get(url, headers=headers(b)).status_code == 409
    assert client.post('/api/v1/blocks', headers=headers(b), json={'blocked_id': a.id}).status_code in [200, 201]
    assert client.get(f'/api/v1/journey/profiles/{b.id}?purpose=friendship', headers=headers(a)).status_code == 404
    assert client.get(url, headers=headers(a)).status_code == 409


def test_pending_review_explicit_publication_discovery_and_restriction(client, people):
    db, users = people
    a, b = users[:2]
    ready(db, a)
    target = ready(db, b)
    target.safety_state = target.content_status = 'pending'
    target.published = False
    for photo, review in s.photos(db, b.id):
        review.status = 'pending'
    db.commit()
    feed_url = '/api/v1/journey/discovery?purpose=friendship'
    assert client.get(feed_url, headers=headers(a)).json()['profiles'] == []
    assert patch(client, b, 'review', {'confirmed': True}, True).status_code == 200
    current = client.get('/api/v1/journey', headers=headers(b)).json()
    published = client.post('/api/v1/journey/publish', headers=headers(b), json={'revision': current['revision']})
    assert published.status_code == 200, published.text
    cards = client.get(feed_url, headers=headers(a)).json()['profiles']
    assert [card['user_id'] for card in cards] == [b.id]
    assert cards[0]['review_pending'] is True
    assert cards[0]['bio'] == ''
    assert cards[0]['photo_url'].endswith('/content')
    assert cards[0]['photo_review_status'] == 'pending'
    db.expire_all()
    db.get(models.JourneyState, b.id).safety_state = 'restricted'
    db.commit()
    assert client.get(feed_url, headers=headers(a)).json()['profiles'] == []


def test_mutual_acceptance_before_chat_and_revoke_stops_chat(client, people):
    db, users = people; a, b = users[:2]
    ready(db, a); ready(db, b)
    body = {'request_id': uuid.uuid4().hex, 'candidate_id': b.id, 'purpose': 'friendship', 'priority': 1}
    request = client.post('/api/v1/journey/connections', headers=headers(a), json=body); assert request.status_code == 201, request.text
    pending = request.json(); assert pending['chat_id'] is None and pending['status'] == 'pending'
    assert client.post('/api/v1/journey/connections', headers=headers(a), json=body).json()['id'] == pending['id']
    assert client.post(f"/api/v1/journey/connections/{pending['id']}/respond", headers=headers(a), json={'action': 'accept'}).status_code == 403
    accepted = client.post(f"/api/v1/journey/connections/{pending['id']}/respond", headers=headers(b), json={'action': 'accept'}); assert accepted.status_code == 200, accepted.text
    chat_id = accepted.json()['chat_id']; assert chat_id
    assert s.chat_allowed(db, chat_id, a.id)
    revoked = client.post(f"/api/v1/journey/connections/{pending['id']}/respond", headers=headers(a), json={'action': 'revoke'}); assert revoked.status_code == 200
    db.expire_all(); assert not s.chat_allowed(db, chat_id, a.id)
    assert client.post('/api/v1/journey/interactions', headers=headers(a), json={'event_id': uuid.uuid4().hex, 'candidate_id': b.id, 'purpose': 'friendship', 'action': 'UNDO'}).status_code == 409


def test_bilateral_hard_criteria_premium_unknowns_and_no_auto_relax(client, people):
    db, users = people; a, b = users[:2]; ready(db, a); target = ready(db, b)
    assert patch(client, a, 'preferences', {'criteria': {'age': {'mode': 'required', 'min': 18, 'max': 22}}, 'discovery': {'mode': 'global'}, 'by_intent': {}}, True).status_code == 200
    feed = client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(a)); assert feed.status_code == 200 and feed.json()['profiles'] == []
    other = client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(b)); assert other.status_code == 200 and other.json()['profiles'] == []
    assert patch(client, a, 'preferences', {'criteria': {}, 'discovery': {'mode': 'radius', 'radius_km': 25}, 'by_intent': {}}).status_code == 422
    assert patch(client, a, 'preferences', {'criteria': {}, 'discovery': {'mode': 'global'}, 'by_intent': {'friendship': {'criteria': {'country': {'mode': 'required', 'values': ['India']}}}}}).status_code == 422


@pytest.mark.parametrize("hold", [True, False])
def test_moderation_requires_bound_manually_reviewed_proof_and_revalidation(client, people, monkeypatch, hold):
    monkeypatch.setenv("RAAHI_REVIEW_HOLD", str(hold).lower())
    db, users = people; a, reviewer = users[0], users[-1]; row = ready(db, a); h = headers(reviewer)
    assert client.post(f'/api/v1/journey/review/{a.id}', headers=h, json={'revision': row.revision, 'decision': 'approve', 'adult_age_confirmed': False, 'verification_id': row.verification_id, 'reason': 'Reviewed documents'}).status_code == 422
    approved = client.post(f'/api/v1/journey/review/{a.id}', headers=h, json={'revision': row.revision, 'decision': 'approve', 'adult_age_confirmed': True, 'verification_id': row.verification_id, 'reason': 'Reviewed documents'}); assert approved.status_code == 200, approved.text
    assert patch(client, a, 'identity', {'display_name': 'Alice', 'date_of_birth': '1996-01-01', 'gender': 'female'}, True).status_code == 200
    db.expire_all(); row = db.get(models.JourneyState, a.id); assert row.assured_dob is None and row.published is hold
    # The released browsing policy permits adult drafts while moderation is pending.
    assert client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(a)).status_code == 200
    assert client.post('/api/v1/journey/publish', headers=headers(a), json={'revision': row.revision}).status_code == (200 if hold else 403)


def test_consents_timestamped_withdrawal_preserves_safety_decisions(client, people):
    db, users = people; a = users[0]; ready(db, a)
    assert patch(client, a, 'privacy', {'personalization': True}).status_code == 200
    response = client.delete('/api/v1/journey/learning', headers=headers(a)); assert response.status_code == 200
    db.expire_all(); consent = db.query(models.JourneyEvent).filter_by(user_id=a.id, action='CONSENT_CHANGED').first()
    assert consent and consent.created_at and consent.details['version'] == p.CONSENT_VERSION
    assert not response.json()['data']['privacy']['personalization']


def test_publish_and_reactivation_are_idempotent(client, people):
    db, users = people; a = users[0]; row = ready(db, a)
    row.published = False; db.commit()
    first = client.post('/api/v1/journey/publish', headers=headers(a), json={'revision': row.revision})
    assert first.status_code == 200, first.text
    again = client.post('/api/v1/journey/publish', headers=headers(a), json={'revision': row.revision})
    assert again.status_code == 200 and again.json()['revision'] == first.json()['revision']
    assert client.post('/api/v1/journey/reactivate', headers=headers(a)).json()['revision'] == first.json()['revision']


def test_p2_invitation_stays_friendship_and_rechecks_current_choices(client, people):
    db, users = people; a, b = users[:2]; first = ready(db, a, 'exploring'); second = ready(db, b, 'dating')
    first.data = {**first.data, 'privacy': {'friendship_fallback': True}}; second.data = {**second.data, 'privacy': {'friendship_discovery': True}}; db.commit()
    feed = client.get('/api/v1/journey/discovery?purpose=exploring&priority=2', headers=headers(a)); assert feed.status_code == 200, feed.text
    assert [c['purpose'] for c in feed.json()['profiles']] == ['friendship']
    request = client.post('/api/v1/journey/connections', headers=headers(a), json={'request_id': uuid.uuid4().hex, 'candidate_id': b.id, 'purpose': 'exploring', 'priority': 2}); assert request.status_code == 201
    assert request.json()['purpose'] == 'friendship'
    assert patch(client, b, 'privacy', {'friendship_discovery': False}).status_code == 200
    assert client.post(f"/api/v1/journey/connections/{request.json()['id']}/respond", headers=headers(b), json={'action': 'accept'}).status_code == 403


def test_passes_isolate_priority_and_hide_all_is_irreversible(client, people):
    db, users = people; a, b = users[:2]; ready(db, a); ready(db, b)
    body = {'event_id': uuid.uuid4().hex, 'candidate_id': b.id, 'purpose': 'friendship', 'priority': 1, 'action': 'PASS'}
    assert client.post('/api/v1/journey/interactions', headers=headers(a), json=body).status_code == 200
    assert client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(a)).json()['profiles'] == []
    undo = {**body, 'event_id': uuid.uuid4().hex, 'action': 'UNDO'}
    assert client.post('/api/v1/journey/interactions', headers=headers(a), json=undo).status_code == 200
    assert client.post('/api/v1/journey/interactions', headers=headers(a), json=undo).json()['duplicate'] is True
    assert client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(a)).json()['profiles']
    assert client.post('/api/v1/journey/interactions', headers=headers(a), json={**body, 'event_id': uuid.uuid4().hex, 'action': 'HIDE_ALL'}).status_code == 200
    assert client.post('/api/v1/journey/interactions', headers=headers(a), json={**undo, 'event_id': uuid.uuid4().hex}).status_code in [404, 409]


def test_expired_entitlement_dormant_and_free_deletion(client, people):
    db, users = people; a = users[0]; row = ready(db, a)
    db.add(models.JourneyEntitlement(user_id=a.id, expires_at=s.now() + timedelta(days=1), provider_reference='test-only-provider'))
    db.commit()
    preferences = {'criteria': {}, 'discovery': {'mode': 'global'}, 'by_intent': {'friendship': {'criteria': {'country': {'mode': 'required', 'values': ['India']}}}}}
    assert patch(client, a, 'preferences', preferences).status_code == 200
    entitlement = db.get(models.JourneyEntitlement, a.id); entitlement.expires_at = s.now() - timedelta(seconds=1); db.commit()
    own = client.get('/api/v1/journey', headers=headers(a)).json(); assert own['dormant_preferences'] and not own['premium']
    deleted = client.delete('/api/v1/journey/preferences', headers=headers(a)); assert deleted.status_code == 200 and not deleted.json()['dormant_preferences']


def test_learning_snapshot_only_authorized_public_fields_at_event_time(client, people):
    db, users = people; a, b = users[:2]; actor = ready(db, a); target = ready(db, b)
    actor.data = {**actor.data, 'privacy': {'personalization': True}}; target.data = {**target.data, 'privacy': {'share_interests': True}, 'communication': {'availability': ['weekends']}, 'lifestyle': {'religion': 'private'}}; db.commit()
    event_id = uuid.uuid4().hex
    response = client.post('/api/v1/journey/interactions', headers=headers(a), json={'event_id': event_id, 'candidate_id': b.id, 'purpose': 'friendship', 'action': 'LIKE'})
    assert response.status_code == 200, response.text
    db.expire_all(); event = db.get(models.JourneyEvent, f'{a.id}:{event_id}')
    assert event.details['candidate_snapshot'] == {'age': p.age('1995-01-01'), 'interests': ['books']}
    target.data = {**target.data, 'interests': {'interests': ['music']}}; db.commit(); db.refresh(event)
    assert event.details['candidate_snapshot']['interests'] == ['books']


def test_weekly_reminders_opt_in_deduplicated_and_never_activity(client, people):
    db, users = people; a, b = users[:2]; one = ready(db, a); two = ready(db, b)
    one.last_active_at = s.now() - timedelta(days=8); two.last_active_at = one.last_active_at
    one.data = {**one.data, 'privacy': {'reminders': True}}; db.commit(); stamp = one.last_active_at
    s.inactivity_reminders(); s.inactivity_reminders(); db.expire_all()
    assert db.query(models.JourneyEvent).filter_by(action='INACTIVITY_REMINDER', user_id=a.id).count() == 1
    assert db.query(models.JourneyEvent).filter_by(action='INACTIVITY_REMINDER', user_id=b.id).count() == 0
    assert db.get(models.JourneyState, a.id).last_active_at == stamp


def test_private_evidence_survives_missing_disk_and_deletes_ciphertext(people, monkeypatch, tmp_path):
    from app import verification_storage as storage
    db, users = people; monkeypatch.setenv('RAAHI_VERIFICATION_STORAGE_DIR', str(tmp_path))
    content = b'private-test-evidence'; key = storage.save_evidence(content)
    encrypted = storage.evidence_path(key).read_bytes(); assert content not in encrypted
    db.add(models.VerificationEvidenceAsset(evidence_key=key, user_id=users[0].id, encrypted_content=encrypted)); db.commit()
    storage.evidence_path(key).unlink(); assert storage.read_evidence(key) == content
    assert storage.delete_evidence(key); db.expire_all(); assert db.get(models.VerificationEvidenceAsset, key) is None


def test_location_city_derived_and_hard_radius_cannot_lose_city(client, people):
    _, users = people; a = users[0]
    result = patch(client, a, 'location', {'city_id': '1', 'public_city': 'Fake city'})
    assert result.status_code == 200 and result.json()['data']['location']['public_city'] == p.CITIES['1']['label']
    result = patch(client, a, 'preferences', {'criteria': {}, 'discovery': {'mode': 'radius', 'radius_km': 100}, 'by_intent': {}})
    assert result.status_code == 200
    assert patch(client, a, 'location', {'city_id': ''}).status_code in [422, 429]


@pytest.mark.parametrize('field,value', [('gender', ['female']), ('display_name', 123), ('pronouns', {}), ('date_of_birth', 1995), ('display_name', True), ('pronouns', False)])
def test_identity_field_types_fail_closed(field, value):
    with pytest.raises(ValueError): p.validate_section('identity', {field: value}, {})


def test_related_purpose_acceptance_independent_of_canonical_pair_direction(client, people):
    db, users = people; recipient, sender = users[:2]; first = ready(db, recipient, 'long_term'); second = ready(db, sender, 'dating')
    for row in [first, second]: row.data = {**row.data, 'boundaries': {'romantic_genders': ['everyone'], 'allow_related_romance': True}}
    db.commit()
    sent = client.post('/api/v1/journey/connections', headers=headers(sender), json={'request_id': uuid.uuid4().hex, 'candidate_id': recipient.id, 'purpose': 'dating'})
    assert sent.status_code == 201, sent.text
    accepted = client.post(f"/api/v1/journey/connections/{sent.json()['id']}/respond", headers=headers(recipient), json={'action': 'accept'})
    assert accepted.status_code == 200 and accepted.json()['chat_id'], accepted.text


def test_paid_geography_search_uses_city_metadata_and_saved_limits(client, people):
    db, users = people; a, b = users[:2]; ready(db, a); target = ready(db, b)
    target.data = {**target.data, 'location': {'city_id': '1'}}
    db.add(models.JourneyEntitlement(user_id=a.id, expires_at=s.now() + timedelta(days=1), provider_reference='test-paid-search')); db.commit()
    body = {'purpose': 'friendship', 'criteria': {'country': {'mode': 'required', 'values': [p.CITIES['1']['country']]}}}
    found = client.post('/api/v1/journey/discovery/search', headers=headers(a), json=body)
    assert found.status_code == 200 and len(found.json()['profiles']) == 1, found.text
    assert patch(client, a, 'preferences', {'criteria': {'age': {'mode': 'required', 'min': 18, 'max': 20}}, 'discovery': {'mode': 'global'}, 'by_intent': {}}).status_code == 200
    assert client.post('/api/v1/journey/discovery/search', headers=headers(a), json=body).json()['profiles'] == []


def test_real_message_api_requires_purpose_acceptance_and_historical_reads_survive_revocation(client, people):
    db, users = people; a, b = users[:2]; ready(db, a); ready(db, b)
    a.ai_provider_processing_enabled = b.ai_provider_processing_enabled = False; db.commit()
    invitation = client.post('/api/v1/journey/connections', headers=headers(a), json={'request_id': uuid.uuid4().hex, 'candidate_id': b.id, 'purpose': 'friendship'}).json()
    accepted = client.post(f"/api/v1/journey/connections/{invitation['id']}/respond", headers=headers(b), json={'action': 'accept'}).json(); chat = accepted['chat_id']
    sent = client.post('/messages', headers=headers(a), json={'chat_id': chat, 'content': 'Hello from an accepted friendship'})
    assert sent.status_code == 201, sent.text
    summary = client.get('/chats', headers=headers(b)); assert summary.status_code == 200 and summary.json()[0]['can_message'] is True
    assert client.post(f"/api/v1/journey/connections/{invitation['id']}/respond", headers=headers(b), json={'action': 'revoke'}).status_code == 200
    assert client.post('/messages', headers=headers(a), json={'chat_id': chat, 'content': 'Should not be saved'}).status_code == 403
    history = client.get(f'/messages/{chat}', headers=headers(a)); assert history.status_code == 200 and len(history.json()) == 1
    assert client.get('/chats', headers=headers(a)).json()[0]['can_message'] is False


def test_legacy_active_match_is_not_a_purpose_consent_bypass(people):
    from app.main import save_message
    db, users = people; a, b = users[:2]
    for user in [a, b]:
        db.add(models.UserProfile(user_id=user.id, date_of_birth=date(1995, 1, 1), gender='female', city='', era='genz'))
    chat = models.Chat(user1_id=a.id, user2_id=b.id); db.add(chat); db.flush()
    db.add(models.Match(user1_id=a.id, user2_id=b.id, chat_id=chat.id, is_active=True)); db.commit()
    assert save_message(db, a.id, chat.id, 'No consent') is None
    assert db.query(models.Message).filter_by(chat_id=chat.id).count() == 0


def test_legacy_id_badge_and_changed_dob_can_submit_fresh_government_evidence(client, people):
    db, users = people; a, reviewer = users[0], users[-1]
    assert patch(client, a, 'identity', {'display_name': 'Alice', 'date_of_birth': '1995-01-01', 'gender': 'female'}, True).status_code == 200
    profile = db.query(models.UserProfile).filter_by(user_id=a.id).one(); profile.is_id_verified = True
    db.add(models.UserVerification(user_id=a.id, verification_type='id_college', status='passed')); db.commit()
    image = io.BytesIO(); Image.new('RGB', (40, 40), 'blue').save(image, 'PNG')
    def submit(): return client.post('/api/v1/verification/id', headers=headers(a), data={'id_type': 'id_govt'}, files={'file': ('id.png', image.getvalue(), 'image/png')})
    first = submit(); assert first.status_code == 201, first.text
    decision = client.post(f"/api/v1/reviewer/verifications/{first.json()['verification_id']}/decision", headers=headers(reviewer), json={'decision': 'approve', 'reason': 'Government ID reviewed'})
    assert decision.status_code == 200, decision.text
    assert client.get('/api/v1/journey', headers=headers(a)).json()['government_id_required'] is False
    assert patch(client, a, 'identity', {'display_name': 'Alice', 'date_of_birth': '1996-01-01', 'gender': 'female'}, True).status_code == 200
    assert client.get('/api/v1/journey', headers=headers(a)).json()['government_id_required'] is True
    fresh = submit(); assert fresh.status_code == 201, fresh.text


def test_five_hundred_profile_retrieval_is_bounded_and_cursor_has_no_duplicates(client, people):
    from sqlalchemy import event
    import time
    db, users = people; actor = users[0]; template = ready(db, actor)
    group = [models.User(username=f'load_case_{n}', email=f'load_case_{n}@example.test', hashed_password='unused', full_name=f'Load case {n}') for n in range(500)]
    db.add_all(group); db.flush()
    profiles = [models.UserProfile(user_id=u.id, date_of_birth=date(1995, 1, 1), gender='female', city='', era='genz') for u in group]
    proofs = [models.UserVerification(user_id=u.id, verification_type='id_govt', status='passed', details_json=json.dumps({'review': {'decision': 'approve', 'date_of_birth': '1995-01-01'}})) for u in group]
    db.add_all(profiles + proofs); db.flush()
    photos = [models.ProfilePhoto(profile_id=profile.id, storage_key=uuid.uuid4().hex, photo_url=f'/uploads/profiles/load_{u.id}.jpg', is_primary=True, display_order=1) for u, profile in zip(group, profiles)]
    db.add_all(photos); db.flush()
    stamp = s.now()
    for user, proof, photo in zip(group, proofs, photos):
        data = copy.deepcopy(template.data); data['identity']['display_name'] = user.full_name
        db.add(models.JourneyPhotoReview(photo_id=photo.id, status='approved'))
        db.add(models.JourneyState(user_id=user.id, data=data, completed=p.visible_steps(data), published=True, assured_dob=date(1995, 1, 1), verification_id=proof.id, safety_state='clear', content_status='approved', last_active_at=stamp))
    db.commit()
    queries = []
    def count(*args): queries.append(1)
    event.listen(database.engine, 'before_cursor_execute', count)
    started = time.monotonic()
    try:
        first = client.get('/api/v1/journey/discovery?purpose=friendship&limit=20', headers=headers(actor))
    finally:
        event.remove(database.engine, 'before_cursor_execute', count)
    elapsed = time.monotonic() - started
    assert first.status_code == 200 and len(first.json()['profiles']) == 20, first.text
    assert len(queries) < 150, f'Retrieval should batch the pool rather than query each candidate: {len(queries)} queries'
    second = client.get('/api/v1/journey/discovery?purpose=friendship&limit=20&cursor=' + first.json()['next_cursor'], headers=headers(actor))
    assert second.status_code == 200 and len(second.json()['profiles']) == 20
    assert not {c['user_id'] for c in first.json()['profiles']} & {c['user_id'] for c in second.json()['profiles']}
    print(f'500-profile retrieval: {elapsed:.3f}s, {len(queries)} SQL statements, two distinct pages')


def test_womans_super_like_allows_one_text_then_requires_acceptance(client, people):
    db, users = people; a, b = users[:2]; ready(db, a); ready(db, b)
    body = {'request_id': uuid.uuid4().hex, 'candidate_id': b.id, 'purpose': 'friendship', 'super_like': True}
    response = client.post('/api/v1/journey/connections', headers=headers(a), json=body)
    assert response.status_code == 201, response.text
    invitation = response.json(); chat = invitation['chat_id']; assert chat
    assert invitation['status'] == 'pending' and invitation['super_like'] is True
    assert db.query(models.Match).count() == 0
    db.rollback()
    assert client.post('/api/v1/journey/connections', headers=headers(a), json=body).json()['id'] == invitation['id']
    assert client.post('/messages', headers=headers(b), json={'chat_id': chat, 'content': 'Cannot reply yet'}).status_code == 403
    assert client.post('/messages', headers=headers(a), json={'chat_id': chat, 'content': 'An opening hello'}).status_code == 201
    assert client.post('/messages', headers=headers(a), json={'chat_id': chat, 'content': 'Cannot send a second ping'}).status_code == 403
    assert client.get('/chats', headers=headers(a)).json()[0]['can_message'] is False
    assert len(client.get(f'/messages/{chat}', headers=headers(b)).json()) == 1
    assert client.post(f"/api/v1/journey/connections/{invitation['id']}/respond", headers=headers(b), json={'action': 'accept'}).status_code == 200
    assert client.post('/messages', headers=headers(b), json={'chat_id': chat, 'content': 'Accepted, hello back'}).status_code == 201


def test_man_cannot_use_super_like_opening_exception(client, people):
    db, users = people; a, b = users[:2]; actor = ready(db, a); ready(db, b)
    data = copy.deepcopy(actor.data); data['identity']['gender'] = 'male'; actor.data = data
    db.query(models.UserProfile).filter_by(user_id=a.id).one().gender = 'male'; db.commit()
    response = client.post('/api/v1/journey/connections', headers=headers(a), json={'request_id': uuid.uuid4().hex, 'candidate_id': b.id, 'purpose': 'friendship', 'super_like': True})
    assert response.status_code == 403, response.text
    assert db.query(models.Chat).count() == 0


def test_declined_super_like_cannot_send_opening_message(client, people):
    db, users = people; a, b = users[:2]; ready(db, a); ready(db, b)
    invitation = client.post('/api/v1/journey/connections', headers=headers(a), json={'request_id': uuid.uuid4().hex, 'candidate_id': b.id, 'purpose': 'friendship', 'super_like': True}).json()
    assert client.post(f"/api/v1/journey/connections/{invitation['id']}/respond", headers=headers(b), json={'action': 'decline'}).status_code == 200
    assert client.post('/messages', headers=headers(a), json={'chat_id': invitation['chat_id'], 'content': 'Not allowed'}).status_code == 403


@pytest.mark.parametrize('retired', sorted(p.RETIRED_PURPOSES))
def test_retired_purposes_cannot_be_selected(client, people, retired):
    _, users = people
    assert patch(client, users[0], 'purposes', {'selected': [retired]}, True).status_code == 422


def test_catalog_has_seven_options_with_separate_friendship_and_travel_filters():
    assert p.PURPOSES == {'dating', 'long_term', 'marriage', 'friendship', 'friendship_online', 'travel', 'exploring'}
    fields = {item['field'] for item in p.catalog_for('friendship')}
    assert {'communication', 'activities'} <= fields
    assert 'skills' not in fields
    assert 'skills' in {item['field'] for item in p.catalog_for('friendship_online')}
    assert {'travel_style', 'travel_budget'} <= {item['field'] for item in p.catalog_for('travel')}
    assert not p.PROFESSIONAL_FIELDS & set(p.OPTIONS)


def test_saved_social_choices_merge_once_and_require_filter_review(client, people):
    db, users = people; a = users[0]; row = ready(db, a)
    data = copy.deepcopy(row.data)
    data['purposes']['selected'] = ['travel', 'learning', 'conversation']
    data['purpose_catalog_version'] = 'journey-2'
    common = {'age': {'mode': 'required', 'min': 25, 'max': 35}}
    old_scoped = {'travel': {'criteria': {'travel_style': {'mode': 'required', 'values': ['planned']}}}}
    data['preferences'].update(criteria=common, by_intent=old_scoped)
    row.data = data; db.commit()
    response = client.get('/api/v1/journey', headers=headers(a)); assert response.status_code == 200
    result = response.json(); assert result['data']['purposes']['selected'] == []
    assert client.get('/api/v1/journey/discovery?purpose=travel', headers=headers(a)).status_code == 403
    assert result['published'] is False and result['can_publish'] is False and result['next_step'] == 'purposes'
    assert result['data']['preferences']['criteria'] == common
    assert result['data']['preferences']['by_intent'] == {}
    assert result['purpose_update_message'] and '_retired_purpose_data' not in result['data']
    db.expire_all(); saved = db.get(models.JourneyState, a.id)
    assert saved.data['_retired_multi_purpose_data']['preferences'] == old_scoped
    revision = result['revision']
    assert client.get('/api/v1/journey', headers=headers(a)).json()['revision'] == revision
    assert client.post('/api/v1/journey/publish', headers=headers(a), json={'revision': revision}).status_code == 403


def test_professional_only_draft_does_not_invent_a_new_purpose(client, people):
    db, users = people; a = users[0]; row = ready(db, a, 'business')
    row.data = {**row.data, 'lifestyle': {'skills_needed': ['coding'], 'business_goals': ['collaboration']}}
    db.commit()
    result = client.get('/api/v1/journey', headers=headers(a)).json()
    assert result['data']['purposes']['selected'] == []
    assert result['data']['lifestyle'] == {} and result['published'] is False
    assert result['catalogs'] == {}
    assert patch(client, a, 'purposes', {'selected': ['friendship']}, True).status_code == 200
    assert patch(client, a, 'lifestyle', {'skills_needed': ['coding']}).status_code == 422


def test_retired_professional_connections_do_not_allow_chat_but_preserve_history(client, people):
    db, users = people; a, b = users[:2]; ready(db, a); ready(db, b)
    chat = models.Chat(user1_id=a.id, user2_id=b.id); db.add(chat); db.flush()
    db.add(models.Match(user1_id=a.id, user2_id=b.id, chat_id=chat.id, is_active=True))
    db.add(models.JourneyConnection(first_id=a.id, second_id=b.id, requester_id=a.id, purpose='business', discovery_purpose='business', priority=1, status='accepted', chat_id=chat.id, request_key=uuid.uuid4().hex))
    db.add(models.Message(chat_id=chat.id, sender_id=a.id, content='Historical conversation'))
    db.commit()
    assert client.get('/api/v1/journey/connections', headers=headers(a)).json() == []
    assert client.post('/messages', headers=headers(a), json={'chat_id': chat.id, 'content': 'Not allowed through retired purpose'}).status_code == 403
    history = client.get(f'/messages/{chat.id}', headers=headers(a))
    assert history.status_code == 200 and history.json()[0]['content'] == 'Historical conversation'


def test_merged_friendship_keeps_old_pass_decisions(client, people):
    db, users = people; a, b = users[:2]; ready(db, a); ready(db, b)
    s.add_event(db, a.id, 'PASS', 'conversation', b.id); db.commit()
    result = client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(a))
    assert result.status_code == 200 and result.json()['profiles'] == []


def test_new_travel_choice_does_not_trigger_legacy_conversion(client, people):
    _, users = people; a = users[0]
    selected = patch(client, a, 'purposes', {'selected': ['travel']}, True)
    assert selected.status_code == 200
    result = client.get('/api/v1/journey', headers=headers(a)).json()
    assert result['revision'] == selected.json()['revision']
    assert result['purpose_update_message'] is None
    assert result['data']['purposes']['selected'] == ['travel']


def test_adventure_activity_and_travel_merge_without_becoming_friendship(client, people):
    db, users = people; a = users[0]; row = ready(db, a)
    row.data = {**row.data, 'purposes': {'selected': ['partner_in_crime', 'activities', 'travel']}}
    db.commit()
    result = client.get('/api/v1/journey', headers=headers(a)).json()
    assert result['data']['purposes']['selected'] == []
    assert result['purpose_update_message'] and result['published'] is False
    assert client.get('/api/v1/journey', headers=headers(a)).json()['revision'] == result['revision']


def test_review_hold_minimal_publication_pending_photo_access_and_block(client, people):
    db, users = people
    a, b = users[:2]
    ready(db, a)
    target = ready(db, b)
    target.data = {**target.data, 'review': {'confirmed': True}}
    target.completed = []
    target.assured_dob = target.verification_id = None
    target.safety_state = target.content_status = 'pending'
    target.published = False
    photo, review = s.photos(db, b.id)[0]
    review.status = 'pending'
    db.add(models.ProfilePhotoAsset(photo_id=photo.id, filename='pending.jpg', mime_type='image/jpeg', content=b'profile-photo-test-bytes'))
    db.commit()
    private_url = f'/api/v1/journey/photos/{photo.id}/content'
    assert client.get(private_url, headers=headers(a)).status_code == 404
    current = client.get('/api/v1/journey', headers=headers(b)).json()
    assert current['review_on_hold'] is True
    assert current['can_publish'] is True
    published = client.post('/api/v1/journey/publish', headers=headers(b), json={'revision': current['revision']})
    assert published.status_code == 200, published.text
    cards = client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(a)).json()['profiles']
    assert cards[0]['photo_url'] == private_url
    assert cards[0]['photo_review_status'] == 'pending'
    assert cards[0]['verification_status'] != 'verified'
    image = client.get(private_url, headers=headers(a))
    assert image.status_code == 200 and image.content == b'profile-photo-test-bytes'
    assert client.get(private_url).status_code == 401
    assert client.post('/api/v1/blocks', headers=headers(a), json={'blocked_id': b.id}).status_code in (200, 201)
    assert client.get(private_url, headers=headers(a)).status_code == 404
    assert client.get('/api/v1/journey/discovery?purpose=friendship', headers=headers(a)).json()['profiles'] == []


def test_saved_visibility_enables_final_page_auto_publish_and_live_edits(client, people):
    db, users = people
    user = users[0]
    row = ready(db, user)
    row.published = False
    row.data = {**row.data, 'review': {'confirmed': False}}
    db.commit()
    assert patch(client, user, 'privacy', {'discoverable': True}, True).status_code == 200
    current = client.get('/api/v1/journey', headers=headers(user)).json()
    assert current['auto_publish_ready'] is True
    published = client.post('/api/v1/journey/publish', headers=headers(user), json={'revision': current['revision']})
    assert published.status_code == 200 and published.json()['published'] is True
    for section, value in [('welcome', {'theme': 'millennial'}), ('interests', {'interests': ['books']}), ('introduction', {'bio': 'My updated introduction', 'languages': ['en']}), ('preferences', {'criteria': {}, 'discovery': {'mode': 'global'}, 'by_intent': {}})]:
        changed = patch(client, user, section, value, True)
        assert changed.status_code == 200, changed.text
        assert changed.json()['published'] is True
    hidden = patch(client, user, 'privacy', {'discoverable': False}, True)
    assert hidden.status_code == 200
    assert hidden.json()['auto_publish_ready'] is False
    assert hidden.json()['paused'] is True
    assert client.post('/api/v1/journey/publish', headers=headers(user), json={'revision': hidden.json()['revision']}).status_code == 403


def test_published_profile_four_photo_limit_delete_and_add(client, people):
    db, users = people
    user = users[0]
    ready(db, user)
    image = Image.new('RGB', (30, 30), 'purple')
    output = io.BytesIO(); image.save(output, 'PNG')
    def upload():
        return client.post('/api/v1/journey/photos', headers=headers(user), files={'file': ('photo.png', output.getvalue(), 'image/png')})
    for _ in range(3):
        assert upload().status_code == 201
    assert upload().status_code == 422
    photos = client.get('/api/v1/journey', headers=headers(user)).json()['photos']
    assert len(photos) == 4
    assert client.delete(f"/api/v1/journey/photos/{photos[0]['id']}", headers=headers(user)).status_code == 200
    assert upload().status_code == 201
    current = client.get('/api/v1/journey', headers=headers(user)).json()
    assert len(current['photos']) == 4 and current['published'] is True




def test_career_details_all_purposes_private_until_shared_and_premium_search(client, people):
    db, users = people
    a, b = users[:2]
    ready(db, a, 'exploring'); ready(db, b, 'exploring')
    career = {'profession': 'Software Engineer', 'education': 'Bachelors in Engineering', 'work': 'Platform Lead', 'company': 'Example Company', 'institute': 'Example Institute'}
    saved = patch(client, b, 'lifestyle', career, True)
    assert saved.status_code == 200, saved.text
    assert saved.json()['data']['lifestyle'] == career
    db.expire_all()
    stored = db.query(models.UserProfile).filter_by(user_id=b.id).one()
    assert stored.profession == career['profession'] and stored.education == career['education']
    feed_url = '/api/v1/journey/discovery?purpose=exploring'
    assert client.get(feed_url, headers=headers(a)).json()['profiles'][0]['career'] == {}
    assert patch(client, b, 'privacy', {'discoverable': True, 'share_profession': True, 'share_company': True}, True).status_code == 200
    card = client.get(feed_url, headers=headers(a)).json()['profiles'][0]
    assert card['career'] == {'profession': 'Software Engineer', 'company': 'Example Company'}
    for purpose in p.PURPOSES:
        assert set(career) <= p.relevant_lifestyle([purpose])
        fields = {field['field']: field for field in p.catalog_for(purpose, False)}
        assert fields['profession']['premium'] is True and fields['profession']['enabled'] is False
        assert next(field for field in p.catalog_for(purpose, True) if field['field'] == 'profession')['enabled'] is True
    filters = {'criteria': {}, 'discovery': {'mode': 'global'}, 'by_intent': {'exploring': {'criteria': {'profession': {'mode': 'required', 'values': ['software engineer']}}}}}
    assert patch(client, a, 'preferences', filters, True).status_code == 422
    db.add(models.JourneyEntitlement(user_id=a.id, expires_at=s.now()+timedelta(days=1), provider_reference='local-test-only'))
    db.commit()
    assert patch(client, a, 'preferences', filters, True).status_code == 200
    assert len(client.get(feed_url, headers=headers(a)).json()['profiles']) == 1
    filters['by_intent']['exploring']['criteria']['profession']['values'] = ['Architect']
    assert patch(client, a, 'preferences', filters, True).status_code == 200
    assert client.get(feed_url, headers=headers(a)).json()['profiles'] == []
    assert patch(client, b, 'lifestyle', {**career, 'company': 'x'*101}, True).status_code == 422


def test_new_registration_bundled_cohort_requires_personalization_consent(client, people):
    from app.journey_recommendations import COHORT, enabled, rank
    db, users = people
    registered = client.post('/register', json={'username': 'newmodelmember', 'email': 'newmodelmember@example.test', 'password': 'NewMemberPassword123!'})
    assert registered.status_code == 201, registered.text
    row = db.get(models.JourneyState, registered.json()['id'])
    assert row.data['recommendation_cohort'] == COHORT
    assert enabled(row) is False
    actor = ready(db, users[0], 'exploring')
    target = ready(db, users[1], 'exploring')
    assert rank(actor, [(target,(1,'exploring'))]) == {}
    actor.data = {**actor.data, 'recommendation_cohort': COHORT, 'privacy': {'personalization': True}}
    assert rank(actor, [(target,(1,'exploring'))]) == {}
    target.data = {**target.data, 'privacy': {'personalization': True}}
    scores = rank(actor, [(target,(1,'exploring'))])
    assert target.user_id in scores and isinstance(scores[target.user_id], (int,float))
    actor.data = {**actor.data, 'privacy': {'personalization': False}}
    assert rank(actor, [(target,(1,'exploring'))]) == {}


def test_bundled_recommendations_never_bypass_blocks_or_privacy(client, people):
    from app.journey_recommendations import COHORT
    db, users = people
    a, b = users[:2]
    actor, target = ready(db,a,'exploring'), ready(db,b,'exploring')
    actor.data = {**actor.data, 'recommendation_cohort': COHORT, 'privacy': {'personalization':True}}
    target.data = {**target.data, 'privacy': {'personalization':True}}
    db.commit()
    url='/api/v1/journey/discovery?purpose=exploring'
    feed=client.get(url,headers=headers(a))
    assert feed.status_code==200,feed.text
    assert feed.json()['ranking']=='bundled_recommendations'
    assert len(feed.json()['profiles'])==1
    assert client.post('/api/v1/blocks',headers=headers(a),json={'blocked_id':b.id}).status_code in (200,201)
    assert client.get(url,headers=headers(a)).json()['profiles']==[]


def test_final_completed_save_publishes_atomically_and_retry_does_not_duplicate(client, people):
    db, users = people
    user = users[0]
    row = ready(db, user)
    row.published = False
    row.completed = [step for step in p.visible_steps(row.data) if step not in {'privacy', 'review', 'education_work'}]
    row.data = {**row.data, 'review': {'confirmed': False}, 'privacy': {}}
    db.commit()
    current = client.get('/api/v1/journey', headers=headers(user)).json()
    assert current['published'] is False  # Read-only visits never publish.
    payload = {'request_id': uuid.uuid4().hex, 'revision': current['revision'], 'section': 'privacy', 'value': {'discoverable': True}, 'complete': True}
    result = client.patch('/api/v1/journey', headers=headers(user), json=payload)
    assert result.status_code == 200, result.text
    assert result.json()['published'] is True
    retry = client.patch('/api/v1/journey', headers=headers(user), json=payload)
    assert retry.status_code == 200 and retry.json()['revision'] == result.json()['revision']
    events = db.query(models.JourneyEvent).filter_by(user_id=user.id, action='PROFILE_PUBLISHED').all()
    assert len(events) == 1 and events[0].details['automatic'] is True


@pytest.mark.parametrize('restricted', ['private', 'paused', 'blocked', 'incomplete', 'no_photo'])
def test_completed_save_never_auto_publishes_ineligible_profiles(client, people, restricted):
    db, users = people
    user = users[0]
    row = ready(db, user)
    row.published = False
    row.completed = p.visible_steps(row.data)
    row.data = {**row.data, 'privacy': {'discoverable': restricted != 'private'}, 'review': {'confirmed': True}}
    if restricted == 'paused': row.paused = True
    if restricted == 'blocked': row.safety_state = 'blocked'
    if restricted == 'incomplete': row.completed = [step for step in row.completed if step != 'identity']
    if restricted == 'no_photo':
        for photo, review in s.photos(db, user.id): review.status = 'rejected'
    db.commit()
    changed = patch(client, user, 'welcome', {'theme': 'genz'}, True)
    assert changed.status_code == 200, changed.text
    assert changed.json()['published'] is False
