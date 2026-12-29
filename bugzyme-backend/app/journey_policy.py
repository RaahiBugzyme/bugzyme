"""Product validation and explicit discovery constraints; no ML model is loaded."""
import csv
import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path

CATALOG = json.loads((Path(__file__).resolve().parent / "resources/journey-catalog.json").read_text(encoding="utf-8"))
PURPOSES = {p["id"] for p in CATALOG["purposes"]}
ROMANTIC = {"dating", "long_term", "marriage"}
SOCIAL = {"friendship", "friendship_online"}
FRIENDSHIP_ALIASES = {"companionship", "conversation", "learning"}
TRAVEL_ALIASES = {"partner_in_crime", "activities"}
RETIRED_PURPOSES = FRIENDSHIP_ALIASES | TRAVEL_ALIASES | {"business"}
PROFESSIONAL_FIELDS = {"skills_offered", "skills_needed", "industries", "business_goals"}
PREMIUM = set(CATALOG["premium"])
SENSITIVE = {"religion", "ethnicity"}
OPTIONS = CATALOG["options"]
STEPS = CATALOG["steps"]
CAREER_FIELDS = {"profession", "education", "work", "company", "institute"}
CONSENT_VERSION = "journey-privacy-1"
PRIVACY = {"share_profession", "share_education", "share_work", "share_company", "share_institute", "share_interests", "share_distance", "share_city", "share_pronouns", "share_languages", "share_availability", "personalization", "training", "reminders", "religion_matching", "ethnicity_matching", "friendship_fallback", "friendship_discovery"}


def age(dob, today=None):
    if not isinstance(dob, date):
        dob = date.fromisoformat(dob)
    today = today or date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def choices(field, values):
    if not isinstance(values, list) or len(values) > 20 or any(type(v) is not str for v in values):
        raise ValueError("Choose up to 20 options for " + field.replace("_", " "))
    if len(set(values)) != len(values) or set(values) - set(OPTIONS[field]):
        raise ValueError("Choose available options for " + field.replace("_", " "))
    return values


def purposes(data):
    return [p for p in data.get("purposes", {}).get("selected", []) if p in PURPOSES]


def canonical_purpose(value):
    return "friendship" if value in FRIENDSHIP_ALIASES else "travel" if value in TRAVEL_ALIASES else value


def visible_steps(data):
    return [s for s in STEPS if s != "boundaries" or set(purposes(data)) & ROMANTIC]


def relevant_lifestyle(selected):
    fields = {"values", "lifestyle", "profession", "education", "work", "company", "institute"}
    if set(selected) & ROMANTIC:
        fields |= {"smoking", "drinking", "marital_status"}
    if set(selected) & {"long_term", "marriage"}:
        fields |= {"family_goals", "children", "diet", "pets", "profession", "education", "religion", "ethnicity", "height", "body_type"}
    if "friendship_online" in selected:
        fields |= {"skills"}
    if "travel" in selected:
        fields |= {"travel_interests", "travel_style", "travel_budget"}
    return fields


def catalog_for(purpose, premium=False):
    fields = list(dict.fromkeys(["age", "languages", "interests", *CATALOG["catalog"][purpose], "profession", "education", "country", "region", "city"]))
    return [{"field": key, "premium": key in PREMIUM, "enabled": (premium or key not in PREMIUM) and key not in SENSITIVE,
             "reason": "Sensitive matching is not released" if key in SENSITIVE else "Premium billing is not available" if key in PREMIUM and not premium else None,
             "modes": ["preferred", "required"] if key in {"age", "height"} else ["preferred", "required", "exclude"]} for key in fields]


def discovery(value):
    if not isinstance(value, dict) or set(value) - {"mode", "radius_km", "verified_only", "active_within_days"}:
        raise ValueError("Invalid discovery settings")
    result = {"mode": value.get("mode", "global"), "verified_only": value.get("verified_only", False)}
    if result["mode"] not in {"global", "radius"} or type(result["verified_only"]) is not bool:
        raise ValueError("Choose Worldwide or a radius")
    if result["mode"] == "radius":
        radius = value.get("radius_km")
        if type(radius) not in {int, float} or not math.isfinite(radius) or not 1 <= radius <= 20016:
            raise ValueError("Radius must be between 1 and 20,016 km")
        result["radius_km"] = radius
    within = value.get("active_within_days")
    if within is not None:
        if type(within) is not int or not 1 <= within <= 30:
            raise ValueError("Activity recency must be between 1 and 30 days")
        result["active_within_days"] = within
    return result


def criteria(value, allowed, premium, query=False):
    if not isinstance(value, dict) or len(value) > 30 or set(value) - set(allowed):
        raise ValueError("A filter is not available for this purpose")
    result = {}
    for key, rule in value.items():
        if key in SENSITIVE:
            raise ValueError("Sensitive matching is not released; these fields stay private")
        if key in PREMIUM and not premium:
            raise ValueError("This advanced filter requires an active server-verified entitlement")
        if not isinstance(rule, dict) or set(rule) - {"mode", "values", "min", "max"}:
            raise ValueError("Invalid filter rule")
        mode = rule.get("mode")
        if mode not in ({"required", "exclude"} if query else {"preferred", "required", "exclude"}):
            raise ValueError("Choose a valid filter mode")
        if key in {"age", "height"}:
            if mode == "exclude" or "values" in rule:
                raise ValueError("Ranges support Preferred or Required only")
            lower, upper = (18, 120) if key == "age" else (100, 250)
            lo, hi = rule.get("min", lower), rule.get("max", upper)
            if any(type(v) not in {int, float} or not math.isfinite(v) for v in (lo, hi)) or not lower <= lo <= hi <= upper:
                raise ValueError(f"{key.title()} range must be within {lower}–{upper}, with minimum no greater than maximum")
            result[key] = {"mode": mode, "min": lo, "max": hi}
        else:
            values = rule.get("values")
            if any(k in rule for k in ("min", "max")) or not isinstance(values, list) or not 1 <= len(values) <= 20:
                raise ValueError("Select at least one filter value")
            if key in OPTIONS:
                choices(key, values)
            elif any(not isinstance(v, str) or not 1 <= len(v.strip()) <= 100 for v in values):
                raise ValueError("Invalid filter values")
            result[key] = {"mode": mode, "values": list(dict.fromkeys(values))}
    return result


def preferences(value, selected, premium=False, old=None):
    if not isinstance(value, dict) or set(value) - {"criteria", "discovery", "by_intent"}:
        raise ValueError("Invalid preference payload")
    result = {"criteria": criteria(value.get("criteria", {}), {"age", "languages"}, premium), "discovery": discovery(value.get("discovery", {})), "by_intent": {}}
    scopes = value.get("by_intent", {})
    if not isinstance(scopes, dict) or set(scopes) - set(selected):
        raise ValueError("Preferences may only be saved for your selected purposes")
    for scope, spec in scopes.items():
        if not isinstance(spec, dict) or set(spec) - {"criteria", "discovery"}:
            raise ValueError("Invalid purpose settings")
        allowed = [c["field"] for c in catalog_for(scope, premium)]
        result["by_intent"][scope] = {"criteria": criteria(spec.get("criteria", {}), allowed, premium)}
        if "discovery" in spec:
            result["by_intent"][scope]["discovery"] = discovery(spec["discovery"])
    if not premium and old:
        for scope, spec in old.get("by_intent", {}).items():
            if scope in selected:
                dormant = {key: rule for key, rule in spec.get("criteria", {}).items() if key in PREMIUM}
                if dormant:
                    result["by_intent"].setdefault(scope, {"criteria": {}})["criteria"].update(dormant)
    return result


def validate_section(section, value, data, premium=False, complete=False):
    if not isinstance(value, dict):
        raise ValueError("Expected an object")
    allowed = {
        "welcome": {"theme"}, "education_work": CAREER_FIELDS, "identity": {"display_name", "date_of_birth", "gender", "gender_description", "pronouns"},
        "photos": set(), "introduction": {"bio", "languages", "prompt"}, "purposes": {"selected", "exploring_confirmed"},
        "boundaries": {"romantic_genders", "allow_related_romance"},
        "interests": {"interests", "activities", "suggestion"}, "personality": {"personality", "humor"},
        "communication": {"communication", "availability", "timezone"},
        "lifestyle": relevant_lifestyle(purposes(data)), "preferences": {"criteria", "discovery", "by_intent"},
        "location": {"city_id", "public_city", "share_distance"}, "privacy": PRIVACY | {"discoverable"}, "review": {"confirmed"},
    }[section]
    if set(value) - allowed:
        raise ValueError("Unsupported fields for this screen")
    if section == "preferences":
        return preferences(value, purposes(data), premium, data.get("preferences"))
    result = dict(value)
    for key, item in value.items():
        if key in OPTIONS:
            if key == "gender":
                if not isinstance(item, str):
                    raise ValueError("Choose one gender option")
                result[key] = choices(key, [item])[0]
            else:
                result[key] = choices(key, item)
        elif key in {"allow_related_romance", "exploring_confirmed", "confirmed", "discoverable", *PRIVACY}:
            if type(item) is not bool:
                raise ValueError("Invalid privacy or consent choice")
        elif isinstance(item, str):
            limits = {"display_name": 50, "bio": 300, "prompt": 300, "suggestion": 100, "pronouns": 40, "gender_description": 60, "timezone": 80, "profession": 100, "education": 100, "work": 100, "company": 100, "institute": 100}
            if len(item) > limits.get(key, 100):
                raise ValueError(f"{key.replace('_', ' ').title()} is too long")
            result[key] = item.strip()
        elif key not in {"selected", "height"}:
            raise ValueError("Invalid field type")
    if section == "communication" and result.get("timezone"):
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(result["timezone"])
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Choose an IANA timezone, such as Asia/Kolkata") from None
    if section == "welcome" and value.get("theme") not in {"genz", "zillenial", "millennial"}:
        raise ValueError("Choose a generation theme")
    if section == "identity":
        if complete and not 2 <= len(result.get("display_name", "")) <= 50:
            raise ValueError("Display name must be 2–50 characters")
        if result.get("date_of_birth"):
            try:
                dob = date.fromisoformat(result["date_of_birth"])
                if dob < date(1970, 1, 1) or age(dob) < 18:
                    raise ValueError()
            except (ValueError, TypeError):
                raise ValueError("Enter an adult date of birth, starting from 1970") from None
        if complete and (not result.get("date_of_birth") or not result.get("gender")):
            raise ValueError("Date of birth and a gender choice are required")
    if section == "purposes":
        selected = value.get("selected", [])
        if not isinstance(selected, list) or len(selected) > 1 or any(type(item) is not str for item in selected) or len(set(selected)) != len(selected) or set(selected) - PURPOSES:
            raise ValueError("Choose only one connection purpose")
        if complete and not selected:
            if value.get("exploring_confirmed") is not True:
                raise ValueError("Choose one connection purpose or confirm Exploring")
            result["selected"] = ["exploring"]
    if section == "boundaries" and complete and set(purposes(data)) & ROMANTIC and not value.get("romantic_genders"):
        raise ValueError("Choose who you are open to meeting romantically")
    if section == "privacy":
        if value.get("training") or value.get("religion_matching") or value.get("ethnicity_matching"):
            raise ValueError("Training and sensitive matching are not released; these controls remain off")
    if section == "lifestyle" and "height" in value:
        if type(value["height"]) not in {int, float} or not 100 <= value["height"] <= 250:
            raise ValueError("Height must be between 100 and 250 cm")
    if section == "review" and complete and value.get("confirmed") is not True:
        raise ValueError("Confirm your profile review")
    return result


def routes(first, second, context):
    aa, bb = set(purposes(first)), set(purposes(second))
    if context not in aa:
        return None
    if context in ROMANTIC:
        a_genders = set(first.get("boundaries", {}).get("romantic_genders", []))
        b_genders = set(second.get("boundaries", {}).get("romantic_genders", []))
        accepts = ("everyone" in a_genders or second.get("identity", {}).get("gender") in a_genders) and ("everyone" in b_genders or first.get("identity", {}).get("gender") in b_genders)
        if not accepts:
            return None
        related = first.get("boundaries", {}).get("allow_related_romance") is True and second.get("boundaries", {}).get("allow_related_romance") is True
        return (1, context) if context in bb or related and bb & ROMANTIC else None
    if context in bb:
        return (1, context)
    privacy_a, privacy_b = first.get("privacy", {}), second.get("privacy", {})
    if context in SOCIAL | {"exploring"} and privacy_a.get("friendship_fallback") and privacy_b.get("friendship_discovery"):
        return (2, "friendship")
    return None


def attributes(data):
    result = {}
    for section in ("identity", "introduction", "interests", "personality", "communication", "lifestyle"):
        result.update(data.get(section, {}))
    result["age"] = age(result["date_of_birth"]) if result.get("date_of_birth") else None
    return result


def rule_matches(rule, value):
    if value is None or value == [] or value == "":
        return None
    if "min" in rule:
        return rule["min"] <= value <= rule["max"] if type(value) in {int, float} else None
    actual = value if isinstance(value, list) else [value]
    return bool({str(v).casefold() for v in actual} & {str(v).casefold() for v in rule["values"]})


def hard_criteria(criteria_value, values, premium):
    for key, rule in criteria_value.items():
        if rule["mode"] == "preferred" or key in PREMIUM and not premium or key in SENSITIVE:
            continue
        matched = rule_matches(rule, values.get(key))
        if matched is None or rule["mode"] == "required" and not matched or rule["mode"] == "exclude" and matched:
            return False
    return True


def distance(first, second):
    if not first or not second:
        return None
    lat1, lon1, lat2, lon2 = map(math.radians, (first["latitude"], first["longitude"], second["latitude"], second["longitude"]))
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(min(1, max(0, a))))


def city_catalog():
    path = Path(__file__).parent / "services/dating_ml_model/data/gazetteer_seed.csv"
    with path.open(encoding="utf-8") as handle:
        return [{"id": str(i), "label": f'{row["city"]}, {row["country"]}', **row, "latitude": float(row["latitude"]), "longitude": float(row["longitude"])} for i, row in enumerate(csv.DictReader(handle), 1)]


CITIES = {c["id"]: c for c in city_catalog()}


def city(data):
    return CITIES.get(data.get("location", {}).get("city_id", ""))


def saved_constraints(owner, other, owner_premium, other_state, other_photo_verified, context, now):
    prefs = owner.get("preferences", {})
    target = attributes(other)
    location = city(other)
    if location:
        target.update({key: location[key] for key in ("country", "region", "city")})
    if not hard_criteria(prefs.get("criteria", {}), target, owner_premium):
        return False
    spec = prefs.get("by_intent", {}).get(context, {})
    if not hard_criteria(spec.get("criteria", {}), target, owner_premium):
        return False
    common, scoped = prefs.get("discovery", {"mode": "global"}), spec.get("discovery", {})
    if common.get("verified_only") and not other_photo_verified or scoped.get("verified_only") and not other_photo_verified:
        return False
    recency = min(common.get("active_within_days", 30), scoped.get("active_within_days", 30))
    if not other_state.last_active_at or not timedelta(0) <= now - other_state.last_active_at < timedelta(days=recency):
        return False
    geography = scoped if scoped else common
    if geography.get("mode") == "radius":
        km = distance(city(owner), city(other))
        if km is None or km > geography.get("radius_km", 25):
            return False
    return True
