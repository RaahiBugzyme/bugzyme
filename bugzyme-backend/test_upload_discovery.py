"""Upload-only browsing does not confer verification or publish unreviewed content."""
import io
import json
from datetime import date
import pytest
from cryptography.fernet import Fernet
from PIL import Image
from app import models, journey_service as service
from test_journey import client, people, ready, headers, patch


def image():
    out = io.BytesIO()
    Image.new('RGB', (128, 128), '#667788').save(out, format='PNG')
    return out.getvalue()


def upload(client, user, kind):
    return client.post('/api/v1/verification/face' if kind == 'face' else '/api/v1/verification/id', headers=headers(user), data={} if kind == 'face' else {'id_type': kind}, files={'file': ('evidence.png', image(), 'image/png')})


def setup(client, user, monkeypatch, tmp_path):
    monkeypatch.setenv('RAAHI_VERIFICATION_FERNET_KEY', Fernet.generate_key().decode())
    monkeypatch.setenv('RAAHI_VERIFICATION_STORAGE_DIR', str(tmp_path))
    assert patch(client, user, 'identity', {'display_name': 'Upload Member', 'date_of_birth': '1995-01-01', 'gender': 'female'}, True).status_code == 200
    assert patch(client, user, 'purposes', {'selected': ['friendship']}, True).status_code == 200


@pytest.mark.parametrize('first,second', [('id_govt', 'face'), ('id_govt', 'id_college'), ('id_govt', 'id_work'), ('face', 'id_work'), ('face', 'id_college')])
def test_pending_durable_uploads_unlock_browsing_without_badges_or_publication(client, people, monkeypatch, tmp_path, first, second):
    db, users = people
    actor, target = users[:2]
    ready(db, target)
    setup(client, actor, monkeypatch, tmp_path)
    h = headers(actor)
    assert client.get('/api/v1/journey/discovery?purpose=friendship', headers=h).status_code == 403
    assert upload(client, actor, first).status_code == 201
    assert not client.get('/api/v1/journey', headers=h).json()['upload_requirements']['ready']
    assert upload(client, actor, second).status_code == 201
    state = client.get('/api/v1/journey', headers=h).json()
    assert state['upload_requirements']['ready'] and state['can_discover']
    assert state['upload_requirements']['count'] == 2
    assert not state['published'] and not state['can_publish']
    found = client.get('/api/v1/journey/discovery?purpose=friendship', headers=h)
    assert found.status_code == 200, found.text
    assert [p['user_id'] for p in found.json()['profiles']] == [target.id]
    assert client.get('/api/v1/journey/profiles/' + str(target.id) + '?purpose=friendship', headers=h).status_code == 200
    assert client.post('/api/v1/journey/discovery/search', headers=h, json={'purpose': 'friendship', 'priority': 1, 'criteria': {}, 'limit': 12}).status_code == 200
    status = client.get('/api/v1/verification/status', headers=h).json()
    assert not status['is_id_verified'] and not status['is_face_verified']
    assert all(v['status'] == 'pending' for v in status['verifications'])
    assert client.post('/api/v1/journey/publish', headers=h, json={'revision': state['revision']}).status_code == 403
    db.add(models.UserBlock(blocker_id=target.id, blocked_id=actor.id)); db.commit()
    assert client.get('/api/v1/journey/discovery?purpose=friendship', headers=h).json()['profiles'] == []
    row = db.get(models.JourneyState, actor.id); row.safety_state = 'restricted'; db.commit()
    assert client.get('/api/v1/journey/discovery?purpose=friendship', headers=h).status_code == 403


def test_dob_change_needs_new_government_upload(client, people, monkeypatch, tmp_path):
    db, users = people; actor = users[0]
    setup(client, actor, monkeypatch, tmp_path)
    assert upload(client, actor, 'face').status_code == 201
    assert not client.get('/api/v1/journey', headers=headers(actor)).json()['upload_requirements']['ready']
    assert upload(client, actor, 'id_govt').status_code == 201
    assert patch(client, actor, 'identity', {'display_name': 'Upload Member', 'date_of_birth': '1996-01-01', 'gender': 'female'}, True).status_code == 200
    state = client.get('/api/v1/journey', headers=headers(actor)).json()
    assert not state['can_discover'] and state['government_id_required']
    assert upload(client, actor, 'id_govt').status_code == 201
    assert client.get('/api/v1/journey', headers=headers(actor)).json()['can_discover']
    pending = db.query(models.UserVerification).filter_by(user_id=actor.id, verification_type='id_govt', status='pending').one()
    pending.status = 'failed'; db.commit()
    assert not client.get('/api/v1/journey', headers=headers(actor)).json()['can_discover']


def test_missing_durable_evidence_and_client_claims_do_not_count(client, people, monkeypatch, tmp_path):
    db, users = people; actor = users[0]
    setup(client, actor, monkeypatch, tmp_path)
    db.add_all([models.UserVerification(user_id=actor.id, verification_type=kind, status='pending', details_json=json.dumps({'evidence_key': 'a' * 32, 'submitted_date_of_birth': '1995-01-01'})) for kind in ['face', 'id_govt']]); db.commit()
    assert not service.upload_requirements(db, db.get(models.JourneyState, actor.id))['ready']
    assert patch(client, actor, 'identity', {'can_discover': True, 'government_id_uploaded': True}).status_code == 422
    assert patch(client, actor, 'identity', {'display_name': 'Minor', 'date_of_birth': '2015-01-01', 'gender': 'female'}, True).status_code == 422
