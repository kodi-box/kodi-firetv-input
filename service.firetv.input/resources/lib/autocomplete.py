"""Fast, zero-dependency autocomplete suggestions fetcher (Google Suggest, similar to plugin.program.autocompletion)."""

import json
import urllib.parse
import urllib.request


def fetch_suggestions(query: str, limit: int = 5, timeout: float = 2.0) -> list:
    """Return up to `limit` autocomplete suggestion strings for `query`."""
    q = (query or "").strip()
    if len(q) < 2:
        return []

    encoded = urllib.parse.quote(q)
    url = f"https://suggestqueries.google.com/complete/search?client=firefox&hl=en&q={encoded}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Kodi FireTV Input)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        data = json.loads(raw)
        if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
            results = []
            seen = set()
            for item in data[1]:
                s = str(item).strip()
                key = s.lower()
                if s and key not in seen:
                    seen.add(key)
                    results.append(s)
                if len(results) >= limit:
                    break
            return results
    except Exception:
        return []
    return []
