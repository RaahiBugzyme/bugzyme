"""Browsing does not require completed uploads; publication still does."""
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock
from app import journey_service as service


def member(**changes):
    values = dict(user_id=1, assured_dob=None, verification_id=None, data={'identity': {'date_of_birth': '1990-01-01'}, 'purposes': {'selected': ['exploring']}}, safety_state='pending', content_status='pending', paused=False, published=False)
    values.update(changes)
    return SimpleNamespace(**values)


def test_incomplete_adult_can_browse_but_cannot_publish():
    db = Mock(info={'journey_profiles': {1: SimpleNamespace(date_of_birth=date(1990, 1, 1))}})
    row = member()
    assert service.readiness(db, row, browsing=True) is None
    db.query.return_value.filter_by.return_value.order_by.return_value.all.return_value = []
    assert 'Upload any two' in service.readiness(db, row, publication=True)


def test_legacy_multiple_purposes_can_browse_without_republishing():
    row = member(data={'identity': {'date_of_birth': '1990-01-01'}, 'purposes': {'selected': ['exploring', 'travel']}})
    assert service.readiness(Mock(info={}), row, browsing=True) is None
    assert 'exactly one' in service.readiness(Mock(info={}), row, publication=True)


def test_browsing_retains_adult_safety_and_pause_checks():
    for row, message in [(member(data={'identity': {}, 'purposes': {'selected': ['exploring']}}), 'date of birth'), (member(safety_state='blocked'), 'safety review'), (member(paused=True), 'paused')]:
        assert message in service.readiness(Mock(info={}), row, browsing=True)
