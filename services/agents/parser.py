"""Parser agent: free text (ChatGPT output, a PDF, a WhatsApp message) -> Plan.

Two paths produce the same intermediate "draft" dict:
  * the LLM path (structured JSON), used when GROQ_API_KEY is set;
  * a deterministic heuristic path (regexes over day headers and timed lines),
    used without an LLM and as the fallback when the LLM output is unusable.

Every stop keeps ``source_ref``: the sentence it came from, so the UI can show
where each claim in the plan was read.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
from typing import Any

from services.engine.models import Day, Evidence, Leg, Place, Plan, Stop, StopFlags
from services.tools import curated

from . import llm

logger = logging.getLogger("tripmate.parser")

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}

DAY_RE = re.compile(r"^\s*(?:#+\s*)?(?:\*\*)?\s*day\s*(\d+)\b\s*[:\-–—.)]?\s*(.*)$", re.I)
TIME_LINE_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(?:\*\*)?\s*(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?\s*(?:\*\*)?\s*(?:[:\-–—]|\s)\s*(.+)$", re.I)
PART_LINE_RE = re.compile(r"^\s*(?:[-*•]\s*)?(?:\*\*)?(early morning|morning|late morning|noon|afternoon|late afternoon|evening|sunset|night)(?:\*\*)?\s*[:\-–—]\s*(.+)$", re.I)
BULLET_RE = re.compile(r"^\s*[-*•]\s+(.+)$")
STAY_RE = re.compile(r"^\s*(?:[-*•]\s*)?(?:\*\*)?(?:stay|accommodation|hotel|overnight)(?:\*\*)?\s*[:\-–—]\s*(.+)$", re.I)
MONEY_RE = re.compile(r"(?:₹|\brs\.?|\binr)\s?(\d[\d,]*(?:\.\d+)?)\s*(k\b)?", re.I)
LEG_RE = re.compile(
    r"(?:(?:an?\s+)?(\d+(?:\.\d+)?)\s*(?:-|\s)?(minutes?|mins?|hours?|hrs?|h)\s+)?(drive|ride|walk|trek|hike|bus ride|train ride|ferry|boat ride|auto ride|cab ride|taxi ride)\b(?:\s+by\s+(cab|taxi|auto|car|bus|train|bike|scooter|ferry|boat))?",
    re.I)
BY_MODE_RE = re.compile(r"\bby\s+(cab|taxi|auto|car|bus|train|bike|scooter|ferry|boat)\b", re.I)
DUR_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|\s)?(hours?|hrs?|h)\b(?:\s*(?:and\s*)?(\d+)\s*(minutes?|mins?))?|(\d+)\s*(minutes?|mins?)\b", re.I)
SUN_PREFIX = re.compile(r"^(?:watch|catch|see)?\s*(?:the\s+)?(?:sunset|sunrise)\s+(?:at|from|over)\s+", re.I)
PART_TIME = {"early morning": "06:30", "morning": "09:00", "late morning": "11:00", "noon": "12:30", "afternoon": "14:30",
             "late afternoon": "16:00", "evening": "18:00", "sunset": "17:30", "night": "20:00"}

CATEGORY_WORDS = [
    # Held at a set time: a reorder must never move these.
    ("event", r"\b(aarti|arti|ceremony|light and sound|sound and light|show|concert|performance|parade|match)\b"),
    ("meal", r"\b(breakfast|lunch|dinner|brunch|snacks?|meal|eat|dine|cafe|café|restaurant|dhaba|food)\b"),
    ("transit", r"\b(bus stand|bus station|railway station|station|junction|airport|isbt|depart|departure|arrive|arrival|check[- ]?out)\b"),
    ("temple", r"\b(temple|mandir|church|mosque|gurudwara|ashram|basilica|cathedral)\b"),
    ("fort", r"\b(fort|palace|castle)\b"),
    ("museum", r"\b(museum|gallery)\b"),
    ("beach", r"\b(beach)\b"),
    ("trek", r"\b(trek|hike|trail)\b"),
    ("viewpoint", r"\b(viewpoint|view point|sunset point|sunrise point|lookout)\b"),
    ("market", r"\b(market|bazaar|shopping)\b"),
    ("activity", r"\b(rafting|paragliding|kayaking|scuba|snorkell?ing|zipline|safari|boating|cruise)\b"),
]
DEFAULT_DURATION = {"meal": 60, "transit": 30, "temple": 60, "fort": 90, "museum": 90, "beach": 90, "trek": 120,
                    "viewpoint": 45, "market": 60, "activity": 120, "event": 60, "sight": 75}
LEAD_VERBS = re.compile(
    r"^(?:then\s+)?(?:arrive (?:at|in)|reach|visit(?: the)?|explore(?: the)?|relax at|walk (?:over|down|up|back|across)?(?: [a-z ]+?)? to|head to|go to|drive to|"
    r"take a (?:walk|stroll) (?:to|along|around)|check[- ]in (?:at|to)|watch the (?:sunset|sunrise) (?:at|from)|catch the (?:sunset|sunrise) (?:at|from)|"
    r"trek (?:from [a-z' ]+? )?to|hike (?:from [a-z' ]+? )?to|spend (?:the )?(?:morning|afternoon|evening) at|see(?: the)?|tour(?: the)?)\s+", re.I)


# ------------------------------------------------------------------ helpers


def _money(s: str) -> float | None:
    m = MONEY_RE.search(s)
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    return v * 1000 if m.group(2) else v


def _hhmm(h: int, m: int, ampm: str | None, prev: int | None) -> str | None:
    if h > 23 or m > 59:
        return None
    ap = (ampm or "").lower().replace(".", "")
    if ap == "pm" and h < 12:
        h += 12
    elif ap == "am" and h == 12:
        h = 0
    elif not ap and prev is not None and h * 60 + m < prev and h < 12:
        h += 12  # "2:00" after "11:30" is 2 pm
    return f"{h:02d}:{m:02d}"


def _duration(s: str) -> int | None:
    low = s.lower()
    if re.search(r"\b(?:for )?half an hour\b", low):
        return 30
    if re.search(r"\bfor an hour\b|\(an hour\)|\ban hour\b", low):
        return 60
    m = DUR_RE.search(s)
    if not m:
        return None
    if m.group(1):
        mins = float(m.group(1)) * 60 + (int(m.group(3)) if m.group(3) else 0)
    else:
        mins = int(m.group(5))
    return int(round(mins)) if 0 < mins <= 16 * 60 else None


def _category(s: str) -> str:
    low = s.lower()
    for cat, pat in CATEGORY_WORDS:
        if re.search(pat, low):
            return cat
    return "sight"


def _mode(word: str | None) -> str | None:
    if not word:
        return None
    w = word.lower()
    if w in ("walk", "trek", "hike"):
        return "walk"
    if "bus" in w:
        return "bus"
    if "train" in w:
        return "train"
    if w in ("ferry", "boat") or "ferry" in w or "boat" in w:
        return "ferry"
    if w in ("bike", "scooter"):
        return "bike"
    if w == "car":
        return "car"
    return "cab"


TRAIL_DUR = re.compile(r",?\s*(?:for\s+)?(?:about\s+)?(?:an hour|half an hour|\d+(?:\.\d+)?\s*(?:hours?|hrs?|h)(?:\s*(?:and\s*)?\d+\s*(?:minutes?|mins?))?|\d+\s*(?:minutes?|mins?))\s*$", re.I)


def _name(text: str, category: str) -> str:
    t = re.sub(r"\*\*|__", "", text).strip()
    t = re.split(r"\s*[(\[]|\s+[—–-]\s+|[.;!]\s|[.;!]$", t, maxsplit=1)[0].strip()
    t = TRAIL_DUR.sub("", t).strip()
    t = t.split(", ")[0]
    if category == "meal":
        m = re.search(r"\b(breakfast|brunch|lunch|dinner|snacks?)\b.*", t, re.I)
        if m:
            t = m.group(0)
    else:
        m = re.match(r"(?i)^(?:walk |trek |hike |drive |head |go )?(?:over|from|back|across|along|up|down)\b.*?\bto\s+(.+)$", t)
        if m:
            t = m.group(1)
        t = re.sub(r"(?i)\s+for the\b.*$", "", t)
    if category != "meal":
        t = LEAD_VERBS.sub("", t)
        t = re.split(r"\s+(?:and|to)\s+(?:spend|swim|relax|explore|check|watch|enjoy)\b", t, maxsplit=1)[0]
    t = re.sub(r"^(?:the|a|an)\s+", "", t, flags=re.I).strip(" .,:-")
    return (t[:1].upper() + t[1:])[:80] if t else "Stop"


def _date_from(text: str, year_hint: int | None) -> dt.date | None:
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?(?:,?\s+(\d{4}))?", text, re.I)
    m2 = None if m else re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", text, re.I)
    if m:
        d, mon, y = int(m.group(1)), MONTHS[m.group(2).lower()[:3]], m.group(3)
    elif m2:
        mon, d, y = MONTHS[m2.group(1).lower()[:3]], int(m2.group(2)), m2.group(3)
    else:
        m3 = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
        if not m3:
            return None
        return dt.date(int(m3.group(1)), int(m3.group(2)), int(m3.group(3)))
    year = int(y) if y else (year_hint or dt.date.today().year)
    try:
        out = dt.date(year, mon, d)
    except ValueError:
        return None
    if not y and not year_hint and out < dt.date.today() - dt.timedelta(days=30):
        out = out.replace(year=out.year + 1)
    return out


# --------------------------------------------------------- heuristic parser


def heuristic_draft(text: str) -> dict:
    lines = [l.rstrip() for l in text.replace("\r", "").split("\n")]
    nonempty = [l.strip() for l in lines if l.strip()]
    title_line = re.sub(r"^#+\s*|\*\*", "", nonempty[0]).strip() if nonempty else "My trip"
    title = re.split(r"\s+[—–]\s+|\s+-\s+\d", title_line)[0][:80] or "My trip"
    low = text.lower()

    party = 1
    m = re.search(r"(\d+)\s+(?:friends|people|persons|adults|of us|travell?ers|pax|guys|girls)", low)
    if m:
        party = int(m.group(1))
    elif re.search(r"\bcouple\b|\btwo of us\b|\bmy (?:wife|husband|partner)\b", low):
        party = 2
    budget = None
    m = re.search(r"budget[^₹\n]{0,20}(₹|\brs\.?|\binr)\s?(\d[\d,]*)(k?)\s*(each|per person|pp|per head|total)?", low) or \
        re.search(r"(₹|\brs\.?|\binr)\s?(\d[\d,]*)(k?)\s*(each|per person|pp|per head)(?! per night)", "\n".join(low.split("\n")[:3]))
    if m:
        budget = float(m.group(2).replace(",", "")) * (1000 if m.group(3) else 1)
        if (m.group(4) or "") == "total" and party > 1:
            budget = round(budget / party)
    origin = None
    m = re.search(r"\bfrom\s+([A-Z][a-zA-Z]+(?:\s[A-Z][a-zA-Z]+)?)", text)
    if m and m.group(1).lower() not in ("day", "the"):
        origin = m.group(1)
    dest = curated.find_destination(title_line) or curated.find_destination(text)
    year_m = re.search(r"\b(20\d\d)\b", text)
    year_hint = int(year_m.group(1)) if year_m else None

    days: list[dict] = []
    pre_notes: list[str] = []
    cur: dict | None = None
    prev_min: int | None = None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        dm = DAY_RE.match(line)
        if dm:
            cur = {"index": len(days), "date": None, "header": dm.group(2).strip(" *"), "stops": [], "stay": None,
                   "stay_cost_pp": None}
            hd = _date_from(dm.group(2), year_hint)
            if hd:
                cur["date"] = hd.isoformat()
            days.append(cur)
            prev_min = None
            continue
        sm = STAY_RE.match(line)
        if sm and cur is not None:
            cur["stay"] = re.split(r"\s*\(", sm.group(1).strip().rstrip("."))[0]
            cost = _money(sm.group(1))
            if cost is not None:
                cur["stay_cost_pp"] = cost if re.search(r"per person|each|pp", sm.group(1), re.I) or party == 1 else round(cost / max(1, party))
            continue
        tm = TIME_LINE_RE.match(line)
        when, body = None, None
        if tm and (tm.group(3) or tm.group(2)):
            when = _hhmm(int(tm.group(1)), int(tm.group(2) or 0), tm.group(3), prev_min)
            body = tm.group(4).strip()
        else:
            pm = PART_LINE_RE.match(line)
            if pm:
                when, body = PART_TIME[pm.group(1).lower()], pm.group(2).strip()
            else:
                bm = BULLET_RE.match(line)
                if bm and cur is not None and not re.match(r"(?i)tips?|note|budget|total|cost", bm.group(1)):
                    body = bm.group(1).strip()
        if body is None:
            if cur is None:
                pre_notes.append(line)
            continue
        if cur is None:
            cur = {"index": 0, "date": None, "header": "", "stops": [], "stay": None, "stay_cost_pp": None}
            days.append(cur)
        if when:
            prev_min = int(when[:2]) * 60 + int(when[3:])
        cur["stops"].append(_stop_from_line(body, when, line))

    # The outbound journey line ("Leave Pune by the overnight bus (₹900)") belongs to the first stop.
    outbound = next((n for n in pre_notes if re.search(r"\b(bus|train|flight|volvo|sleeper)\b", n, re.I) and _money(n)), None)
    if outbound and days and days[0]["stops"]:
        first = days[0]["stops"][0]
        if first["category"] == "transit" and not first.get("cost_pp"):
            first["cost_pp"] = _money(outbound)
            first["booking"] = bool(re.search(r"overnight|sleeper|weekend|friday", outbound, re.I)) or first.get("booking", False)
            first["booking_note"] = re.sub(r"\s*\([^)]*\)", "", outbound.strip()).rstrip(".") + "; book ahead"

    start = None
    m = re.search(r"\b(?:leave|depart|start)\w*\b[^.\n]*", text, re.I)
    first_dated = next((d for d in days if d["date"]), None)
    if first_dated:
        start = dt.date.fromisoformat(first_dated["date"]) - dt.timedelta(days=first_dated["index"])
    elif m and _date_from(m.group(0), year_hint):
        start = _date_from(m.group(0), year_hint) + dt.timedelta(days=1 if re.search(r"overnight", m.group(0), re.I) else 0)
    elif _date_from(text, year_hint):
        start = _date_from(text, year_hint)
    return {
        "title": title, "destination": dest["name"] if dest else "", "destination_id": dest["id"] if dest else None,
        "origin": origin, "party_size": party, "budget_pp": budget, "start_date": start.isoformat() if start else None,
        "days": [d for d in days if d["stops"]], "notes": [],
    }


def _stop_from_line(body: str, when: str | None, raw: str) -> dict:
    clean = re.sub(r"\*\*|__", "", body)
    leg: dict[str, Any] = {}
    lm = LEG_RE.search(clean)
    without_leg = clean
    if lm and (lm.group(1) or lm.group(4) or lm.group(3).lower() in ("drive", "walk", "trek", "hike")):
        mode = _mode(lm.group(4)) or _mode(lm.group(3).split()[0])
        leg["mode"] = mode
        leg["explicit"] = True
        if lm.group(1):
            n = float(lm.group(1))
            leg["minutes"] = int(n * 60) if lm.group(2).lower().startswith("h") else int(n)
        # A price right after the leg phrase is the fare.
        after = clean[lm.end(): lm.end() + 40]
        fare = _money(after) if re.match(r"\s*\(?\s*(₹|rs|inr)", after, re.I) else None
        if fare is not None:
            leg["cost_pp"] = fare
            without_leg = clean[: lm.start()] + clean[lm.end():].replace(MONEY_RE.search(after).group(0), "", 1)
        else:
            without_leg = clean[: lm.start()] + clean[lm.end():]
    else:
        bm = BY_MODE_RE.search(clean)
        if bm:
            leg = {"mode": _mode(bm.group(1)), "explicit": True}
    if re.search(r"\bghat\b|hairpin", clean, re.I):
        leg["road_type"] = "ghat"
    category = _category(without_leg.split("(")[0] if category_hint(without_leg) else without_leg)
    sun = "sunset" if re.search(r"\bsunset\b", clean, re.I) else ("sunrise" if re.search(r"\bsunrise\b", clean, re.I) else None)
    if sun and category in ("sight", "meal") and not re.search(r"\b(dinner|lunch|breakfast)\b", clean, re.I):
        category = "viewpoint"
    dur = _duration(without_leg)
    name = _name(without_leg, category)
    if sun and category != "meal" and not name.lower().startswith(sun):
        bare = SUN_PREFIX.sub("", name)
        name = f"{sun.capitalize()} at {bare}"
    return {
        "time": when,
        "name": name,
        "place_query": name,
        "line": clean,
        "category": category,
        "duration_min": dur or (45 if re.search(r"\bbreakfast\b", clean, re.I) else DEFAULT_DURATION.get(category, 60)),
        "duration_given": dur is not None,
        "cost_pp": _money(without_leg),
        "sun": sun,
        "outdoor": category in ("beach", "trek", "viewpoint") or bool(sun),
        "booking": bool(re.search(r"\bbook (?:ahead|in advance|tickets?)|advance booking|pre-?book|permit\b", clean, re.I)),
        "leg": leg,
        "source_ref": raw.strip()[:240],
    }


def category_hint(s: str) -> bool:
    return "(" in s


# ---------------------------------------------------------------- LLM path

LLM_SYSTEM = """You convert a travel itinerary into JSON. Copy facts; never invent places, prices or times.
Schema: {"title": str, "destination": str, "origin": str|null, "party_size": int, "budget_pp": number|null,
"start_date": "YYYY-MM-DD"|null, "days": [{"date": "YYYY-MM-DD"|null, "stay": str|null, "stay_cost_pp": number|null,
"stops": [{"time": "HH:MM"|null, "name": str, "place_query": str, "category": one of
meal|transit|temple|fort|museum|beach|trek|viewpoint|market|activity|sight, "duration_min": int|null,
"cost_pp": number|null, "sun": "sunrise"|"sunset"|null, "booking": bool,
"leg": {"mode": walk|cab|car|bike|bus|train|ferry|flight|null, "minutes": int|null, "cost_pp": number|null},
"source_ref": the exact sentence this stop came from}]}]}
place_query is the searchable place name (e.g. "Vittala Temple, Hampi"). leg describes how you get TO this stop.
Prices are rupees per person. Times are 24-hour."""


def llm_draft(text: str) -> dict | None:
    data = llm.chat_json(LLM_SYSTEM, text[:24000], max_tokens=6000)
    if not isinstance(data, dict) or not data.get("days"):
        return None
    days = []
    for i, d in enumerate(data["days"]):
        stops = []
        for s in d.get("stops") or []:
            if not s.get("name"):
                continue
            cat = s.get("category") or _category(s["name"])
            leg = {k: v for k, v in (s.get("leg") or {}).items() if v is not None}
            if leg.get("mode"):
                leg["explicit"] = True
            stops.append({
                "time": s.get("time"), "name": s["name"][:80], "place_query": s.get("place_query") or s["name"],
                "line": s.get("source_ref") or s["name"], "category": cat,
                "duration_min": s.get("duration_min") or DEFAULT_DURATION.get(cat, 60),
                "duration_given": bool(s.get("duration_min")), "cost_pp": s.get("cost_pp"), "sun": s.get("sun"),
                "outdoor": cat in ("beach", "trek", "viewpoint") or bool(s.get("sun")), "booking": bool(s.get("booking")),
                "leg": leg, "source_ref": (s.get("source_ref") or "")[:240],
            })
        if stops:
            days.append({"index": i, "date": d.get("date"), "stay": d.get("stay"), "stay_cost_pp": d.get("stay_cost_pp"), "stops": stops})
    dest = curated.find_destination(data.get("destination") or "") or curated.find_destination(text)
    return {
        "title": (data.get("title") or "My trip")[:80], "destination": data.get("destination") or (dest["name"] if dest else ""),
        "destination_id": dest["id"] if dest else None, "origin": data.get("origin"),
        "party_size": int(data.get("party_size") or 1), "budget_pp": data.get("budget_pp"),
        "start_date": data.get("start_date"), "days": days, "notes": ["Parsed by the LLM parser; check the highlighted sentences."],
    }


def parse_text(text: str, *, use_llm: bool = True) -> dict:
    """Text -> draft dict. Tries the LLM, falls back to the heuristic parser."""
    if use_llm and llm.available():
        d = llm_draft(text)
        if d and d["days"]:
            d["parser"] = "llm"
            return d
        logger.info("LLM parse failed; using heuristic parser")
    d = heuristic_draft(text)
    d["parser"] = "heuristic"
    return d


# --------------------------------------------------------- draft -> Plan


def draft_to_plan(draft: dict, plan_id: str = "plan", source_type: str = "text") -> Plan:
    start = dt.date.fromisoformat(draft["start_date"]) if draft.get("start_date") else None
    if start is None:
        start = dt.date.today() + dt.timedelta(days=14)
        draft.setdefault("notes", []).append(f"No date found; assumed the trip starts {start:%a %d %b %Y}. Change it on the review screen.")
    days = []
    for i, d in enumerate(draft["days"]):
        date = dt.date.fromisoformat(d["date"]) if d.get("date") else start + dt.timedelta(days=i)
        stops, legs = [], []
        n = len(d["stops"])
        for j, s in enumerate(d["stops"]):
            transit_end = s["category"] == "transit" and (j == 0 or j == n - 1) and (i == 0 or i == len(draft["days"]) - 1)
            flags = StopFlags(outdoor=bool(s.get("outdoor")), sun=s.get("sun"), booking_needed=bool(s.get("booking")),
                              meal=s["category"] == "meal", optional=not transit_end)
            facts = [Evidence(kind="booking", label=s["booking_note"], source="your plan")] if s.get("booking_note") else []
            stops.append(Stop(
                id=f"d{i + 1}s{j + 1}", name=s["name"], category=s["category"],
                place=Place(name=s.get("place_query") or s["name"], facts=facts),
                planned_start=s.get("time"), duration_min=int(s.get("duration_min") or 60),
                cost_pp=s.get("cost_pp"), flags=flags, source_ref=s.get("source_ref"),
            ))
            if j > 0:
                lg = s.get("leg") or {}
                legs.append(Leg(mode=lg.get("mode") or "cab", planned_minutes=lg.get("minutes"), cost_pp=lg.get("cost_pp") or 0.0,
                                road_type=lg.get("road_type"), source_ref=s.get("source_ref") if lg.get("explicit") else None))
        first = stops[0].planned_start if stops else None
        wake = "07:00"
        if first:
            h, m = map(int, first.split(":"))
            wake = f"{max(0, (h * 60 + m - 30)) // 60:02d}:{max(0, (h * 60 + m - 30)) % 60:02d}"
        days.append(Day(index=i, date=date, wake_time=wake, stops=stops, legs=legs, stay_cost_pp=d.get("stay_cost_pp") or 0.0,
                        note=d.get("stay")))
    return Plan(
        id=plan_id, title=draft.get("title") or "My trip", destination=draft.get("destination") or "",
        origin=draft.get("origin"), start_date=start, party_size=max(1, int(draft.get("party_size") or 1)),
        budget_pp=draft.get("budget_pp"), days=days, source_type=source_type, notes=list(draft.get("notes") or []),
    )


def booking_notes(draft: dict) -> dict[tuple[int, int], str]:
    out = {}
    for i, d in enumerate(draft["days"]):
        for j, s in enumerate(d["stops"]):
            if s.get("booking_note"):
                out[(i, j)] = s["booking_note"]
    return out
