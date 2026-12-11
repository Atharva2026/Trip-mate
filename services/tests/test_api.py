"""API flow tests: offline, SQLite, no LLM."""

import datetime as dt
import time

import pytest
from fastapi.testclient import TestClient

from services.api import store as store_mod
from services.tests.conftest import ROOT


@pytest.fixture(scope="module")
def client():
    db = ROOT / ".pytest_cache" / "tripmate-test.db"
    for p in db.parent.glob("tripmate-test.db*"):
        p.unlink()
    store_mod.reset_store()
    from services.api.main import app

    with TestClient(app) as c:
        yield c
    store_mod.reset_store()


def _wait(client, pid, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        row = client.get(f"/api/plans/{pid}").json()
        if row["status"] != "parsing":
            return row
        time.sleep(0.1)
    raise AssertionError("intake did not finish")


def test_sample_rehearse_fix_apply(client):
    r = client.post("/api/plans", json={"type": "sample", "sample": "gokarna"})
    assert r.status_code == 201
    pid, tok, rid = r.json()["id"], r.json()["edit_token"], r.json()["rehearsal_id"]
    reh = client.get(f"/api/rehearsals/{rid}").json()
    assert reh["score"] == 13 and reh["counts"]["red"] == 3
    red = next(b for b in reh["breakpoints"] if b["rule_id"] == "closed_on_arrival")
    fixes = client.post(f"/api/rehearsals/{rid}/fixes", json={"breakpoint_id": red["id"]}).json()["fixes"]
    assert fixes and fixes[0]["score_after"] > reh["score"] and fixes[0]["diff"]
    # Applying needs the edit token.
    assert client.post(f"/api/fixes/{fixes[0]['id']}/apply").status_code == 403
    out = client.post(f"/api/fixes/{fixes[0]['id']}/apply", headers={"X-Edit-Token": tok}).json()
    assert out["plan"]["version"] == 2
    assert out["rehearsal"]["score"] == fixes[0]["score_after"]
    # Old rehearsal is now stale.
    assert client.post(f"/api/rehearsals/{rid}/fixes", json={"breakpoint_id": red["id"]}).status_code == 409
    allfix = client.post(f"/api/rehearsals/{out['rehearsal']['id']}/fix-all").json()["fix"]
    assert allfix["score_after"] > 85
    done = client.post(f"/api/fixes/{allfix['id']}/apply", headers={"X-Edit-Token": tok}).json()
    assert done["rehearsal"]["score"] == allfix["score_after"]


def test_text_plan_streams_and_parses(client):
    text = (ROOT / "data" / "samples" / "gokarna.txt").read_text()
    r = client.post("/api/plans", json={"type": "text", "text": text}).json()
    with client.stream("GET", f"/api/plans/{r['id']}/stream") as s:
        events = [line for line in s.iter_lines() if line.startswith("data:")]
    assert any('"done"' in e for e in events)
    row = _wait(client, r["id"])
    assert row["status"] == "ready" and len(row["doc"]["days"]) == 3
    reh = client.get(f"/api/rehearsals/{row['rehearsal_id']}").json()
    assert any(b["rule_id"] == "closed_on_arrival" for b in reh["breakpoints"])


def test_vibe_drafts_a_plan(client):
    r = client.post("/api/plans", json={"type": "vibe", "text": "2 days in Hampi with 3 friends, ₹4k each"}).json()
    row = _wait(client, r["id"])
    assert row["status"] == "ready"
    assert all(s["planned_start"] for d in row["doc"]["days"] for s in d["stops"])
    assert row["score"] >= 80


def test_squad_never_sees_budgets(client):
    r = client.post("/api/plans", json={"type": "sample", "sample": "gokarna"}).json()
    share = client.post(f"/api/plans/{r['id']}/share", headers={"X-Edit-Token": r["edit_token"]}).json()
    j = client.post(f"/api/share/{share['token']}/travellers",
                    json={"name": "Asha", "budget_cap": 3000, "must_dos": ["Om Beach"], "vetoes": ["trek"]}).json()
    assert j["badge"]["budget"] == "over" and j["private"]["over_by"] > 0
    assert j["badge"]["must_dos"][0]["met"] is True
    pub = client.get(f"/api/share/{share['token']}").json()
    blob = str(pub)
    assert "3000" not in blob and "3,000" not in blob
    assert pub["squad"][0]["badge"]["budget"] == "over"
    assert any(b["title"] == "Over someone's budget" for b in pub["rehearsal"]["breakpoints"])


def test_live_checkin_and_replay(client):
    r = client.post("/api/plans", json={"type": "sample", "sample": "gokarna"}).json()
    out = client.post(f"/api/plans/{r['id']}/live/checkin", headers={"X-Edit-Token": r["edit_token"]},
                      json={"lat": 14.5900, "lon": 74.5600, "at": "2026-12-13T10:30:00"}).json()
    assert out["status"] in ("late", "on_time", "early") and out["next_stop"]
    assert client.post(f"/api/plans/{r['id']}/replay").status_code == 501


def test_auth_and_my_trips(client):
    cred = {"email": "test@example.com", "password": "correct horse"}
    tok = client.post("/api/auth/register", json=cred).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    pid = client.post("/api/plans", json={"type": "sample", "sample": "hampi"}, headers=h).json()["id"]
    mine = client.get("/api/plans", headers=h).json()
    assert [p["id"] for p in mine] == [pid]
    assert client.post("/api/auth/login", json={**cred, "password": "wrong password"}).status_code == 401


def test_share_summary_hides_caps_after_fixes(client):
    """Once the plan is fixed, a squad cap can be the first problem: the summary must not quote it."""
    r = client.post("/api/plans", json={"type": "sample", "sample": "gokarna"}).json()
    h = {"X-Edit-Token": r["edit_token"]}
    plan = client.get(f"/api/plans/{r['id']}").json()
    fix = client.post(f"/api/rehearsals/{plan['rehearsal_id']}/fix-all", headers=h).json()["fix"]
    assert client.post(f"/api/fixes/{fix['id']}/apply", headers=h, json={"base_version": plan["version"]}).status_code == 200
    share = client.post(f"/api/plans/{r['id']}/share", headers=h).json()
    client.post(f"/api/share/{share['token']}/travellers", json={"name": "Asha", "budget_cap": 3777})
    pub = client.get(f"/api/share/{share['token']}").json()
    owner = client.get(f"/api/plans/{r['id']}").json()
    for blob in (str(pub), str(owner)):
        assert "₹3,777" not in blob and "₹3777" not in blob and "cap is" not in blob


def test_what_if_previews_without_saving(client):
    r = client.post("/api/plans", json={"type": "sample", "sample": "gokarna"}).json()
    pid, tok = r["id"], r["edit_token"]
    plan = client.get(f"/api/plans/{pid}").json()
    base = client.get(f"/api/rehearsals/{plan['rehearsal_id']}").json()
    day2 = next(d for d in plan["doc"]["days"] if d["index"] == 1)
    ghat = next(b for b in base["breakpoints"] if b["rule_id"] == "impossible_leg")
    # Leave an hour earlier on the day the ghat road breaks: something must change.
    out = client.post(f"/api/plans/{pid}/what-if", json={"shift": {"1": -60}}).json()
    assert out["rehearsal"]["score"] != base["score"] or out["rehearsal"]["breakpoints"] != base["breakpoints"]
    assert next(d for d in out["doc"]["days"] if d["index"] == 1)["wake_time"] < day2["wake_time"]
    # Skipping a stop removes it and keeps legs consistent.
    sid = day2["stops"][2]["id"]
    out = client.post(f"/api/plans/{pid}/what-if", json={"skip": [sid]}).json()
    d2 = next(d for d in out["doc"]["days"] if d["index"] == 1)
    assert all(s["id"] != sid for s in d2["stops"]) and len(d2["legs"]) == len(d2["stops"]) - 1
    assert all(b["stop_id"] != sid for b in out["rehearsal"]["breakpoints"])
    # Nothing was saved.
    after = client.get(f"/api/plans/{pid}").json()
    assert after["version"] == plan["version"] and after["rehearsal_id"] == plan["rehearsal_id"]
    # Saving the variation goes through the normal edit path.
    assert client.patch(f"/api/plans/{pid}", json={"doc": out["doc"]}).status_code == 403
    saved = client.patch(f"/api/plans/{pid}", json={"doc": out["doc"]}, headers={"X-Edit-Token": tok}).json()
    assert saved["rehearsal"]["score"] == out["rehearsal"]["score"]
    assert ghat["day_index"] == 1


def test_places_offline_and_adding_a_place(client):
    r = client.post("/api/plans", json={"type": "sample", "sample": "gokarna"}).json()
    pid = r["id"]
    # Offline (tests), the lookup is switched off rather than half-done.
    assert client.get(f"/api/plans/{pid}/places").json()["status"] == "off"
    plan = client.get(f"/api/plans/{pid}").json()
    day = next(d for d in plan["doc"]["days"] if d["index"] == 2)
    add = {"day_index": 2, "name": "Belekan Beach", "lat": 14.51, "lon": 74.345, "category": "beach", "duration_min": 90}
    out = client.post(f"/api/plans/{pid}/what-if", json={"add": [add]}).json()
    d = next(x for x in out["doc"]["days"] if x["index"] == 2)
    assert len(d["stops"]) == len(day["stops"]) + 1 and len(d["legs"]) == len(d["stops"]) - 1
    new = next(s for s in d["stops"] if s["name"] == "Belekan Beach")
    assert new["flags"]["outdoor"] and new["place"]["resolved"]
    assert any(s["stop_id"] == new["id"] for s in out["rehearsal"]["stops"])
    # Same request, same answer: the new stop's id is stable.
    again = client.post(f"/api/plans/{pid}/what-if", json={"add": [add]}).json()
    assert next(s for s in next(x for x in again["doc"]["days"] if x["index"] == 2)["stops"] if s["name"] == "Belekan Beach")["id"] == new["id"]
    assert client.post(f"/api/plans/{pid}/what-if", json={"add": [{**add, "lat": 200}]}).status_code == 422


def test_leave_by_checklist_and_rain_plan_routes(client):
    r = client.post("/api/plans", json={"type": "sample", "sample": "hampi"}).json()
    pid = r["id"]
    lb = client.get(f"/api/plans/{pid}/leave-by").json()
    assert lb["stops"] and all("reason" in v["because"] for v in lb["stops"].values())
    items = client.get(f"/api/plans/{pid}/checklist").json()["items"]
    assert items and {"book", "pack", "day"} >= {i["group"] for i in items}
    rain = client.get(f"/api/plans/{pid}/rain-plans").json()
    assert rain["places_ready"] is False and isinstance(rain["plans"], list)


def test_compare_review_learn_and_day_swap_routes(client):
    a = client.post("/api/plans", json={"type": "sample", "sample": "hampi"}).json()
    b = client.post("/api/plans", json={"type": "sample", "sample": "gokarna"}).json()
    cmp = client.get(f"/api/compare?a={a['id']}&b={b['id']}").json()
    assert cmp["ready"] and cmp["a"]["score"] > cmp["b"]["score"] and cmp["verdict"]
    assert client.get(f"/api/compare?a={a['id']}&b={a['id']}").status_code == 400

    pid, hdr = a["id"], {"X-Edit-Token": a["edit_token"]}
    assert client.get(f"/api/plans/{pid}/review").status_code == 403  # where you were is private
    assert client.get(f"/api/plans/{pid}/review", headers=hdr).json()["checkins"] == 0
    reh = client.get(f"/api/rehearsals/{a['rehearsal_id']}").json()
    doc = client.get(f"/api/plans/{pid}").json()["doc"]
    places = {s["id"]: s["place"] for s in doc["days"][0]["stops"]}
    for t in reh["stops"][:5]:
        at = (dt.datetime.fromisoformat(t["arrive"]) + dt.timedelta(minutes=15)).isoformat()
        client.post(f"/api/plans/{pid}/live/checkin", headers=hdr,
                    json={"lat": places[t["stop_id"]]["lat"], "lon": places[t["stop_id"]]["lon"], "at": at})
    rv = client.get(f"/api/plans/{pid}/review", headers=hdr).json()
    assert rv["checkins"] == 5 and len(rv["stops"]) == 5 and rv["shared"] == 0
    assert client.post(f"/api/plans/{pid}/learn").status_code == 403
    if rv["legs"]:
        out = client.post(f"/api/plans/{pid}/learn", headers=hdr).json()
        assert out["shared"] == len(rv["legs"])
        assert client.post(f"/api/plans/{pid}/learn", headers=hdr).json()["shared"] == out["shared"]  # replaces, never doubles
    assert client.delete(f"/api/plans/{pid}/learn", headers=hdr).json()["shared"] == 0

    sw = client.get(f"/api/plans/{pid}/day-swaps").json()
    assert sw["plan_version"] == 1 and isinstance(sw["swaps"], list) and "forecast" in sw
