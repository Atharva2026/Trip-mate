"""Photos and notable places from Wikidata and Wikimedia Commons.

Every photo used is a Commons file under a free licence; callers must show the
file page as the credit. Requests are spaced out and identify the client with
the shared generic User-Agent, never anything about the user.
"""

from __future__ import annotations

import logging
import threading
import time
from urllib.parse import quote

import requests

from services.core.http import USER_AGENT

logger = logging.getLogger("tripmate.wikimedia")

WDQS = "https://query.wikidata.org/sparql"
COMMONS = "https://commons.wikimedia.org/w/api.php"
MIN_GAP_S = 0.35  # between any two calls to the Wikimedia APIs

_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT
_lock = threading.Lock()
_last = 0.0


def _get(url: str, params: dict, timeout: float = 25.0, accept: str = "application/json") -> dict | None:
    global _last
    for attempt in range(2):
        with _lock:
            wait = _last + MIN_GAP_S - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            _last = time.monotonic()
        try:
            r = _session.get(url, params=params, headers={"Accept": accept}, timeout=timeout)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(1.5 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            logger.info("wikimedia call failed (%s): %s", url, e)
            time.sleep(0.8)
    return None


def thumb_url(file: str, width: int = 800) -> str:
    return f"https://commons.wikimedia.org/wiki/Special:FilePath/{quote(file.replace(' ', '_'))}?width={width}"


def file_page(file: str) -> str:
    return f"https://commons.wikimedia.org/wiki/File:{quote(file.replace(' ', '_'))}"


_SPARQL = """
SELECT ?item ?itemLabel ?itemDescription ?img ?coord ?links ?article
       (GROUP_CONCAT(DISTINCT ?typeLabel; separator="|") AS ?types) WHERE {
  SERVICE wikibase:around { ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:center "Point(%(lon).5f %(lat).5f)"^^geo:wktLiteral .
    bd:serviceParam wikibase:radius "%(km).1f" . }
  ?item wikibase:sitelinks ?links .
  OPTIONAL { ?item wdt:P18 ?img . }
  OPTIONAL { ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . }
  OPTIONAL { ?item wdt:P31 ?type . ?type rdfs:label ?typeLabel FILTER(lang(?typeLabel) = "en") }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
} GROUP BY ?item ?itemLabel ?itemDescription ?img ?coord ?links ?article
ORDER BY DESC(?links) LIMIT %(limit)d
"""


def _file_from_url(url: str | None) -> str | None:
    # P18 values come back as http://commons.wikimedia.org/wiki/Special:FilePath/Name.jpg
    if not url:
        return None
    from urllib.parse import unquote

    return unquote(url.rsplit("/", 1)[-1]).replace("_", " ")


def notable_near(lat: float, lon: float, km: float = 20.0, limit: int = 120) -> list[dict] | None:
    """Wikidata items with coordinates near a point, most linked first. None if the call failed."""
    data = _get(WDQS, {"query": _SPARQL % {"lat": lat, "lon": lon, "km": km, "limit": limit}, "format": "json"},
                accept="application/sparql-results+json")
    if data is None:
        return None
    out = []
    for b in (data or {}).get("results", {}).get("bindings", []):
        try:
            pt = b["coord"]["value"].removeprefix("Point(").rstrip(")").split()
            out.append({
                "qid": b["item"]["value"].rsplit("/", 1)[-1],
                "name": b["itemLabel"]["value"],
                "description": b.get("itemDescription", {}).get("value"),
                "lon": float(pt[0]), "lat": float(pt[1]),
                "file": _file_from_url(b.get("img", {}).get("value")),
                "links": int(b["links"]["value"]),
                "wikipedia": b.get("article", {}).get("value"),
                "types": [t for t in b.get("types", {}).get("value", "").split("|") if t],
            })
        except (KeyError, ValueError, IndexError):
            continue
    return out


def commons_near(lat: float, lon: float, radius_m: int = 700, limit: int = 40) -> list[dict] | None:
    """Geotagged Commons files near a point, nearest first. None if the call failed."""
    data = _get(COMMONS, {"action": "query", "format": "json", "formatversion": 2, "list": "geosearch",
                          "gscoord": f"{lat}|{lon}", "gsradius": radius_m, "gslimit": limit, "gsnamespace": 6})
    if data is None:
        return None
    return [{"file": g["title"].removeprefix("File:"), "lat": g["lat"], "lon": g["lon"], "dist": g.get("dist", 0)}
            for g in (data or {}).get("query", {}).get("geosearch", [])]


VOYAGE = "https://en.wikivoyage.org/w/api.php"
LISTING_TYPES = {"see", "do", "go", "listing"}


def _split_top(body: str) -> list[str]:
    """Split template parameters on | that are not inside [[...]] or {{...}}."""
    out, depth, cur, i = [], 0, [], 0
    while i < len(body):
        two = body[i:i + 2]
        if two in ("[[", "{{"):
            depth += 1
            cur.append(two)
            i += 2
            continue
        if two in ("]]", "}}"):
            depth = max(0, depth - 1)
            cur.append(two)
            i += 2
            continue
        if body[i] == "|" and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(body[i])
        i += 1
    out.append("".join(cur))
    return out


def clean_wikitext(s: str) -> str:
    import re

    s = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s*([^\]]*)\]", r"\1", s)
    s = re.sub(r"'{2,}", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", s).strip()


def voyage_listings(title: str) -> list[dict] | None:
    """See/do listings with coordinates from the destination's Wikivoyage page. None if the call failed."""
    data = _get(VOYAGE, {"action": "parse", "page": title, "prop": "wikitext", "format": "json", "formatversion": 2,
                         "redirects": 1})
    if data is None:
        return None
    if "error" in data:
        return []
    wt = data.get("parse", {}).get("wikitext", "")
    out = []
    i = 0
    while True:
        j = wt.find("{{", i)
        if j < 0:
            break
        # find the matching close
        depth, k = 0, j
        while k < len(wt):
            if wt.startswith("{{", k):
                depth += 1
                k += 2
            elif wt.startswith("}}", k):
                depth -= 1
                k += 2
                if depth == 0:
                    break
            else:
                k += 1
        inner = wt[j + 2:k - 2]
        i = j + 2
        parts = _split_top(inner)
        kind = parts[0].strip().lower()
        if kind not in LISTING_TYPES:
            continue
        i = k
        f = {}
        for p in parts[1:]:
            if "=" in p:
                a, b = p.split("=", 1)
                f[a.strip().lower()] = b.strip()
        if kind == "listing":
            kind = f.get("type", "").lower()
            if kind not in ("see", "do"):
                continue
        try:
            lat, lon = float(f.get("lat", "")), float(f.get("long", "") or f.get("lon", ""))
        except ValueError:
            continue
        name = clean_wikitext(f.get("name", ""))
        if not name:
            continue
        out.append({"name": name, "lat": lat, "lon": lon, "type": kind, "content": clean_wikitext(f.get("content", "")),
                    "image": (f.get("image") or "").removeprefix("File:") or None, "wikidata": f.get("wikidata") or None,
                    "url": f"https://en.wikivoyage.org/wiki/{quote(data['parse'].get('title', title).replace(' ', '_'))}"})
    return out
