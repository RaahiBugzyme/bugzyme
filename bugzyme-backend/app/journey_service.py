"""Persistent Journey discovery with optional bundled new-member recommendations."""
import os
import hashlib
import copy
import json
import uuid
from datetime import date, datetime, timedelta
from fastapi import HTTPException
from sqlalchemy import and_, or_, func
from sqlalchemy.orm import selectinload
from . import models
from . import journey_policy as policy


def now():
    return datetime.utcnow()


def block_exists(db, first, second, fresh=False):
    cached = db.info.get("journey_blocked")
    if not fresh and cached and cached[0] in {first, second}:
        return (second if cached[0] == first else first) in cached[1]
    return db.query(models.UserBlock.id).filter(or_(and_(models.UserBlock.blocker_id == first, models.UserBlock.blocked_id == second), and_(models.UserBlock.blocker_id == second, models.UserBlock.blocked_id == first))).first() is not None


def premium(db, user_id):
    if user_id in db.info.get("journey_entitlements", {}):
        return db.info["journey_entitlements"][user_id]
    row = db.get(models.JourneyEntitlement, user_id)
    return bool(row and row.expires_at > now())


def state(db, user, lock=False):
    if lock:
        db.query(models.User).filter_by(id=user.id).with_for_update().first()
    row = db.get(models.JourneyState, user.id)
    if row:
        if lock:
            upgrade_purpose_choices(row)
        return row
    profile = db.query(models.UserProfile).filter_by(user_id=user.id).first()
    data = {"purpose_catalog_version": policy.CATALOG["version"], "identity": {"display_name": user.full_name or ""}, "introduction": {"bio": (user.bio or "")[:300]}, "purposes": {"selected": []}, "privacy": {}, "preferences": {"criteria": {}, "discovery": {"mode": "global", "verified_only": False}, "by_intent": {}}}
    if profile:
        data["welcome"] = {"theme": profile.era}
        data["identity"].update(date_of_birth=profile.date_of_birth.isoformat(), gender="non_binary" if profile.gender == "nonbinary" else profile.gender)
        data["interests"] = {"interests": [str(v).casefold().replace(" ", "_") for v in profile.interests or [] if str(v).casefold().replace(" ", "_") in policy.OPTIONS["interests"]]}
    row = models.JourneyState(user_id=user.id, data=data, completed=[], step="welcome", last_active_at=now())
    db.add(row)
    db.flush()
    return row


def upgrade_purpose_choices(row):
    """Preserve old private rules without silently broadening discovery consent."""
    data = copy.deepcopy(row.data)
    selected = data.get("purposes", {}).get("selected", [])
    prefs = data.get("preferences", {})
    scoped = prefs.get("by_intent", {})
    if len(selected) > 1:
        data["_retired_multi_purpose_data"] = {"selected": selected, "preferences": scoped, "private_fields": {key: value for key, value in data.get("lifestyle", {}).items() if key in policy.PROFESSIONAL_FIELDS}}
        data["purpose_catalog_version"] = policy.CATALOG["version"]
        data["purposes"] = {**data.get("purposes", {}), "selected": []}
        data["preferences"] = {**prefs, "by_intent": {}}
        data["lifestyle"] = {key: value for key, value in data.get("lifestyle", {}).items() if key not in policy.PROFESSIONAL_FIELDS}
        data["review"] = {"confirmed": False}
        data["purpose_update_pending"] = True
        data["single_purpose_update_pending"] = True
        row.data, row.published, row.step = data, False, "purposes"
        row.completed = [step for step in row.completed if step not in {"purposes", "lifestyle", "preferences", "review"}]
        row.revision += 1
        return True
    legacy_friendship = data.get("purpose_catalog_version") != policy.CATALOG["version"]
    retired_scopes = {key: value for key, value in scoped.items() if key not in policy.PURPOSES or key == "friendship" and legacy_friendship or key == "travel" and data.get("purpose_catalog_version") not in {"journey-3", policy.CATALOG["version"]}}
    retired_fields = {key: value for key, value in data.get("lifestyle", {}).items() if key in policy.PROFESSIONAL_FIELDS}
    if not (set(selected) & policy.RETIRED_PURPOSES or retired_scopes or retired_fields or "friendship" in selected and legacy_friendship or "travel" in selected and data.get("purpose_catalog_version") not in {"journey-3", policy.CATALOG["version"]}):
        return False
    data["purpose_catalog_version"] = policy.CATALOG["version"]
    data["_retired_purpose_data"] = {"selected": selected, "preferences": retired_scopes, "private_fields": retired_fields}
    updated = list(dict.fromkeys(policy.canonical_purpose(p) for p in selected if p in policy.PURPOSES or p in policy.FRIENDSHIP_ALIASES | policy.TRAVEL_ALIASES))
    if legacy_friendship:
        updated = [purpose for purpose in updated if purpose != "friendship"]
    data["purposes"] = {**data.get("purposes", {}), "selected": updated}
    data["preferences"] = {**prefs, "by_intent": {key: value for key, value in scoped.items() if key in policy.PURPOSES and key not in retired_scopes}}
    data["lifestyle"] = {key: value for key, value in data.get("lifestyle", {}).items() if key not in policy.PROFESSIONAL_FIELDS}
    data["review"] = {"confirmed": False}
    data["purpose_update_pending"] = True
    row.data, row.published, row.step = data, False, "purposes"
    row.completed = [step for step in row.completed if step not in {"purposes", "lifestyle", "preferences", "review"}]
    row.revision += 1
    return True


def review_on_hold():
    """Temporary owner-requested policy; set RAAHI_REVIEW_HOLD=false to resume."""
    return os.getenv("RAAHI_REVIEW_HOLD", "true").strip().lower() in {"true", "1", "yes"}


def photo_visible(review):
    return bool(review_on_hold() and (review is None or review.status in {"pending", "needs_review"}) or review and review.status == "approved")


def discovery_photos(db, user_id):
    return [(photo, review) for photo, review in photos(db, user_id) if photo_visible(review)]


def photos(db, user_id, approved=False):
    if user_id in db.info.get("journey_photos", {}):
        rows = db.info["journey_photos"][user_id]
        return [(p, r) for p, r in rows if not approved or r and r.status == "approved"]
    query = db.query(models.ProfilePhoto, models.JourneyPhotoReview).join(models.UserProfile, models.UserProfile.id == models.ProfilePhoto.profile_id).outerjoin(models.JourneyPhotoReview, models.JourneyPhotoReview.photo_id == models.ProfilePhoto.id).filter(models.UserProfile.user_id == user_id)
    if approved:
        query = query.filter(models.JourneyPhotoReview.status == "approved")
    return query.order_by(models.ProfilePhoto.is_primary.desc(), models.ProfilePhoto.display_order, models.ProfilePhoto.id).all()


def upload_requirements(db, row):
    """Count durable server submissions, never client flags or selected files."""
    dob = row.data.get("identity", {}).get("date_of_birth")
    latest = {}
    record_cache = db.info.get("journey_upload_records", {})
    records = record_cache[row.user_id] if row.user_id in record_cache else db.query(models.UserVerification).filter_by(user_id=row.user_id).order_by(models.UserVerification.id.desc()).all()
    for record in records:
        kind = {"face": "face", "id_college": "affiliation", "id_work": "affiliation", "id_govt": "government"}.get(record.verification_type)
        if not kind or kind in latest:
            continue
        latest[kind] = False
        try:
            details = json.loads(record.details_json or "{}")
        except (TypeError, ValueError):
            continue
        review = details.get("review", {})
        if record.status not in {"pending", "passed"}:
            continue
        if kind == "government" and (details.get("submitted_date_of_birth") if record.status == "pending" else review.get("date_of_birth")) != dob:
            continue
        asset_key = details.get("evidence_key")
        asset_cache = db.info.get("journey_upload_assets")
        asset = (asset_cache.get(asset_key) if asset_cache is not None else db.query(models.VerificationEvidenceAsset.evidence_key, models.VerificationEvidenceAsset.user_id).filter(models.VerificationEvidenceAsset.evidence_key == asset_key, func.length(models.VerificationEvidenceAsset.encrypted_content) > 0).first()) if asset_key else None
        latest[kind] = bool(record.status == "passed" and review.get("decision") == "approve" or asset and asset.user_id == row.user_id)
    categories = [kind for kind, valid in latest.items() if valid]
    # Preserve access for members already granted explicit adult assurance.
    legacy = bool(row.assured_dob and row.assured_dob.isoformat() == dob and row.verification_id and latest.get("government"))
    return {"categories": categories, "count": len(categories), "required": 2, "government_required": False, "ready": bool(len(categories) >= 2 or legacy), "previously_verified": legacy}


def publication_consent(row):
    privacy = row.data.get("privacy", {})
    if privacy.get("discoverable") is False:
        return False
    return bool(row.data.get("review", {}).get("confirmed") or privacy.get("discoverable") is True and "privacy" in row.completed)


def readiness(db, row, publication=False, browsing=False):
    if not row:
        return "Complete your profile setup"
    if not browsing and len(row.data.get("purposes", {}).get("selected", [])) != 1:
        return "Choose exactly one connection purpose before publishing"
    selected = set(row.data.get("purposes", {}).get("selected", []))
    if not browsing and (row.data.get("purpose_update_pending") or selected - policy.PURPOSES or "friendship" in selected and row.data.get("purpose_catalog_version") != policy.CATALOG["version"] or "travel" in selected and row.data.get("purpose_catalog_version") not in {"journey-3", policy.CATALOG["version"]}):
        return "Review your simplified purpose choices and filters before publishing"
    identity = row.data.get("identity", {})
    try:
        dob = date.fromisoformat(identity.get("date_of_birth", ""))
        if policy.age(dob) < 18:
            return "Adult verification is required"
    except (ValueError, TypeError):
        return "An adult date of birth is required"
    if not browsing and not identity.get("display_name", "").strip():
        return "Add your display name before publishing"
    profile = db.info.get("journey_profiles", {}).get(row.user_id) or db.query(models.UserProfile).filter_by(user_id=row.user_id).first()
    if not browsing and not review_on_hold() and (not profile or profile.date_of_birth != dob or not upload_requirements(db, row)["ready"]):
        return "Upload any two: clear selfie, college / office ID, or government ID"
    if not discovery_photos(db, row.user_id):
        return "Add at least one profile photo before continuing"
    if row.safety_state not in {"clear", "pending"}:
        return "Your account is awaiting a safety review"
    if row.content_status not in {"approved", "pending"}:
        return "Your profile introduction is awaiting moderation"
    if not policy.purposes(row.data):
        return "Choose a purpose or confirm Exploring"
    if set(policy.purposes(row.data)) & policy.ROMANTIC and not row.data.get("boundaries", {}).get("romantic_genders"):
        return "Choose your romantic boundaries"
    if row.paused:
        return "Your profile is paused"
    if publication and review_on_hold() and not publication_consent(row):
        return "Confirm your profile and privacy choices before publishing"
    if publication and not review_on_hold() and set(policy.visible_steps(row.data)) - {"education_work"} - set(row.completed):
        return "Finish your profile review before publishing"
    return None


def participant(db, user_id, active=False, browsing=False):
    row = db.get(models.JourneyState, user_id)
    reason = readiness(db, row, browsing=browsing)
    if reason or not row or not browsing and not row.published:
        raise HTTPException(403, {"message": reason or "Publish your profile before discovery", "code": "journey_required", "route": "/setup/resume"})
    if active and (not row.last_active_at or not timedelta(0) <= now() - row.last_active_at < timedelta(days=30)):
        raise HTTPException(403, "Profile is not currently discoverable")
    return row


def touch(db, user_id):
    row = db.get(models.JourneyState, user_id)
    if row:
        row.last_active_at = now()
        db.flush()


def own_response(db, user, row, reviewer=False):
    reason = readiness(db, row, publication=True)
    is_premium = premium(db, user.id)
    entitlement = db.get(models.JourneyEntitlement, user.id)
    dormant = any(key in policy.PREMIUM for spec in row.data.get("preferences", {}).get("by_intent", {}).values() for key in spec.get("criteria", {})) and not is_premium
    steps = policy.visible_steps(row.data)
    government = db.query(models.UserVerification).filter_by(user_id=user.id, verification_type="id_govt", status="passed").order_by(models.UserVerification.reviewed_at.desc()).first()
    try:
        government_review = json.loads(government.details_json or "{}").get("review", {}) if government else {}
    except (TypeError, ValueError):
        government_review = {}
    uploads = upload_requirements(db, row)
    needs_government_id = "government" not in uploads["categories"]
    completed = [step for step in steps if step in row.completed or step == "education_work" and "lifestyle" in row.completed]
    next_step = next((step for step in steps if step not in completed), "review")
    own_data = {key: value for key, value in row.data.items() if not key.startswith("_retired_")}
    own_data["education_work"] = {key: value for key, value in row.data.get("lifestyle", {}).items() if key in policy.CAREER_FIELDS}
    return {"revision": row.revision, "data": own_data, "completed": completed, "steps": steps, "next_step": next_step,
        "purpose_update_message": "Choose exactly one connection purpose to continue. Your previous choices and filters are saved privately; select the one you want and review your profile before publishing again." if row.data.get("single_purpose_update_pending") else "Connection choices now separate Friendship & companionship from Conversation & learning. Travel, activities and partner-in-crime adventures share one option. Choose the type you want and review your filters before publishing again. Travel remains separate; professional connections are unavailable." if row.data.get("purpose_update_pending") else None,
        "needs_theme": not row.data.get("welcome", {}).get("theme"), "published": row.published and not readiness(db, row), "paused": row.paused,
        "review_on_hold": review_on_hold(), "auto_publish_ready": publication_consent(row) and not reason, "can_publish": not reason, "government_id_required": needs_government_id, "eligibility_message": reason, "safety_state": row.safety_state,
        "verification_status": "verified" if row.assured_dob and row.verification_id and row.safety_state == "clear" else "pending" if uploads["count"] else "not_submitted",
        "upload_requirements": uploads, "can_discover": not readiness(db, row, browsing=True),
        "content_status": row.content_status, "review_reason": row.review_reason, "is_reviewer": reviewer,
        "premium": is_premium, "dormant_preferences": dormant, "subscription_expired": bool(entitlement and not is_premium), "billing_available": False,
        "model_status": "V3.3 paused — explicit filters only; no ML scores", "catalog_version": policy.CATALOG["version"],
        "catalogs": {scope: policy.catalog_for(scope, is_premium) for scope in policy.purposes(row.data)},
        "photos": [{"id": photo.id, "url": f"/api/v1/journey/photos/{photo.id}/content", "status": review.status if review else "needs_review", "reason": review.reason if review else None, "primary": photo.is_primary} for photo, review in photos(db, user.id)],
        "cities": [{"id": city["id"], "label": city["label"]} for city in policy.CITIES.values()], "location_source": "Approximate city centre, selected by you" if policy.city(row.data) else None}


def add_event(db, user_id, action, purpose=None, candidate_id=None, priority=1, details=None, event_key=None):
    event_id = f"{user_id}:{event_key or uuid.uuid4().hex}"
    existing = db.get(models.JourneyEvent, event_id)
    if existing:
        if (existing.action, existing.purpose, existing.candidate_id, existing.priority) != (action, purpose, candidate_id, priority):
            raise HTTPException(409, "That submission ID was already used")
        return existing, True
    event = models.JourneyEvent(id=event_id, user_id=user_id, candidate_id=candidate_id, purpose=purpose, priority=priority, action=action, details={**(details or {}), "purpose_catalog_version": policy.CATALOG["version"]})
    db.add(event)
    db.flush()
    return event, False


def limited(db, user_id, action=None, limit=60, minutes=1):
    db.query(models.User).filter_by(id=user_id).with_for_update().first()
    query = db.query(models.JourneyEvent.id).filter(models.JourneyEvent.user_id == user_id, models.JourneyEvent.created_at > now() - timedelta(minutes=minutes))
    if action:
        query = query.filter(models.JourneyEvent.action == action)
    if query.count() >= limit:
        raise HTTPException(429, "Please wait before trying again")


def save(db, user, payload):
    row = state(db, user, lock=True)
    digest = hashlib.sha256(json.dumps(payload.model_dump(), sort_keys=True).encode()).hexdigest()
    submitted = db.get(models.JourneyEvent, f"{user.id}:draft-{payload.request_id}")
    if submitted:
        if submitted.details.get("fingerprint") != digest:
            raise HTTPException(409, "That submission ID was already used")
        return row
    if payload.revision != row.revision:
        # A retry of the same committed revision is safe only when the section
        # and completion state are exactly the already stored values.
        if row.data.get(payload.section) == payload.value and (not payload.complete or payload.section in row.completed):
            return row
        raise HTTPException(409, "Your draft changed in another session. Reload the saved version before retrying")
    data = dict(row.data)
    if payload.section == "review" and payload.complete and payload.value.get("confirmed") is True:
        data.pop("purpose_update_pending", None)
        data.pop("single_purpose_update_pending", None)
    try:
        clean = policy.validate_section(payload.section, payload.value, data, premium(db, user.id), payload.complete)
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from None
    if payload.section == "location":
        city_id = clean.get("city_id")
        if city_id and city_id not in policy.CITIES:
            raise HTTPException(422, "Choose an available city or keep Worldwide")
        clean["public_city"] = policy.CITIES[city_id]["label"] if city_id else ""
        old_city = row.data.get("location", {}).get("city_id")
        if old_city != city_id:
            latest = db.query(models.JourneyEvent).filter_by(user_id=user.id, action="LOCATION_CHANGED").order_by(models.JourneyEvent.created_at.desc()).first()
            if latest and now() - latest.created_at < timedelta(hours=1):
                raise HTTPException(429, "You can change your discovery city once per hour. Worldwide is always available")
            add_event(db, user.id, "LOCATION_CHANGED")
    if payload.section == "purposes":
        data["purpose_catalog_version"] = policy.CATALOG["version"]
        before, after = set(policy.purposes(data)), set(clean.get("selected", []))
        if before - after:
            if not payload.confirm_scope_removal:
                raise HTTPException(409, "Confirm removing the purpose and its active filters")
            prefs = data.get("preferences", {})
            data["preferences"] = {**prefs, "by_intent": {k: v for k, v in prefs.get("by_intent", {}).items() if k in after}}
            if not payload.retain_private_answers:
                data["lifestyle"] = {k: v for k, v in data.get("lifestyle", {}).items() if k in policy.relevant_lifestyle(after)}
            if not after & policy.ROMANTIC:
                data.pop("boundaries", None)
    if payload.section == "privacy":
        old = data.get("privacy", {})
        for key in policy.PRIVACY:
            if bool(old.get(key, False)) != bool(clean.get(key, False)):
                add_event(db, user.id, "CONSENT_CHANGED", details={"field": key, "enabled": bool(clean.get(key)), "version": policy.CONSENT_VERSION})
        row.paused = not clean.get("discoverable", True)
        if not clean.get("personalization"):
            for event in db.query(models.JourneyEvent).filter(models.JourneyEvent.user_id == user.id, models.JourneyEvent.action.in_(["LIKE", "PASS", "SEARCH"])):
                event.details = {}
    if payload.section in {"identity", "introduction"} and data.get(payload.section) != clean:
        row.content_status = "pending"
        if not review_on_hold():
            row.published = False
    if payload.section == "identity" and data.get("identity", {}).get("date_of_birth") != clean.get("date_of_birth"):
        row.assured_dob = None
        row.verification_id = None
        row.safety_state = "pending"
    data[payload.section] = clean
    if payload.section == "education_work":
        data["lifestyle"] = {key: value for key, value in data.get("lifestyle", {}).items() if key not in policy.CAREER_FIELDS} | clean
    elif payload.section == "lifestyle":
        data["education_work"] = {key: value for key, value in clean.items() if key in policy.CAREER_FIELDS}
    # A radius is meaningful only with an explicitly selected server-known city.
    if payload.section in {"preferences", "location"}:
        prefs = data.get("preferences", {})
        has_radius = prefs.get("discovery", {}).get("mode") == "radius" or any(v.get("discovery", {}).get("mode") == "radius" for v in prefs.get("by_intent", {}).values())
        if has_radius and not policy.city(data):
            raise HTTPException(422, "Select a discovery city first or explicitly choose Worldwide")
    completed = set(row.completed)
    if payload.complete:
        if payload.section == "photos" and not discovery_photos(db, user.id):
            raise HTTPException(422, "Add a profile photo before continuing")
        completed.add(payload.section)
    elif payload.section in completed and row.data.get(payload.section) != clean:
        completed.discard(payload.section)
    row.data, row.completed = data, [s for s in policy.visible_steps(data) if s in completed]
    row.revision += 1
    row.step = payload.section
    row.last_active_at = now()
    if payload.section == "identity" and payload.complete:
        profile = db.query(models.UserProfile).filter_by(user_id=user.id).first()
        if not profile:
            profile = models.UserProfile(user_id=user.id, city="", era=data.get("welcome", {}).get("theme", "genz"), date_of_birth=date.fromisoformat(clean["date_of_birth"]), gender=clean["gender"])
            db.add(profile)
        else:
            profile.date_of_birth, profile.gender = date.fromisoformat(clean["date_of_birth"]), clean["gender"]
        user.full_name = clean["display_name"]
    if payload.section in {"lifestyle", "education_work"}:
        profile = db.query(models.UserProfile).filter_by(user_id=user.id).first()
        if profile:
            # Preserve the established profession/education schema used by the
            # paused recommendation pipeline; saving does not activate ML.
            profile.profession = clean.get("profession") or None
            profile.education = clean.get("education") or None
    if payload.section == "welcome":
        profile = db.query(models.UserProfile).filter_by(user_id=user.id).first()
        if profile:
            profile.era = clean["theme"]
    # Publish in the same transaction as the final completed save. A closed tab
    # or navigation away from Review must not leave a completed profile hidden.
    setup_steps = set(policy.visible_steps(row.data)) - {"review", "education_work"}
    if payload.complete and not row.published and setup_steps <= set(row.completed) and publication_consent(row) and not readiness(db, row, publication=True):
        row.published = True
        add_event(db, user.id, "PROFILE_PUBLISHED", details={"automatic": True})
    add_event(db, user.id, "DRAFT_SAVED", details={"fingerprint": digest}, event_key="draft-" + payload.request_id)
    db.commit()
    return row


def visible_social_profile(db, actor_id, candidate):
    value = candidate.data.get("social_profile", {})
    if not value.get("url") or block_exists(db, actor_id, candidate.user_id, fresh=True):
        return None
    visibility = value.get("visibility", "private")
    if visibility == "connections":
        first, second = sorted([actor_id, candidate.user_id])
        accepted = db.query(models.JourneyConnection.id).filter_by(first_id=first, second_id=second, status="accepted").filter(models.JourneyConnection.purpose.in_(policy.PURPOSES)).first()
        if not accepted:
            return None
    elif visibility != "public":
        return None
    # Revalidate stored data as well as submissions; unknown legacy values stay hidden.
    from .social_links import validate
    try:
        clean = validate(value.get("platform"), value["url"], visibility)
    except (ValueError, TypeError):
        return None
    return {"platform": clean["platform"], "url": clean["url"]}


def card(db, actor_id, candidate, purpose, priority=1):
    if db.query(models.JourneyEvent.id).filter_by(user_id=actor_id, candidate_id=candidate.user_id, action="HIDE_ALL").first():
        raise HTTPException(404, "Profile unavailable")
    if readiness(db, candidate) or not candidate.published or not candidate.last_active_at or not timedelta(0) <= now() - candidate.last_active_at < timedelta(days=30) or block_exists(db, actor_id, candidate.user_id, fresh=True):
        raise HTTPException(404, "Profile unavailable")
    approved = discovery_photos(db, candidate.user_id)
    identity = candidate.data["identity"]
    privacy = candidate.data.get("privacy", {})
    actor = db.get(models.JourneyState, actor_id)
    shared = []
    if privacy.get("share_interests") and actor and actor.data.get("privacy", {}).get("share_interests"):
        shared = sorted(set(candidate.data.get("interests", {}).get("interests", [])) & set(actor.data.get("interests", {}).get("interests", [])))
    public_profile = db.info.get("journey_profiles", {}).get(candidate.user_id) or db.query(models.UserProfile).filter_by(user_id=candidate.user_id).first()
    return {"user_id": candidate.user_id, "name": identity["display_name"], "age": policy.age(identity["date_of_birth"]), "social_profile": visible_social_profile(db, actor_id, candidate),
        "photos": [f"/api/v1/journey/photos/{photo.id}/content" for photo, _ in approved], "photo_url": f"/api/v1/journey/photos/{approved[0][0].id}/content" if approved else "",
        "photo_review_status": "pending" if any(not review or review.status != "approved" for _, review in approved) else "approved" if approved else "no_photo",
        "verification_status": "verified" if candidate.assured_dob and candidate.verification_id and candidate.safety_state == "clear" else "pending" if upload_requirements(db, candidate)["count"] else "not_submitted",
        "bio": candidate.data.get("introduction", {}).get("bio", "") if candidate.content_status == "approved" else "", "prompt": candidate.data.get("introduction", {}).get("prompt", "") if candidate.content_status == "approved" else "",
        "career": {key: candidate.data.get("lifestyle", {}).get(key, "") for key in ("profession", "education", "work", "company", "institute") if privacy.get("share_" + key) and candidate.data.get("lifestyle", {}).get(key)},
        "review_pending": candidate.safety_state == "pending" or candidate.content_status == "pending",
        "city": candidate.data.get("location", {}).get("public_city", "") if privacy.get("share_city") else None,
        "pronouns": identity.get("pronouns") if privacy.get("share_pronouns") else None,
        "languages": candidate.data.get("introduction", {}).get("languages", []) if privacy.get("share_languages") else [],
        "availability": candidate.data.get("communication", {}).get("availability", []) if privacy.get("share_availability") else [],
        "interests": candidate.data.get("interests", {}).get("interests", []) if privacy.get("share_interests") else [],
        "shared_interests": shared, "purpose": purpose, "priority": priority, "reason": "Shared interests" if shared else "Open to this connection",
        "photo_verified": bool(public_profile and public_profile.is_face_verified)}


def pair_allowed(db, actor, target, context, priority=None, browsing=False):
    if readiness(db, actor, browsing=browsing) or readiness(db, target) or not browsing and not actor.published or not target.published or block_exists(db, actor.user_id, target.user_id):
        return None
    cached_hidden = db.info.get("journey_hidden")
    if cached_hidden and cached_hidden[0] == actor.user_id:
        hidden = target.user_id in cached_hidden[1]
    else:
        hidden = db.query(models.JourneyEvent.id).filter_by(user_id=actor.user_id, candidate_id=target.user_id, action="HIDE_ALL").first() is not None
    if hidden:
        return None
    route = policy.routes(actor.data, target.data, context)
    if not route or priority and route[0] != priority:
        return None
    target_contexts = policy.purposes(target.data)
    reciprocal = [c for c in target_contexts if c == context or c in policy.ROMANTIC and context in policy.ROMANTIC]
    if route[0] == 2:
        reciprocal = ["friendship"]  # P2 is never a romantic/business contact permission.
    profile_a = db.info.get("journey_profiles", {}).get(actor.user_id) or db.query(models.UserProfile).filter_by(user_id=actor.user_id).first()
    profile_b = db.info.get("journey_profiles", {}).get(target.user_id) or db.query(models.UserProfile).filter_by(user_id=target.user_id).first()
    target_photo_verified, actor_photo_verified = bool(profile_b and profile_b.is_face_verified), bool(profile_a and profile_a.is_face_verified)
    if not policy.saved_constraints(actor.data, target.data, premium(db, actor.user_id), target, target_photo_verified, context, now()):
        return None
    if not any(policy.saved_constraints(target.data, actor.data, premium(db, target.user_id), actor, actor_photo_verified, other_context, now()) for other_context in reciprocal):
        return None
    return route


def discovery_rows(db, actor, context, priority, search=None):
    if context not in policy.purposes(actor.data):
        raise HTTPException(422, "Choose one of your selected purposes")
    states = db.query(models.JourneyState).filter(models.JourneyState.user_id != actor.user_id, models.JourneyState.published.is_(True), models.JourneyState.paused.is_(False), models.JourneyState.safety_state.in_(["clear", "pending"]), models.JourneyState.content_status.in_(["approved", "pending"]), models.JourneyState.last_active_at > now() - timedelta(days=30), models.JourneyState.last_active_at <= now()).order_by(models.JourneyState.last_active_at.desc(), models.JourneyState.user_id).limit(20000).all()
    ids = [s.user_id for s in states] + [actor.user_id]
    db.info["journey_profiles"] = {p.user_id: p for p in db.query(models.UserProfile).filter(models.UserProfile.user_id.in_(ids))}
    db.info["journey_proofs"] = {p.id: p for p in db.query(models.UserVerification).filter(models.UserVerification.id.in_([s.verification_id for s in states + [actor] if s.verification_id]))}
    upload_records = {uid: [] for uid in ids}
    asset_keys = []
    for record in db.query(models.UserVerification).filter(models.UserVerification.user_id.in_(ids)).order_by(models.UserVerification.id.desc()):
        upload_records[record.user_id].append(record)
        try:
            key = json.loads(record.details_json or "{}").get("evidence_key")
            if key:
                asset_keys.append(key)
        except (TypeError, ValueError):
            pass
    db.info["journey_upload_records"] = upload_records
    db.info["journey_upload_assets"] = {asset.evidence_key: asset for asset in db.query(models.VerificationEvidenceAsset.evidence_key, models.VerificationEvidenceAsset.user_id).filter(models.VerificationEvidenceAsset.evidence_key.in_(asset_keys), func.length(models.VerificationEvidenceAsset.encrypted_content) > 0)} if asset_keys else {}
    gallery = {uid: [] for uid in ids}
    for photo, review, uid in db.query(models.ProfilePhoto, models.JourneyPhotoReview, models.UserProfile.user_id).join(models.UserProfile, models.UserProfile.id == models.ProfilePhoto.profile_id).outerjoin(models.JourneyPhotoReview, models.JourneyPhotoReview.photo_id == models.ProfilePhoto.id).filter(models.UserProfile.user_id.in_(ids)).order_by(models.ProfilePhoto.is_primary.desc(), models.ProfilePhoto.display_order, models.ProfilePhoto.id):
        gallery[uid].append((photo, review))
    db.info["journey_photos"] = gallery
    entitled = {r.user_id for r in db.query(models.JourneyEntitlement).filter(models.JourneyEntitlement.user_id.in_(ids), models.JourneyEntitlement.expires_at > now())}
    db.info["journey_entitlements"] = {uid: uid in entitled for uid in ids}
    blocks = db.query(models.UserBlock).filter(or_(models.UserBlock.blocker_id == actor.user_id, models.UserBlock.blocked_id == actor.user_id)).all()
    db.info["journey_blocked"] = (actor.user_id, {b.blocked_id if b.blocker_id == actor.user_id else b.blocker_id for b in blocks})
    hidden, decisions = set(), {}
    for event in db.query(models.JourneyEvent).filter(models.JourneyEvent.user_id == actor.user_id, models.JourneyEvent.candidate_id.is_not(None)).order_by(models.JourneyEvent.created_at, models.JourneyEvent.id):
        if event.action in {"HIDE_ALL", "BLOCK"}:
            hidden.add(event.candidate_id)
        elif (policy.canonical_purpose(event.purpose) == context or context in policy.SOCIAL and (event.purpose in policy.FRIENDSHIP_ALIASES or event.purpose == "friendship" and (event.details or {}).get("purpose_catalog_version") != policy.CATALOG["version"])) and event.priority == priority:
            if event.action in {"LIKE", "PASS", "PASS_GROUP", "MATCH", "UNMATCH"}:
                decisions[event.candidate_id] = event
            elif event.action == "UNDO" and decisions.get(event.candidate_id) and decisions[event.candidate_id].action not in {"MATCH", "UNMATCH"}:
                decisions.pop(event.candidate_id, None)
        elif context in policy.SOCIAL and event.purpose in policy.SOCIAL and event.priority == priority and event.action == "PASS_GROUP":
            decisions[event.candidate_id] = event
    db.info["journey_hidden"] = (actor.user_id, set(hidden))
    for uid, event in decisions.items():
        if event.action not in {"PASS", "PASS_GROUP"} or now() - event.created_at < timedelta(days=90):
            hidden.add(uid)
    for connection in db.query(models.JourneyConnection).filter(models.JourneyConnection.status == "accepted", or_(models.JourneyConnection.first_id == actor.user_id, models.JourneyConnection.second_id == actor.user_id)):
        if connection.purpose == context or priority == 2 and connection.purpose == "friendship":
            hidden.add(connection.second_id if connection.first_id == actor.user_id else connection.first_id)
    candidates = []
    for target in states:
        if target.user_id in hidden:
            continue
        route = pair_allowed(db, actor, target, context, priority, browsing=True)
        if not route:
            continue
        if search:
            values = policy.attributes(target.data)
            location = policy.city(target.data)
            if location:
                values.update({key: location[key] for key in ("country", "region", "city")})
            if not policy.hard_criteria(search, values, premium(db, actor.user_id)):
                continue
        candidates.append((target, route))
    from .journey_recommendations import rank
    recommendation_scores = rank(actor, candidates, career=premium(db, actor.user_id))
    db.info["journey_recommendation_ranked"] = bool(recommendation_scores)
    def preference_order(item):
        target, route = item
        prefs = actor.data.get("preferences", {})
        rules = [prefs.get("criteria", {}), prefs.get("by_intent", {}).get(context, {}).get("criteria", {})]
        attrs = policy.attributes(target.data)
        location = policy.city(target.data)
        if location:
            attrs.update({k: location[k] for k in ("country", "region", "city")})
        satisfied = sum(1 for group in rules for key, rule in group.items() if rule["mode"] == "preferred" and key not in policy.SENSITIVE and (key not in policy.PREMIUM or premium(db, actor.user_id)) and policy.rule_matches(rule, attrs.get(key)) is True)
        return route[0], -satisfied, -recommendation_scores.get(target.user_id, 50.0), -target.last_active_at.timestamp(), target.user_id
    candidates.sort(key=preference_order)
    fingerprint = hashlib.sha256(json.dumps([actor.revision, context, priority, search, [(s.user_id, s.revision, route) for s, route in candidates]], sort_keys=True).encode()).hexdigest()
    return candidates, fingerprint


def contact_allowed(db, connection):
    if connection.purpose not in policy.PURPOSES or connection.status != "accepted" or block_exists(db, connection.first_id, connection.second_id):
        return False
    try:
        first, second = participant(db, connection.first_id, active=True), participant(db, connection.second_id, active=True)
    except HTTPException:
        return False
    requester, recipient = (first, second) if connection.requester_id == first.user_id else (second, first)
    return connection.purpose == "friendship" or bool(policy.routes(requester.data, recipient.data, connection.purpose))


def contact_available(db, connection, actor_id):
    other_id = connection.second_id if connection.first_id == actor_id else connection.first_id
    target = db.get(models.JourneyState, other_id)
    return bool(target and target.published and not readiness(db, target) and not block_exists(db, actor_id, other_id))


def inactivity_reminders():
    """Daily idempotent in-app reminders; never count a reminder as activity."""
    from .database import SessionLocal
    from sqlalchemy.exc import IntegrityError
    with SessionLocal() as db:
        stamp = now()
        rows = db.query(models.JourneyState).filter(models.JourneyState.published.is_(True), models.JourneyState.last_active_at <= stamp - timedelta(days=7)).all()
        for row in rows:
            if not row.data.get("privacy", {}).get("reminders"):
                continue
            week = (stamp - row.last_active_at).days // 7
            key = f"reminder-{row.last_active_at.strftime('%Y%m%d%H%M%S')}-{week}"
            try:
                add_event(db, row.user_id, "INACTIVITY_REMINDER", event_key=key)
                db.commit()
            except IntegrityError:
                db.rollback()  # Another worker already issued this weekly reminder.


def opening_connection(db, chat_id, user_id):
    rows = db.query(models.JourneyConnection).filter_by(chat_id=chat_id, requester_id=user_id, status="pending", super_like=True, opening_message_sent=False).all()
    for connection in rows:
        actor = db.get(models.JourneyState, user_id)
        target_id = connection.second_id if connection.first_id == user_id else connection.first_id
        target = db.get(models.JourneyState, target_id)
        if actor and target and actor.data.get("identity", {}).get("gender") == "female" and not readiness(db, actor) and not readiness(db, target) and actor.published and target.published and pair_allowed(db, actor, target, connection.discovery_purpose, connection.priority):
            return connection
    return None


def chat_allowed(db, chat_id, user_id, allow_opening=False):
    connections = db.query(models.JourneyConnection).filter_by(chat_id=chat_id, status="accepted").all()
    return any(user_id in {c.first_id, c.second_id} and contact_allowed(db, c) for c in connections) or bool(allow_opening and opening_connection(db, chat_id, user_id))
