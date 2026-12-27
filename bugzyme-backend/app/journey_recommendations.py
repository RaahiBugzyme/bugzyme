"""Opt-in bundled recommendations for newly registered Journey members.

Journey performs all bilateral eligibility checks before calling this module.
No demo repository, external provider, training job or private messages are used.
"""
import logging
import os
from functools import lru_cache
from . import journey_policy as policy

logger = logging.getLogger(__name__)
COHORT = 'bundled-new-members-1'


def enabled(row):
    return bool(os.getenv('RAAHI_NEW_MEMBER_RECOMMENDATIONS', 'true').lower() in {'true', '1', 'yes'} and row.data.get('recommendation_cohort') == COHORT and row.data.get('privacy', {}).get('personalization'))


def enroll(db, user):
    from .journey_service import state
    db.flush()
    row = state(db, user)
    row.data = {**row.data, 'recommendation_cohort': COHORT}


def model_profile(row, career=False):
    data, privacy = row.data, row.data.get('privacy', {})
    identity = data.get('identity', {})
    result = {'id': str(row.user_id), 'age': policy.age(identity['date_of_birth'])}
    # Profession/education improve ranking only with premium and explicit sharing.
    lifestyle = data.get('lifestyle', {})
    if career and privacy.get('share_profession'):
        result['job'] = lifestyle.get('profession') or None
    if career and privacy.get('share_education'):
        result['education'] = lifestyle.get('education') or None
    return result


@lru_cache(maxsize=1)
def engine():
    from .services.dating_ml_model import CompatibilityModel, RecommendationModel
    from .services.dating_ml_model.compatibility_engine import CompatibilityEngine, load_config

    class JourneyEngine(CompatibilityEngine):
        def check_eligibility(self, a, b):
            # Callers already enforced Journey's explicit purpose and romantic
            # boundaries. Do not invent orientation to fit the legacy schema.
            valid = a.get('id') != b.get('id') and all(isinstance(p.get('age'), int) and p['age'] >= 18 for p in (a, b))
            return {'eligible': valid, 'reason': 'Journey bilateral eligibility checked' if valid else 'Adult eligibility required'}

    config = load_config()
    config['disabled_components'] = sorted(set(config.get('disabled_components', [])) | {'religion', 'ethnicity'})
    config['behavior_enabled'] = False
    config['mutual_interest_enabled'] = False
    compatibility = CompatibilityModel(config)
    compatibility.engine = JourneyEngine(config)
    return RecommendationModel(config, compatibility_model=compatibility)


def rank(actor, candidates, career=False):
    """Return scores for consented, already eligible profiles; never drop others."""
    if not enabled(actor):
        return {}
    consented = [row for row, _ in candidates if row.data.get('privacy', {}).get('personalization')]
    if not consented:
        return {}
    try:
        rows = engine().recommend(model_profile(actor, career), [model_profile(row, career) for row in consented], privacy_settings={'personalization_enabled': False}, limit=len(consented))
        return {int(row['candidate_id']): row['ranking']['final_score'] for row in rows if isinstance(row.get('ranking', {}).get('final_score'), (int, float))}
    except Exception:
        logger.warning('Bundled Journey recommendation ranking unavailable; using explicit filters')
        return {}
