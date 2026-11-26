"""URL checks for links that come from outside sources (news feeds, admins)."""
from urllib.parse import urlsplit


def safe_http_url(value, fallback: str = "") -> str:
    """Return the URL only if it is an absolute http(s) link, else `fallback`.

    Feed and admin links are shown as <a href> to users and in admin emails;
    a "javascript:" or "data:" link there would run code when clicked."""
    url = " ".join(str(value or "").split())
    try:
        parts = urlsplit(url)
    except ValueError:
        return fallback
    if parts.scheme.lower() in ("http", "https") and parts.netloc:
        return url
    return fallback
