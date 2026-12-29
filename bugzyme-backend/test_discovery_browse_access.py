"""Browsing requires a profile photo; identity evidence follows review policy."""
import pytest
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock
from unittest.mock import patch
from app import journey_service as service


@pytest.fixture(autouse=True)
def profile_photo(monkeypatch):
    # Existing members have a usable photo; identity evidence is tested separately.
    monkeypatch.setattr(service, 'photos', lambda *args, **kwargs: [(SimpleNamespace(id=1), SimpleNamespace(status='approved'))])


def test_browsing_requires_a_usable_profile_photo(monkeypatch):
    monkeypatch.setattr(service, 'photos', lambda *args, **kwargs: [])
    assert 'photo' in service.readiness(Mock(info={}), member(), browsing=True).lower()


def member(**changes):
    values = dict(user_id=1, assured_dob=None, verification_id=None, data={'identity': {'date_of_birth': '1990-01-01', 'display_name': 'Member'}, 'purposes': {'selected': ['exploring']}}, safety_state='pending', content_status='pending', paused=False, published=False)
    values.update(changes)
    return SimpleNamespace(**values)


def test_incomplete_adult_can_browse_but_cannot_publish():
    db = Mock(info={'journey_profiles': {1: SimpleNamespace(date_of_birth=date(1990, 1, 1))}})
    row = member()
    assert service.readiness(db, row, browsing=True) is None
    db.query.return_value.filter_by.return_value.order_by.return_value.all.return_value = []
    with patch.object(service, 'review_on_hold', return_value=False):
        assert 'Upload any two' in service.readiness(db, row, publication=True)


def test_legacy_multiple_purposes_can_browse_without_republishing():
    row = member(data={'identity': {'date_of_birth': '1990-01-01', 'display_name': 'Member'}, 'purposes': {'selected': ['exploring', 'travel']}})
    assert service.readiness(Mock(info={}), row, browsing=True) is None
    assert 'exactly one' in service.readiness(Mock(info={}), row, publication=True)


def test_browsing_retains_adult_safety_and_pause_checks():
    for row, message in [(member(data={'identity': {}, 'purposes': {'selected': ['exploring']}}), 'date of birth'), (member(safety_state='blocked'), 'safety review'), (member(paused=True), 'paused')]:
        assert message in service.readiness(Mock(info={}), row, browsing=True)


def test_pending_review_can_publish_only_with_uploads_and_completed_consent():
    row = member(completed=[])
    db = Mock(info={'journey_profiles': {1: SimpleNamespace(date_of_birth=date(1990, 1, 1))}})
    with patch.object(service, 'upload_requirements', return_value={'ready': True}), patch.object(service, 'review_on_hold', return_value=False):
        assert service.readiness(db, row) is None
        assert service.readiness(db, row, publication=True) == 'Finish your profile review before publishing'
        row.completed = service.policy.visible_steps(row.data)
        assert service.readiness(db, row, publication=True) is None
        row.safety_state = 'restricted'
        assert 'safety review' in service.readiness(db, row, publication=True)
        row.safety_state = 'pending'
        row.content_status = 'rejected'
        assert 'moderation' in service.readiness(db, row, publication=True)


def test_pending_public_card_hides_unapproved_introduction_and_handles_no_photos():
    row = member(published=True, last_active_at=service.now())
    row.data['identity']['display_name'] = 'Member'
    row.data['introduction'] = {'bio': 'Unreviewed private text', 'prompt': 'Unreviewed prompt'}
    db = Mock(info={'journey_profiles': {1: SimpleNamespace(is_face_verified=False)}})
    db.query.return_value.filter_by.return_value.first.return_value = None
    db.get.return_value = row
    with patch.object(service, 'readiness', return_value=None), patch.object(service, 'block_exists', return_value=False), patch.object(service, 'discovery_photos', return_value=[]), patch.object(service, 'upload_requirements', return_value={'count': 0}), patch.object(service, 'visible_social_profile', return_value=None):
        card = service.card(db, 2, row, 'exploring')
    assert card['review_pending'] is True
    assert card['bio'] == card['prompt'] == card['photo_url'] == ''
    assert card['photos'] == []


def test_review_hold_allows_minimal_consented_profile_without_verification():
    row = member(completed=[])
    db = Mock(info={})
    with patch.object(service, 'review_on_hold', return_value=True):
        assert service.readiness(db, row, browsing=True) is None
        assert 'Confirm your profile' in service.readiness(db, row, publication=True)
        row.data['review'] = {'confirmed': True}
        assert service.readiness(db, row, publication=True) is None
        assert service.photo_visible(SimpleNamespace(status='pending'))
        assert service.photo_visible(SimpleNamespace(status='approved'))
        assert not service.photo_visible(SimpleNamespace(status='rejected'))
        assert service.photo_visible(None)
    with patch.object(service, 'review_on_hold', return_value=False):
        assert not service.photo_visible(SimpleNamespace(status='pending'))
