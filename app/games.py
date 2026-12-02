"""Tap-only couple games: question bank and scoring helpers.

The games are intentionally asynchronous and text-free so two matched users can
play without a realtime connection or a keyboard. Answers are stored one row per
user/question and only revealed to both players once both have finished.
"""

from __future__ import annotations

import random
from typing import Any

GAME_TYPES = ("this_or_that", "emoji_battle")
QUESTIONS_PER_GAME = 10
GAME_TTL_HOURS = 24

# ---------- This or That ----------
# Every question has exactly two options. `value` is the stored answer and is
# stable across question-bank edits.
THIS_OR_THAT: list[dict[str, Any]] = [
    {
        "id": "weekend",
        "prompt": "Perfect weekend?",
        "options": [
            {"value": "beach", "label": "Beach", "emoji": "🏖"},
            {"value": "mountains", "label": "Mountains", "emoji": "🏔"},
        ],
    },
    {
        "id": "first_date",
        "prompt": "Ideal first date?",
        "options": [
            {"value": "coffee", "label": "Coffee", "emoji": "☕"},
            {"value": "movie", "label": "Movie", "emoji": "🎬"},
        ],
    },
    {
        "id": "comfort_food",
        "prompt": "Comfort food?",
        "options": [
            {"value": "pizza", "label": "Pizza", "emoji": "🍕"},
            {"value": "momos", "label": "Momos", "emoji": "🍜"},
        ],
    },
    {
        "id": "music",
        "prompt": "Aux cord vibe?",
        "options": [
            {"value": "lofi", "label": "Lo-fi", "emoji": "🎧"},
            {"value": "party", "label": "Party", "emoji": "🕺"},
        ],
    },
    {
        "id": "travel",
        "prompt": "Travel style?",
        "options": [
            {"value": "backpacking", "label": "Backpacking", "emoji": "🎒"},
            {"value": "luxury", "label": "Luxury stay", "emoji": "🏨"},
        ],
    },
    {
        "id": "texting",
        "prompt": "Texting style?",
        "options": [
            {"value": "all_day", "label": "All day", "emoji": "💬"},
            {"value": "reply_later", "label": "Reply later", "emoji": "📵"},
        ],
    },
    {
        "id": "sleep",
        "prompt": "Night owl or early bird?",
        "options": [
            {"value": "night_owl", "label": "Night owl", "emoji": "🌙"},
            {"value": "early_bird", "label": "Early bird", "emoji": "🌅"},
        ],
    },
    {
        "id": "pets",
        "prompt": "Pets?",
        "options": [
            {"value": "dog", "label": "Dog person", "emoji": "🐶"},
            {"value": "cat", "label": "Cat person", "emoji": "🐱"},
        ],
    },
    {
        "id": "weekend_plan",
        "prompt": "Weekend plan?",
        "options": [
            {"value": "home", "label": "Chill at home", "emoji": "🏠"},
            {"value": "out", "label": "Go out", "emoji": "🎉"},
        ],
    },
    {
        "id": "weather",
        "prompt": "Favorite weather?",
        "options": [
            {"value": "sunny", "label": "Sunny", "emoji": "☀️"},
            {"value": "rainy", "label": "Rainy", "emoji": "🌧"},
        ],
    },
    {
        "id": "movie_night",
        "prompt": "Movie night?",
        "options": [
            {"value": "comedy", "label": "Comedy", "emoji": "🍿"},
            {"value": "thriller", "label": "Thriller", "emoji": "😱"},
        ],
    },
    {
        "id": "superpower",
        "prompt": "Superpower?",
        "options": [
            {"value": "fly", "label": "Fly", "emoji": "🦸"},
            {"value": "read_minds", "label": "Read minds", "emoji": "🧠"},
        ],
    },
    {
        "id": "chai_coffee",
        "prompt": "Chai or coffee?",
        "options": [
            {"value": "coffee", "label": "Coffee", "emoji": "☕"},
            {"value": "chai", "label": "Chai", "emoji": "🫖"},
        ],
    },
    {
        "id": "social",
        "prompt": "Big group or one-on-one?",
        "options": [
            {"value": "group", "label": "Big group", "emoji": "🎊"},
            {"value": "one_on_one", "label": "One-on-one", "emoji": "🫂"},
        ],
    },
]

# ---------- Emoji Battle ----------
# Each question offers six emoji; the stored answer is the emoji itself.
EMOJI_BATTLE: list[dict[str, Any]] = [
    {"id": "mood", "prompt": "What's your mood today?", "options": ["😂", "😍", "🔥", "🥺", "😎", "🤔"]},
    {"id": "first_date_vibe", "prompt": "First-date vibe?", "options": ["😇", "😏", "🤩", "😬", "🥰", "😴"]},
    {"id": "love_language", "prompt": "Your love language?", "options": ["🫂", "🎁", "💬", "⏰", "🍳", "✨"]},
    {"id": "text_reaction", "prompt": "Your reaction when a text arrives?", "options": ["🙈", "😍", "😐", "🤨", "😂", "🔥"]},
    {"id": "crush_reply", "prompt": "Your crush replied — how do you feel?", "options": ["🥳", "😳", "🤭", "🏃", "💃", "🧘"]},
    {"id": "sunday", "prompt": "Ideal Sunday?", "options": ["🛌", "🍳", "🎮", "🌳", "🛍", "🎬"]},
    {"id": "after_fight", "prompt": "After a fight?", "options": ["🤗", "🍫", "💬", "🚶", "😤", "🎁"]},
    {"id": "at_party", "prompt": "You at a party?", "options": ["🕺", "📸", "🍕", "🧍", "🎤", "😎"]},
    {"id": "rainy_day", "prompt": "Rainy day vibe?", "options": ["☔", "🫖", "🎧", "📚", "😴", "🍜"]},
    {"id": "compliment", "prompt": "You get a compliment?", "options": ["😊", "😳", "😎", "🤭", "🥹", "💃"]},
    {"id": "late_night", "prompt": "Late night talk?", "options": ["🌙", "💬", "😂", "🫂", "🎧", "🥺"]},
    {"id": "vacation", "prompt": "Vacation mode?", "options": ["🏖", "🏔", "🛫", "🏕", "🏙", "🎢"]},
]

_BANKS: dict[str, list[dict[str, Any]]] = {
    "this_or_that": THIS_OR_THAT,
    "emoji_battle": EMOJI_BATTLE,
}


def is_supported_game_type(game_type: str) -> bool:
    return game_type in _BANKS


def select_question_ids(game_type: str, count: int = QUESTIONS_PER_GAME) -> list[str]:
    bank = _BANKS.get(game_type)
    if not bank:
        raise ValueError("Unsupported game type")
    sample_size = min(count, len(bank))
    return [question["id"] for question in random.sample(bank, sample_size)]


def questions_for(game_type: str, question_ids: list[str]) -> list[dict[str, Any]]:
    bank = {question["id"]: question for question in _BANKS.get(game_type, [])}
    return [bank[question_id] for question_id in question_ids if question_id in bank]


def serialize_question(game_type: str, question: dict[str, Any]) -> dict[str, Any]:
    if game_type == "this_or_that":
        options = [
            {
                "value": option["value"],
                "label": option["label"],
                "emoji": option["emoji"],
            }
            for option in question["options"]
        ]
    else:
        options = [
            {"value": emoji, "label": emoji, "emoji": emoji}
            for emoji in question["options"]
        ]
    return {
        "id": question["id"],
        "prompt": question["prompt"],
        "options": options,
    }


def option_label(game_type: str, question_id: str, answer: str) -> str:
    question = next(
        (item for item in _BANKS.get(game_type, []) if item["id"] == question_id),
        None,
    )
    if not question:
        return answer
    if game_type == "this_or_that":
        option = next(
            (item for item in question["options"] if item["value"] == answer),
            None,
        )
        if not option:
            return answer
        return f"{option['emoji']} {option['label']}"
    return answer


def is_valid_answer(game_type: str, question_id: str, answer: str) -> bool:
    question = next(
        (item for item in _BANKS.get(game_type, []) if item["id"] == question_id),
        None,
    )
    if not question:
        return False
    if game_type == "this_or_that":
        return any(option["value"] == answer for option in question["options"])
    return answer in question["options"]


def compute_score(
    game_type: str,
    question_ids: list[str],
    answers_by_user: dict[int, dict[str, str]],
) -> tuple[int, int, int]:
    """Return (same_count, total, percent) for two players."""
    player_ids = list(answers_by_user.keys())
    if len(player_ids) < 2:
        return 0, len(question_ids), 0
    first_answers = answers_by_user[player_ids[0]]
    other_answers = answers_by_user[player_ids[1]]
    same = 0
    for question_id in question_ids:
        first_answer = first_answers.get(question_id)
        other_answer = other_answers.get(question_id)
        if first_answer is not None and first_answer == other_answer:
            same += 1
    total = len(question_ids) or 1
    return same, len(question_ids), round((same / total) * 100)


def build_icebreakers(
    game_type: str,
    question_ids: list[str],
    my_answers: dict[str, str],
    partner_answers: dict[str, str],
) -> list[str]:
    """Ready-to-send openers so the result screen never requires typing."""
    ideas: list[str] = []
    for question_id in question_ids:
        mine = my_answers.get(question_id)
        theirs = partner_answers.get(question_id)
        if mine is None or mine != theirs:
            continue
        if game_type == "this_or_that":
            label = option_label(game_type, question_id, mine)
            ideas.append(f"You're a {label} person too 😄")
        else:
            ideas.append(f"Same emoji energy {mine} 😄")
        if len(ideas) >= 3:
            break
    if not ideas:
        ideas.append("We have completely different taste 😅 challenge accepted?")
    return ideas
