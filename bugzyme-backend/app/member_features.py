"""Optional member details, discovery filters, turn-based games and communities."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_, func, select, exists
from sqlalchemy.orm import Session
from . import models
from .database import get_db

GROUPS = {"board-games": "Board games", "books": "Books", "travel": "Travel", "music": "Music", "food": "Food", "fitness": "Fitness", "art": "Art", "technology": "Technology"}


class Details(BaseModel):
    region: str = Field(default="", max_length=80)
    religion: str = Field(default="", max_length=80)
    professions: list[str] = Field(default_factory=list, max_length=12)
    interests: list[str] = Field(default_factory=list, max_length=30)
    languages: list[str] = Field(default_factory=list, max_length=12)
    games: list[str] = Field(default_factory=list, max_length=12)


class Preferences(BaseModel):
    global_discovery: bool = True
    cities: list[str] = Field(default_factory=list, max_length=20)
    regions: list[str] = Field(default_factory=list, max_length=20)
    religions: list[str] = Field(default_factory=list, max_length=20)
    professions: list[str] = Field(default_factory=list, max_length=20)
    interests: list[str] = Field(default_factory=list, max_length=30)


class MemberInput(BaseModel):
    details: Details
    preferences: Preferences


def normalized(values):
    return {str(value).strip().casefold() for value in values if value is not None and str(value).strip()}


def clean(value):
    result = value.model_dump()
    for key, item in result.items():
        if isinstance(item, list):
            if any(not isinstance(v, str) or len(v) > 80 for v in item):
                raise HTTPException(422, "Each option must contain at most 80 characters")
            result[key] = list(dict.fromkeys(v.strip() for v in item if v.strip()))
        elif isinstance(item, str):
            result[key] = item.strip()
    return result


def preference_filters(db, user_id):
    member = db.get(models.MemberPreferences, user_id)
    preferences = member.preferences if member else {}
    if preferences.get("global_discovery", True):
        return []
    filters = []
    if normalized(preferences.get("cities", [])):
        filters.append(func.lower(models.UserProfile.city).in_(normalized(preferences["cities"])))
    # Keep optional filters inside SQL, before feed ranking and pagination.
    for pref, detail in (("regions", "region"), ("religions", "religion"), ("professions", "professions"), ("interests", "interests")):
        wanted = normalized(preferences.get(pref, []))
        if not wanted:
            continue
        if pref in ("regions", "religions"):
            matches = func.lower(models.MemberPreferences.details[detail].as_string()).in_(wanted)
        else:
            values = func.json_array_elements_text(models.MemberPreferences.details[detail]).table_valued("value").alias()
            matches = exists(select(1).select_from(values).where(func.lower(values.c.value).in_(wanted)).correlate(models.MemberPreferences))
        member_match = models.UserProfile.user_id.in_(select(models.MemberPreferences.user_id).where(matches))
        if pref == "professions":
            member_match = or_(member_match, func.lower(models.UserProfile.profession).in_(wanted))
        elif pref == "interests":
            interests = func.json_array_elements_text(models.UserProfile.interests).table_valued("value").alias()
            legacy = exists(select(1).select_from(interests).where(func.lower(interests.c.value).in_(wanted)).correlate(models.UserProfile))
            member_match = or_(member_match, legacy)
        filters.append(member_match)
    return filters


class GameStart(BaseModel):
    kind: str


class GameMove(BaseModel):
    revision: int = Field(ge=0)
    cell: int = Field(ge=0, le=41)


class PostInput(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


def apply_move(state, user_id, cell):
    """Validate a move using server state. The client cannot submit a board or winner."""
    if state["status"] != "playing" or state["turn"] != user_id:
        raise HTTPException(409, "Wait for your turn or start a new game")
    board = list(state["board"])
    width = 3 if state["kind"] == "tic-tac-toe" else 7
    height = 3 if width == 3 else 6
    target = cell
    if width == 7:
        if cell >= 7:
            raise HTTPException(422, "Choose a column from 0 to 6")
        target = next((row * 7 + cell for row in range(5, -1, -1) if board[row * 7 + cell] == 0), -1)
    if target < 0 or target >= len(board) or board[target] != 0:
        raise HTTPException(409, "That space is unavailable")
    board[target] = user_id
    required = 3 if width == 3 else 4
    won = False
    for row in range(height):
        for col in range(width):
            for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                cells = [(row + dr * n, col + dc * n) for n in range(required)]
                if all(0 <= r < height and 0 <= c < width and board[r * width + c] == user_id for r, c in cells):
                    won = True
    return {**state, "board": board, "revision": state["revision"] + 1,
            "winner": user_id if won else None,
            "status": "won" if won else ("draw" if all(board) else "playing"),
            "turn": next(p for p in state["players"] if p != user_id)}


def router(get_current_user, active_chat, other_user, require_profile):
    api = APIRouter(prefix="/api/v1")

    def require_group(key):
        if key not in GROUPS:
            raise HTTPException(404, "Community not found")

    def require_chat(db, chat_id, user_id):
        chat = active_chat(db, chat_id, user_id)
        if not chat:
            raise HTTPException(403, "An active, unblocked match is required")
        return chat

    @api.get("/member/preferences")
    def get_preferences(user=Depends(get_current_user), db: Session = Depends(get_db)):
        member = db.get(models.MemberPreferences, user.id)
        return {"details": member.details if member else Details().model_dump(), "preferences": member.preferences if member else Preferences().model_dump()}

    @api.put("/member/preferences")
    def put_preferences(payload: MemberInput, user=Depends(get_current_user), db: Session = Depends(get_db)):
        member = db.get(models.MemberPreferences, user.id)
        if not member:
            member = models.MemberPreferences(user_id=user.id)
            db.add(member)
        member.details, member.preferences = clean(payload.details), clean(payload.preferences)
        db.commit()
        return {"details": member.details, "preferences": member.preferences}

    @api.get("/member/{user_id}/details")
    def get_details(user_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
        if user_id != user.id:
            raise HTTPException(409, "Use the purpose-specific profile endpoint; private details are not public")
        blocked = db.query(models.UserBlock).filter(or_(and_(models.UserBlock.blocker_id == user.id, models.UserBlock.blocked_id == user_id), and_(models.UserBlock.blocker_id == user_id, models.UserBlock.blocked_id == user.id))).first()
        if blocked or not db.get(models.User, user_id):
            raise HTTPException(404, "Profile unavailable")
        member = db.get(models.MemberPreferences, user_id)
        return member.details if member else Details().model_dump()

    @api.get("/chats/{chat_id}/games")
    def games(chat_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
        require_chat(db, chat_id, user.id)
        return [{"id": game.id, **game.state} for game in db.query(models.BoardGame).filter_by(chat_id=chat_id).order_by(models.BoardGame.id.desc()).limit(10)]

    @api.post("/chats/{chat_id}/games", status_code=201)
    def start_game(chat_id: int, payload: GameStart, user=Depends(get_current_user), db: Session = Depends(get_db)):
        chat = require_chat(db, chat_id, user.id)
        # Serialize starts per chat so repeated clicks cannot create parallel live games.
        db.query(models.Chat).filter_by(id=chat_id).with_for_update().first()
        existing = db.query(models.BoardGame).filter_by(chat_id=chat_id).order_by(models.BoardGame.id.desc()).first()
        if existing and existing.state["status"] == "playing":
            raise HTTPException(409, "Finish the current game first")
        if payload.kind not in ("tic-tac-toe", "connect-four"):
            raise HTTPException(422, "Choose Tic-tac-toe or Connect Four")
        game = models.BoardGame(chat_id=chat_id, state={"kind": payload.kind, "players": [user.id, other_user(chat, user.id)], "turn": user.id, "board": [0] * (9 if payload.kind == "tic-tac-toe" else 42), "status": "playing", "winner": None, "revision": 0})
        db.add(game)
        db.commit()
        return {"id": game.id, **game.state}

    @api.post("/chats/{chat_id}/games/{game_id}/moves")
    def move(chat_id: int, game_id: int, payload: GameMove, user=Depends(get_current_user), db: Session = Depends(get_db)):
        require_chat(db, chat_id, user.id)
        game = db.query(models.BoardGame).filter_by(id=game_id, chat_id=chat_id).with_for_update().first()
        if not game:
            raise HTTPException(404, "Game not found")
        if game.state["revision"] != payload.revision:
            raise HTTPException(409, "The board changed. Refresh and try again")
        game.state = apply_move(game.state, user.id, payload.cell)
        db.commit()
        return {"id": game.id, **game.state}

    @api.get("/communities")
    def communities(user=Depends(get_current_user), db: Session = Depends(get_db)):
        require_profile(db, user.id)
        joined = {m.group_key for m in db.query(models.CommunityMembership).filter_by(user_id=user.id)}
        return [{"key": key, "name": name, "joined": key in joined} for key, name in GROUPS.items()]

    @api.put("/communities/{key}/membership")
    def join(key: str, user=Depends(get_current_user), db: Session = Depends(get_db)):
        require_group(key)
        require_profile(db, user.id)
        db.query(models.User).filter_by(id=user.id).with_for_update().first()
        if not db.get(models.CommunityMembership, (user.id, key)):
            db.add(models.CommunityMembership(user_id=user.id, group_key=key))
            db.commit()
        return {"joined": True}

    @api.delete("/communities/{key}/membership")
    def leave(key: str, user=Depends(get_current_user), db: Session = Depends(get_db)):
        require_group(key)
        db.query(models.CommunityMembership).filter_by(user_id=user.id, group_key=key).delete()
        db.commit()
        return {"joined": False}

    @api.get("/communities/{key}/posts")
    def posts(key: str, before: int | None = Query(default=None, gt=0), user=Depends(get_current_user), db: Session = Depends(get_db)):
        require_group(key)
        require_profile(db, user.id)
        if not db.get(models.CommunityMembership, (user.id, key)):
            raise HTTPException(403, "Join this community to read its conversations")
        blocks = db.query(models.UserBlock).filter(or_(models.UserBlock.blocker_id == user.id, models.UserBlock.blocked_id == user.id)).all()
        excluded = {b.blocked_id if b.blocker_id == user.id else b.blocker_id for b in blocks}
        query = db.query(models.CommunityPost, models.User).join(models.User, models.CommunityPost.user_id == models.User.id).filter(models.CommunityPost.group_key == key, ~models.CommunityPost.user_id.in_(excluded))
        if before:
            query = query.filter(models.CommunityPost.id < before)
        return [{"id": p.id, "user_id": u.id, "name": u.full_name or u.username, "body": p.body, "created_at": p.created_at.isoformat()} for p, u in query.order_by(models.CommunityPost.id.desc()).limit(50)]

    @api.post("/communities/{key}/posts", status_code=201)
    def post(key: str, payload: PostInput, user=Depends(get_current_user), db: Session = Depends(get_db)):
        require_group(key)
        require_profile(db, user.id)
        if not db.get(models.CommunityMembership, (user.id, key)):
            raise HTTPException(403, "Join this community before posting")
        if not payload.body.strip():
            raise HTTPException(422, "Write a message first")
        # Serialize per-author writes and cap burst posting.
        db.query(models.User).filter_by(id=user.id).with_for_update().first()
        from datetime import datetime, timedelta
        count = db.query(models.CommunityPost).filter(models.CommunityPost.user_id == user.id, models.CommunityPost.created_at > datetime.utcnow() - timedelta(minutes=1)).count()
        if count >= 10:
            raise HTTPException(429, "Please wait before posting again")
        item = models.CommunityPost(group_key=key, user_id=user.id, body=payload.body.strip())
        db.add(item)
        db.commit()
        return {"id": item.id}

    return api
