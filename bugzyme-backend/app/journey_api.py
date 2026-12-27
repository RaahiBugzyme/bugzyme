"""Authenticated post-registration workflow and purpose-scoped connection API."""
import hashlib
import io
import json
import uuid
from datetime import date, timedelta
from typing import Literal
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Response, UploadFile
from jose import JWTError, jwt
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session
from . import models, verification_storage, social_links
from .database import get_db
from . import journey_policy as policy
from . import journey_service as service


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DraftPatch(StrictBody):
    request_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{16,40}$")
    revision: int = Field(ge=0)
    section: str = Field(max_length=30)
    value: dict
    complete: bool = False
    confirm_scope_removal: bool = False
    retain_private_answers: bool = False


class Publication(StrictBody):
    revision: int = Field(ge=0)


class SocialProfile(StrictBody):
    revision: int = Field(ge=0)
    platform: Literal["linkedin", "facebook", "instagram", "threads"]
    url: str = Field(max_length=500)
    visibility: Literal["private", "public", "connections"] = "private"


class Order(StrictBody):
    ids: list[int] = Field(min_length=1, max_length=4)


class Feedback(StrictBody):
    event_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{16,40}$")
    candidate_id: int = Field(gt=0)
    purpose: str = Field(max_length=24)
    priority: Literal[1, 2] = 1
    action: Literal["LIKE", "PASS", "PASS_GROUP", "HIDE_ALL", "UNDO"]


class Invitation(StrictBody):
    request_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{16,40}$")
    candidate_id: int = Field(gt=0)
    purpose: str = Field(max_length=24)
    priority: Literal[1, 2] = 1
    super_like: bool = False


class Reply(StrictBody):
    action: Literal["accept", "decline", "withdraw", "revoke"]


class Search(StrictBody):
    purpose: str = Field(max_length=24)
    priority: Literal[1, 2] = 1
    criteria: dict
    limit: int = Field(default=20, ge=1, le=100)


class Moderation(StrictBody):
    revision: int = Field(ge=0)
    decision: Literal["approve", "reject"]
    adult_age_confirmed: bool = False
    verification_id: int | None = None
    reason: str = Field(min_length=5, max_length=500)


class PhotoDecision(StrictBody):
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=5, max_length=500)


class LocationSuggestion(StrictBody):
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


def router(get_current_user, require_reviewer, secret, manager):
    api = APIRouter(prefix="/api/v1/journey", tags=["Onboarding and discovery"])

    def is_reviewer(user):
        try:
            return user.id in verification_storage.reviewer_user_ids()
        except verification_storage.EvidenceConfigurationError:
            return False

    def response(db, user, row):
        return service.own_response(db, user, row, is_reviewer(user))

    def require_photo(db, photo_id, user, staff=False):
        photo = db.get(models.ProfilePhoto, photo_id)
        profile = db.get(models.UserProfile, photo.profile_id) if photo else None
        if not photo or not profile or profile.user_id != user.id and not (staff and is_reviewer(user)):
            raise HTTPException(404, "Photo unavailable")
        return photo, profile

    @api.get("")
    def get_draft(user=Depends(get_current_user), db: Session = Depends(get_db)):
        row = service.state(db, user, lock=True)
        row.last_active_at = service.now()
        db.commit()
        return response(db, user, row)

    @api.patch("")
    def patch_draft(payload: DraftPatch, user=Depends(get_current_user), db: Session = Depends(get_db)):
        if payload.section not in policy.STEPS or len(json.dumps(payload.value)) > 64000:
            raise HTTPException(422, "Invalid screen or draft size")
        row = service.save(db, user, payload)
        return response(db, user, row)

    @api.put("/social-profile")
    def save_social_profile(payload: SocialProfile, user=Depends(get_current_user), db: Session = Depends(get_db)):
        try:
            value = social_links.validate(payload.platform, payload.url, payload.visibility)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        row = service.state(db, user, lock=True)
        if row.revision != payload.revision:
            if row.data.get("social_profile") == value:
                return response(db, user, row)
            raise HTTPException(409, "Your profile changed in another session. Refresh status before saving again")
        row.data = {**row.data, "social_profile": value}
        row.revision += 1
        db.commit()
        return response(db, user, row)

    @api.delete("/preferences")
    def delete_dormant(user=Depends(get_current_user), db: Session = Depends(get_db)):
        row = service.state(db, user, lock=True)
        prefs = row.data.get("preferences", {})
        cleaned = {**prefs, "by_intent": {scope: {**spec, "criteria": {k: v for k, v in spec.get("criteria", {}).items() if k not in policy.PREMIUM}} for scope, spec in prefs.get("by_intent", {}).items()}}
        row.data = {**row.data, "preferences": cleaned}
        row.revision += 1
        db.commit()
        return response(db, user, row)

    @api.delete("/learning")
    def reset_learning(user=Depends(get_current_user), db: Session = Depends(get_db)):
        row = service.state(db, user, lock=True)
        row.data = {**row.data, "privacy": {**row.data.get("privacy", {}), "personalization": False, "training": False}}
        row.revision += 1
        for event in db.query(models.JourneyEvent).filter(models.JourneyEvent.user_id == user.id, models.JourneyEvent.action.in_(["LIKE", "PASS", "SEARCH"])):
            event.details = {}
        service.add_event(db, user.id, "CONSENT_CHANGED", details={"field": "personalization", "enabled": False, "version": policy.CONSENT_VERSION})
        db.commit()
        return response(db, user, row)

    @api.post("/location/suggest")
    def suggest_location(payload: LocationSuggestion, user=Depends(get_current_user), db: Session = Depends(get_db)):
        service.limited(db, user.id, action="LOCATION_SUGGESTED", limit=6, minutes=60)
        point = {"latitude": payload.latitude, "longitude": payload.longitude}
        selected = min(policy.CITIES.values(), key=lambda city: policy.distance(point, city))
        service.add_event(db, user.id, "LOCATION_SUGGESTED")
        db.commit()
        if policy.distance(point, selected) > 100:
            return {"city": None, "message": "No supported discovery city is nearby. Choose a city manually or use Worldwide. Your coordinates were not stored."}
        return {"city": {"id": selected["id"], "label": selected["label"]}, "message": "Confirm this approximate city. Your coordinates were not stored."}

    @api.post("/photos", status_code=201)
    async def upload_photo(file: UploadFile = File(...), user=Depends(get_current_user), db: Session = Depends(get_db)):
        service.state(db, user, lock=True)
        profile = db.query(models.UserProfile).filter_by(user_id=user.id).first()
        if not profile:
            raise HTTPException(422, "Complete the identity step before adding a photo")
        if len(service.photos(db, user.id)) >= 4:
            raise HTTPException(422, "Your gallery can hold up to four photos")
        content = await file.read(10 * 1024 * 1024 + 1)
        await file.close()
        if not content or len(content) > 10 * 1024 * 1024:
            raise HTTPException(422, "Choose an image up to 10 MB")
        try:
            with Image.open(io.BytesIO(content)) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"} or image.width * image.height > 24_000_000:
                    raise ValueError()
                image.load()
                safe = ImageOps.exif_transpose(image).convert("RGB")
                safe.thumbnail((1600, 1600))
                output = io.BytesIO()
                safe.save(output, format="JPEG", quality=88)
                cleaned = output.getvalue()
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            raise HTTPException(422, "Choose a readable JPEG, PNG or WebP image") from None
        key = "profile_" + uuid.uuid4().hex
        filename = key + ".jpg"
        current = service.photos(db, user.id)
        photo = models.ProfilePhoto(profile_id=profile.id, storage_key=key, photo_url="/uploads/profiles/" + filename, display_order=len(current) + 1, is_primary=not current)
        db.add(photo)
        db.flush()
        db.add(models.ProfilePhotoAsset(photo_id=photo.id, filename=filename, mime_type="image/jpeg", content=cleaned))
        db.add(models.JourneyPhotoReview(photo_id=photo.id, status="pending"))
        row = db.get(models.JourneyState, user.id)
        row.revision += 1
        db.commit()
        return response(db, user, row)

    @api.get("/photos/{photo_id}/content")
    def photo_content(photo_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
        photo = db.get(models.ProfilePhoto, photo_id)
        profile = db.get(models.UserProfile, photo.profile_id) if photo else None
        if not photo or not profile:
            raise HTTPException(404, "Profile photo unavailable")
        if profile.user_id != user.id and not is_reviewer(user):
            target = db.get(models.JourneyState, profile.user_id)
            actor = db.get(models.JourneyState, user.id)
            review = db.get(models.JourneyPhotoReview, photo.id)
            if not actor or not target or not service.photo_visible(review) or not any(service.pair_allowed(db, actor, target, scope, browsing=True) for scope in policy.purposes(actor.data)):
                raise HTTPException(404, "Profile photo unavailable")
        asset = db.get(models.ProfilePhotoAsset, photo.id)
        if not asset:
            raise HTTPException(404, "The original photo is unavailable. Upload it again")
        return Response(content=asset.content, media_type=asset.mime_type, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    @api.put("/photos/order")
    def order_photos(payload: Order, user=Depends(get_current_user), db: Session = Depends(get_db)):
        row = service.state(db, user, lock=True)
        current = service.photos(db, user.id)
        if len(set(payload.ids)) != len(payload.ids) or set(payload.ids) != {p.id for p, _ in current}:
            raise HTTPException(422, "Include each of your photos exactly once")
        positions = {photo_id: index for index, photo_id in enumerate(payload.ids)}
        for photo, _ in current:
            photo.display_order, photo.is_primary = positions[photo.id] + 1, positions[photo.id] == 0
        row.revision += 1
        db.commit()
        return response(db, user, row)

    @api.delete("/photos/{photo_id}")
    def delete_photo(photo_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
        row = service.state(db, user, lock=True)
        photo, _ = require_photo(db, photo_id, user)
        db.delete(photo)
        db.flush()
        remaining = service.photos(db, user.id)
        for index, (item, _) in enumerate(remaining):
            item.display_order, item.is_primary = index + 1, index == 0
        row.revision += 1
        if not remaining:
            row.published = False
            row.completed = [step for step in row.completed if step != "photos"]
        db.commit()
        return response(db, user, row)

    @api.post("/publish")
    def publish(payload: Publication, user=Depends(get_current_user), db: Session = Depends(get_db)):
        row = service.state(db, user, lock=True)
        if payload.revision != row.revision and not (row.published and payload.revision == row.revision - 1):
            raise HTTPException(409, "Your profile changed. Refresh the review before publishing")
        reason = service.readiness(db, row, publication=True)
        if reason:
            raise HTTPException(403, reason)
        if not row.published:
            row.published = True
            row.revision += 1
            service.add_event(db, user.id, "PROFILE_PUBLISHED")
        row.last_active_at = service.now()
        db.commit()
        return response(db, user, row)

    @api.post("/reactivate")
    def reactivate(user=Depends(get_current_user), db: Session = Depends(get_db)):
        row = service.state(db, user, lock=True)
        was_active = row.published and not row.paused
        row.paused = False
        row.data = {**row.data, "privacy": {**row.data.get("privacy", {}), "discoverable": True}}
        reason = service.readiness(db, row, publication=True)
        if reason:
            raise HTTPException(403, reason)
        row.published, row.last_active_at = True, service.now()
        if not was_active:
            row.revision += 1
        db.commit()
        return response(db, user, row)

    def page(db, actor, purpose, priority, limit, cursor=None, search=None):
        candidates, fingerprint = service.discovery_rows(db, actor, purpose, priority, search)
        offset = 0
        if cursor:
            try:
                decoded = jwt.decode(cursor, secret, algorithms=["HS256"], audience="journey-discovery")
                if decoded.get("actor") != actor.user_id or decoded.get("fingerprint") != fingerprint or decoded.get("kind") != "journey-cursor" or type(decoded.get("offset")) is not int:
                    raise ValueError()
                offset = decoded["offset"]
                if not 0 <= offset <= len(candidates):
                    raise ValueError()
            except (JWTError, ValueError, TypeError):
                raise HTTPException(409, {"message": "Your discovery list changed or expired. Restart to see current profiles", "code": "stale_cursor"}) from None
        cards = []
        for target, route in candidates[offset:offset + limit]:
            db.refresh(target)
            try:
                if not service.pair_allowed(db, actor, target, purpose, priority, browsing=True):
                    continue
                item = service.card(db, actor.user_id, target, route[1], route[0])
                if target.data.get("privacy", {}).get("share_distance"):
                    distance = policy.distance(policy.city(actor.data), policy.city(target.data))
                    if distance is not None:
                        item["distance_band"] = next((f"Within {upper:,} km" for upper in (10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 20017) if distance < upper), "Worldwide")
                cards.append(item)
            except HTTPException:
                continue
        next_cursor = None
        if offset + limit < len(candidates):
            next_cursor = jwt.encode({"kind": "journey-cursor", "aud": "journey-discovery", "actor": actor.user_id, "fingerprint": fingerprint, "offset": offset + limit, "exp": service.now() + timedelta(minutes=15)}, secret, algorithm="HS256")
        return {"profiles": cards, "next_cursor": next_cursor, "ranking": "bundled_recommendations" if db.info.get("journey_recommendation_ranked") else "explicit_filters", "model_status": "Bundled recommendations" if db.info.get("journey_recommendation_ranked") else "Explicit filters"}

    @api.get("/discovery")
    def discover(purpose: str = Query(max_length=24), priority: int = Query(default=1, ge=1, le=2), limit: int = Query(default=12, ge=1, le=100), cursor: str | None = Query(default=None, max_length=3000), user=Depends(get_current_user), db: Session = Depends(get_db)):
        actor = service.participant(db, user.id, browsing=True)
        service.limited(db, user.id)
        service.touch(db, user.id)
        service.add_event(db, user.id, "DISCOVERY_OPENED", purpose=purpose)
        db.commit()
        return page(db, actor, purpose, priority, limit, cursor)

    @api.post("/discovery/search")
    def search(payload: Search, user=Depends(get_current_user), db: Session = Depends(get_db)):
        actor = service.participant(db, user.id, browsing=True)
        if payload.purpose not in policy.purposes(actor.data):
            raise HTTPException(422, "Choose a selected purpose")
        service.limited(db, user.id)
        try:
            query = policy.criteria(payload.criteria, [c["field"] for c in policy.catalog_for(payload.purpose)], service.premium(db, user.id), query=True)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        details = {k: v for k, v in query.items() if k not in policy.SENSITIVE | policy.PREMIUM} if actor.data.get("privacy", {}).get("personalization") else {}
        service.add_event(db, user.id, "SEARCH", purpose=payload.purpose, priority=payload.priority, details=details)
        service.touch(db, user.id)
        db.commit()
        return page(db, actor, payload.purpose, payload.priority, payload.limit, search=query)

    @api.get("/profiles/{candidate_id}")
    def public_profile(candidate_id: int, purpose: str = Query(max_length=24), priority: int = Query(default=1, ge=1, le=2), user=Depends(get_current_user), db: Session = Depends(get_db)):
        actor = service.participant(db, user.id, browsing=True)
        target = db.get(models.JourneyState, candidate_id)
        if candidate_id == user.id or not target or not service.pair_allowed(db, actor, target, purpose, priority, browsing=True):
            raise HTTPException(404, "Profile unavailable")
        return service.card(db, user.id, target, purpose if priority == 1 else "friendship", priority)

    @api.post("/interactions")
    def feedback(payload: Feedback, user=Depends(get_current_user), db: Session = Depends(get_db)):
        previous_submission = db.get(models.JourneyEvent, f"{user.id}:{payload.event_id}")
        if previous_submission:
            if (previous_submission.action, previous_submission.candidate_id, previous_submission.purpose, previous_submission.priority) != (payload.action, payload.candidate_id, payload.purpose, payload.priority):
                raise HTTPException(409, "That submission ID was already used")
            return {"recorded": True, "duplicate": True, "purpose": payload.purpose, "opens_chat": False}
        actor = service.participant(db, user.id)
        service.limited(db, user.id)
        target = db.get(models.JourneyState, payload.candidate_id)
        if payload.candidate_id == user.id or not target or not service.pair_allowed(db, actor, target, payload.purpose, payload.priority):
            raise HTTPException(404, "Profile unavailable")
        if payload.action == "PASS_GROUP" and payload.purpose not in policy.SOCIAL:
            raise HTTPException(422, "Group pass applies to Friendship")
        if payload.action == "UNDO":
            irreversible = db.query(models.JourneyEvent.id).filter(models.JourneyEvent.user_id == user.id, models.JourneyEvent.candidate_id == payload.candidate_id, models.JourneyEvent.action.in_(["HIDE_ALL", "BLOCK", "MATCH", "UNMATCH"])).first()
            previous = db.query(models.JourneyEvent).filter_by(user_id=user.id, candidate_id=payload.candidate_id, purpose=payload.purpose, priority=payload.priority).filter(models.JourneyEvent.action.in_(["LIKE", "PASS", "PASS_GROUP", "UNDO"])).order_by(models.JourneyEvent.created_at.desc(), models.JourneyEvent.id.desc()).first()
            if irreversible or not previous or previous.action == "UNDO":
                raise HTTPException(409, "There is no reversible like or pass for this profile")
        details = {}
        if payload.action in {"LIKE", "PASS"} and actor.data.get("privacy", {}).get("personalization"):
            attrs = policy.attributes(target.data)
            privacy = target.data.get("privacy", {})
            snapshot = {"age": attrs.get("age")}
            for key in ("interests", "languages"):
                if privacy.get("share_" + key) and key in attrs:
                    snapshot[key] = attrs[key]
            details = {"candidate_snapshot": snapshot, "consent_version": policy.CONSENT_VERSION}
        _, duplicate = service.add_event(db, user.id, payload.action, payload.purpose, payload.candidate_id, payload.priority, details, payload.event_id)
        db.commit()
        return {"recorded": True, "duplicate": duplicate, "purpose": payload.purpose, "opens_chat": False}

    def connection_view(db, user, connection):
        other_id = connection.second_id if user.id == connection.first_id else connection.first_id
        target = db.get(models.JourneyState, other_id)
        available = bool(target and target.published and not service.readiness(db, target) and not service.block_exists(db, user.id, other_id))
        return {"social_profile": service.visible_social_profile(db, user.id, target) if available else None, "id": connection.id, "candidate_id": other_id, "name": target.data.get("identity", {}).get("display_name", "Member") if available else "Profile unavailable", "purpose": connection.purpose,
            "status": connection.status if available else "unavailable", "incoming": connection.requester_id != user.id,
            "super_like": connection.super_like, "opening_message_sent": connection.opening_message_sent,
            "chat_id": connection.chat_id if service.contact_allowed(db, connection) or available and connection.status == "pending" and connection.super_like else None, "updated_at": connection.updated_at.isoformat()}

    @api.get("/connections")
    def connections(user=Depends(get_current_user), db: Session = Depends(get_db)):
        # A pending or paused account can still decline/withdraw an old request.
        rows = db.query(models.JourneyConnection).filter(models.JourneyConnection.purpose.in_(policy.PURPOSES), or_(models.JourneyConnection.first_id == user.id, models.JourneyConnection.second_id == user.id)).order_by(models.JourneyConnection.updated_at.desc()).limit(200).all()
        return [connection_view(db, user, row) for row in rows]

    @api.post("/connections", status_code=201)
    def invite(payload: Invitation, background: BackgroundTasks, user=Depends(get_current_user), db: Session = Depends(get_db)):
        actor = service.participant(db, user.id)
        if payload.candidate_id == user.id:
            raise HTTPException(422, "Choose another profile")
        first, second = sorted([user.id, payload.candidate_id])
        db.query(models.User).filter(models.User.id.in_([first, second])).order_by(models.User.id).with_for_update().all()
        # A draft edit may have committed while this invitation waited for the
        # pair lock. Evaluate the choices protected by the lock, not the copy
        # loaded before it.
        db.refresh(actor)
        key = f"{user.id}:{payload.request_id}"
        duplicate = db.query(models.JourneyConnection).filter_by(request_key=key).first()
        if duplicate:
            if payload.candidate_id not in {duplicate.first_id, duplicate.second_id} or duplicate.discovery_purpose != payload.purpose or duplicate.priority != payload.priority or duplicate.super_like != payload.super_like:
                raise HTTPException(409, "That invitation ID was already used")
            return connection_view(db, user, duplicate)
        service.limited(db, user.id, action="INVITATION_SENT", limit=20, minutes=1440)
        target = db.get(models.JourneyState, payload.candidate_id)
        route = service.pair_allowed(db, actor, target, payload.purpose, payload.priority) if target else None
        if not route:
            raise HTTPException(404, "Profile unavailable for this connection")
        if payload.super_like and actor.data.get("identity", {}).get("gender") != "female":
            raise HTTPException(403, "Only a woman sending a Super Like can send an opening message")
        scope = "friendship" if payload.priority == 2 else payload.purpose
        row = db.query(models.JourneyConnection).filter_by(first_id=first, second_id=second, purpose=scope).first()
        if row and row.status in {"pending", "accepted"}:
            return connection_view(db, user, row)
        if row and service.now() - row.updated_at < timedelta(hours=24):
            raise HTTPException(429, "Please wait before sending another invitation to this person")
        if not row:
            row = models.JourneyConnection(first_id=first, second_id=second, requester_id=user.id, purpose=scope, discovery_purpose=payload.purpose, priority=payload.priority, request_key=key)
            db.add(row)
        else:
            row.requester_id, row.status, row.request_key, row.updated_at = user.id, "pending", key, service.now()
            row.discovery_purpose, row.priority = payload.purpose, payload.priority
        row.super_like, row.opening_message_sent = payload.super_like, False
        if payload.super_like:
            chat = db.query(models.Chat).filter_by(user1_id=first, user2_id=second).first()
            if not chat:
                chat = models.Chat(user1_id=first, user2_id=second)
                db.add(chat)
                db.flush()
            # A Super Like permits an opening message, not a mutual match.
            # The Match row is created only by the recipient's acceptance.
            row.chat_id = chat.id
        service.add_event(db, user.id, "INVITATION_SENT", payload.purpose, payload.candidate_id, payload.priority)
        db.commit()
        background.add_task(manager.send_to_user, payload.candidate_id, {"type": "connection_request"}, None)
        return connection_view(db, user, row)

    @api.post("/connections/{connection_id}/respond")
    def respond(connection_id: int, payload: Reply, background: BackgroundTasks, user=Depends(get_current_user), db: Session = Depends(get_db)):
        row = db.get(models.JourneyConnection, connection_id)
        if not row or user.id not in {row.first_id, row.second_id}:
            raise HTTPException(404, "Connection not found")
        db.query(models.User).filter(models.User.id.in_([row.first_id, row.second_id])).order_by(models.User.id).with_for_update().all()
        db.refresh(row)
        if payload.action in {"accept", "decline"} and row.requester_id == user.id:
            raise HTTPException(403, "Only the recipient can respond")
        if payload.action == "withdraw" and row.requester_id != user.id:
            raise HTTPException(403, "Only the sender can withdraw")
        target_status = {"accept": "accepted", "decline": "declined", "withdraw": "revoked", "revoke": "revoked"}[payload.action]
        if row.status == target_status:
            return connection_view(db, user, row)
        if payload.action in {"decline", "withdraw"} and row.status != "pending":
            raise HTTPException(409, "This invitation is no longer pending")
        if payload.action == "accept":
            if row.status != "pending":
                raise HTTPException(409, "This invitation is no longer pending")
            first, second = service.participant(db, row.first_id, active=True), service.participant(db, row.second_id, active=True)
            requester = first if first.user_id == row.requester_id else second
            recipient = second if requester is first else first
            if not service.pair_allowed(db, requester, recipient, row.discovery_purpose, row.priority):
                raise HTTPException(403, "This invitation no longer meets both members' current choices")
            # Friendship requests, including P2, are accepted as friendship only;
            # both explicit acceptances remain valid without romantic escalation.
            if service.block_exists(db, first.user_id, second.user_id):
                raise HTTPException(403, "This connection is no longer available")
            if row.purpose == "friendship":
                # Still recheck current non-weakenable age/language/radius criteria.
                for a, b in ((first, second), (second, first)):
                    if not policy.saved_constraints(a.data, b.data, service.premium(db, a.user_id), b, bool(db.query(models.UserProfile.is_face_verified).filter_by(user_id=b.user_id).scalar()), "friendship", service.now()):
                        raise HTTPException(403, "This friendship is no longer available")
            chat = db.query(models.Chat).filter_by(user1_id=row.first_id, user2_id=row.second_id).first()
            if not chat:
                chat = models.Chat(user1_id=row.first_id, user2_id=row.second_id)
                db.add(chat)
                db.flush()
            match = db.query(models.Match).filter_by(user1_id=row.first_id, user2_id=row.second_id).first()
            if not match:
                match = models.Match(user1_id=row.first_id, user2_id=row.second_id, chat_id=chat.id, compatibility_score=None)
                db.add(match)
            match.is_active, match.chat_id = True, chat.id
            row.chat_id = chat.id
            service.add_event(db, row.first_id, "MATCH", row.purpose, row.second_id)
            service.add_event(db, row.second_id, "MATCH", row.purpose, row.first_id)
        row.status, row.updated_at = target_status, service.now()
        if target_status == "revoked":
            service.add_event(db, row.first_id, "UNMATCH", row.purpose, row.second_id)
            service.add_event(db, row.second_id, "UNMATCH", row.purpose, row.first_id)
        db.commit()
        if row.chat_id:
            if target_status == "revoked" and not db.query(models.JourneyConnection.id).filter_by(chat_id=row.chat_id, status="accepted").first():
                match = db.query(models.Match).filter_by(chat_id=row.chat_id).first()
                if match:
                    match.is_active = False
                    db.commit()
            for uid in (row.first_id, row.second_id):
                background.add_task(manager.send_to_user, uid, {"type": "match_created" if target_status == "accepted" else "match_unmatched", "chat_id": row.chat_id}, row.chat_id)
                if target_status == "revoked":
                    background.add_task(manager.close_chat_sockets, [uid], row.chat_id)
        return connection_view(db, user, row)

    @api.get("/notifications")
    def notifications(user=Depends(get_current_user), db: Session = Depends(get_db)):
        requests = db.query(models.JourneyConnection).filter(models.JourneyConnection.requester_id != user.id, models.JourneyConnection.status == "pending", or_(models.JourneyConnection.first_id == user.id, models.JourneyConnection.second_id == user.id)).all()
        return {"requests": [connection_view(db, user, row) for row in requests if service.contact_available(db, row, user.id)], "reminders": [{"id": e.id, "message": "Your profile is hidden after 30 days without activity. Return when you are ready; your account is retained."} for e in db.query(models.JourneyEvent).filter_by(user_id=user.id, action="INACTIVITY_REMINDER").filter(models.JourneyEvent.created_at > service.now() - timedelta(days=7)).limit(1)]}

    @api.get("/review/metrics")
    def metrics(reviewer=Depends(require_reviewer), db: Session = Depends(get_db)):
        from sqlalchemy import func
        # Aggregate product-health events only; never return individual histories.
        results = db.query(models.JourneyEvent.action, func.count(models.JourneyEvent.id), func.count(func.distinct(models.JourneyEvent.user_id))).filter(models.JourneyEvent.action.in_(["PROFILE_PUBLISHED", "INVITATION_SENT", "MATCH", "UNMATCH", "BLOCK"])).group_by(models.JourneyEvent.action).all()
        return {"events": {action: count for action, count, members in results if members >= 5}, "minimum_cohort": 5, "model_status": "paused", "objective": "mutual appropriate connections"}

    @api.get("/review/queue")
    def review_queue(reviewer=Depends(require_reviewer), db: Session = Depends(get_db)):
        rows = db.query(models.JourneyState).filter(models.JourneyState.user_id != reviewer.id).order_by(models.JourneyState.last_active_at.desc()).limit(100).all()
        result = []
        for row in rows:
            proof = db.query(models.UserVerification).filter_by(user_id=row.user_id, verification_type="id_govt", status="passed").order_by(models.UserVerification.reviewed_at.desc()).first()
            if proof:
                review = json.loads(proof.details_json or "{}").get("review", {})
                if review.get("date_of_birth") != row.data.get("identity", {}).get("date_of_birth"):
                    proof = None
            result.append({"user_id": row.user_id, "revision": row.revision, "name": row.data.get("identity", {}).get("display_name", "Member"), "date_of_birth": row.data.get("identity", {}).get("date_of_birth"), "bio": row.data.get("introduction", {}).get("bio", ""), "prompt": row.data.get("introduction", {}).get("prompt", ""), "suggestion": row.data.get("interests", {}).get("suggestion", ""), "verification_id": proof.id if proof else None, "content_status": row.content_status, "safety_state": row.safety_state,
                "photos": [{"id": photo.id, "url": f"/api/v1/journey/photos/{photo.id}/content", "status": review.status if review else "needs_review"} for photo, review in service.photos(db, row.user_id)]})
        return result

    @api.post("/review/{user_id}")
    def moderate(user_id: int, payload: Moderation, reviewer=Depends(require_reviewer), db: Session = Depends(get_db)):
        user = db.get(models.User, user_id)
        if not user or user.id == reviewer.id:
            raise HTTPException(403, "Review another member; self-approval is not allowed")
        row = service.state(db, user, lock=True)
        if row.revision != payload.revision:
            raise HTTPException(409, "The profile changed. Reload before reviewing")
        if payload.decision == "approve":
            proof = db.get(models.UserVerification, payload.verification_id) if payload.verification_id else None
            details = json.loads(proof.details_json or "{}") if proof else {}
            dob = row.data.get("identity", {}).get("date_of_birth")
            if not payload.adult_age_confirmed or not proof or proof.user_id != user_id or proof.verification_type != "id_govt" or proof.status != "passed" or details.get("review", {}).get("decision") != "approve" or details.get("review", {}).get("date_of_birth") != dob or not dob or policy.age(dob) < 18:
                raise HTTPException(422, "An approved government-ID review and explicit adult-age confirmation are required")
            row.assured_dob, row.verification_id = date.fromisoformat(dob), proof.id
            row.safety_state, row.content_status = "clear", "approved"
        else:
            row.safety_state, row.content_status, row.published = "restricted", "rejected", False
        row.reviewer_id, row.reviewed_at, row.review_reason = reviewer.id, service.now(), payload.reason
        row.revision += 1
        service.add_event(db, reviewer.id, "MODERATION_DECISION", candidate_id=user_id, details={"decision": payload.decision, "reason": payload.reason, "verification_id": payload.verification_id})
        db.commit()
        return {"reviewed": True}

    @api.post("/review/photos/{photo_id}")
    def moderate_photo(photo_id: int, payload: PhotoDecision, reviewer=Depends(require_reviewer), db: Session = Depends(get_db)):
        photo, profile = require_photo(db, photo_id, reviewer, staff=True)
        if profile.user_id == reviewer.id:
            raise HTTPException(403, "Self-approval is not allowed")
        db.query(models.User).filter_by(id=profile.user_id).with_for_update().first()
        # Photo deletion takes the same owner lock. Recheck after waiting so a
        # concurrent deletion cannot leave a dangling moderation record.
        db.expire_all()
        photo, profile = require_photo(db, photo_id, reviewer, staff=True)
        if payload.decision == "approve" and not db.get(models.ProfilePhotoAsset, photo.id):
            raise HTTPException(422, "The photo bytes are unavailable; ask the member to upload it again")
        record = db.get(models.JourneyPhotoReview, photo.id)
        if not record:
            record = models.JourneyPhotoReview(photo_id=photo.id)
            db.add(record)
        record.status = "approved" if payload.decision == "approve" else "rejected"
        record.reason, record.reviewer_id, record.reviewed_at = payload.reason, reviewer.id, service.now()
        row = db.get(models.JourneyState, profile.user_id)
        if row:
            row.revision += 1
        service.add_event(db, reviewer.id, "PHOTO_MODERATION", candidate_id=profile.user_id, details={"photo_id": photo.id, "decision": payload.decision, "reason": payload.reason})
        db.commit()
        return {"reviewed": True}

    return api
