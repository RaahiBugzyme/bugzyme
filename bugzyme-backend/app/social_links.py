"""User-supplied social links; never fetched or treated as identity evidence."""
import re
from urllib.parse import urlsplit, urlunsplit, parse_qs

HOSTS = {
    "linkedin": {"linkedin.com", "www.linkedin.com"},
    "facebook": {"facebook.com", "www.facebook.com", "m.facebook.com"},
    "instagram": {"instagram.com", "www.instagram.com"},
    "threads": {"threads.net", "www.threads.net", "threads.com", "www.threads.com"},
}


def validate(platform, url, visibility):
    if platform not in HOSTS or visibility not in {"private", "public", "connections"}:
        raise ValueError("Choose a supported social platform and visibility")
    url = url.strip()
    if not url:
        return {"platform": platform, "url": "", "visibility": visibility}
    if len(url) > 500 or any(ord(c) < 33 for c in url) or "\\" in url:
        raise ValueError("Enter a valid HTTPS social profile link (up to 500 characters)")
    try:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in HOSTS[platform] or parts.username or parts.password or parts.port:
            raise ValueError()
    except ValueError:
        raise ValueError("Use an HTTPS profile link from the selected platform") from None
    path = parts.path.rstrip("/")
    if platform == "linkedin":
        valid = bool(re.fullmatch(r"/(in|pub)/[A-Za-z0-9_%./-]+", path))
    elif platform == "facebook":
        valid = bool(re.fullmatch(r"/[A-Za-z0-9.]+", path)) and path.lower() not in {"/login", "/logout", "/share", "/sharer.php", "/dialog", "/oauth", "/settings", "/recover", "/help", "/profile.php"}
        if path == "/profile.php":
            valid = bool(re.fullmatch(r"[0-9]+", parse_qs(parts.query).get("id", [""])[0]))
    else:
        valid = bool(re.fullmatch(r"/@?[A-Za-z0-9_.]+", path)) and path.lower() not in {"/accounts", "/login", "/explore", "/direct", "/privacy", "/about"}
    if not valid:
        raise ValueError("Enter your personal profile link, rather than a homepage or login link")
    query = "id=" + parse_qs(parts.query)["id"][0] if platform == "facebook" and path == "/profile.php" else ""
    return {"platform": platform, "url": urlunsplit(("https", parts.hostname, path, query, "")), "visibility": visibility}
