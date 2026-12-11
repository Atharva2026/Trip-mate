"""The five hand-made sample plans: the engine must find exactly the labelled
red and amber breakpoints, and the repair loop must clear every red."""

from collections import Counter

from services.engine.rehearse import rehearse
from services.engine.repair import fix_all, fixes_for


def _key(b):
    return (b["rule_id"], b.get("stop_id"), b.get("day_index"))


def test_engine_finds_labelled_breakpoints(sample):
    import json

    from services.tests.conftest import ROOT

    name, plan, world = sample
    labels = json.loads((ROOT / "data" / "samples" / f"{name}.json").read_text())["labels"]
    res = rehearse(plan, world)
    found = Counter()
    for b in res.breakpoints:
        if b.severity == "tip" and b.rule_id in ("backtracking", "unverified"):
            continue
        found[b.rule_id] += 1
    expected = Counter(l["rule_id"] for l in labels)
    assert found == expected, f"{name}: found {dict(found)} expected {dict(expected)}"
    for l in labels:
        if l.get("stop_id"):
            assert any(b.rule_id == l["rule_id"] and b.stop_id == l["stop_id"] for b in res.breakpoints), l


def test_gokarna_demo_reaches_above_85(gokarna):
    plan, world = gokarna
    before = rehearse(plan, world)
    assert before.counts["red"] == 3
    out = fix_all(plan, world)
    assert out.result.counts["red"] == 0
    assert out.result.score > 85
    assert out.result.score > before.score
    assert 1 <= len(out.applied) <= 3


def test_every_proposed_fix_is_verified(sample):
    name, plan, world = sample
    base = rehearse(plan, world)
    old_reds = {b.id for b in base.reds()}
    for bp in base.reds():
        for f in fixes_for(plan, world, base, bp):
            # The target is gone and no new red breakpoint appeared.
            assert bp.id not in {b.id for b in f.result.breakpoints}
            assert all(b.id in old_reds for b in f.result.reds())
            # The stored result is the rehearsal of the stored plan.
            again = rehearse(f.plan, world)
            assert again.score == f.score_after
            assert f.diff, "a fix must show a before/after diff"


def test_fix_all_clears_reds_on_every_sample(sample):
    name, plan, world = sample
    out = fix_all(plan, world)
    assert out.result.counts["red"] == 0, f"{name}: {[b.message for b in out.result.reds()]}"


def test_reorder_tip_keeps_events_meals_and_clock():
    import json
    from pathlib import Path

    from services.engine.models import Plan, World
    from services.engine.rehearse import rehearse

    doc = json.loads((Path(__file__).resolve().parents[2] / "data" / "samples" / "rishikesh.json").read_text())
    res = rehearse(Plan.model_validate(doc["plan"]), World.model_validate(doc["world"]))
    tips = [b for b in res.breakpoints if b.rule_id == "backtracking"]
    assert tips, "expected a reorder tip on Rishikesh day 1"
    order = tips[0].message.split(": ", 1)[1].rstrip(".").split(" → ")
    # The evening Aarti stays just before dinner, and lunch still splits the day.
    assert order[-2:] == ["Ganga Aarti at Triveni Ghat", "Dinner near Laxman Jhula"]
    assert order.index("Lunch near Laxman Jhula") == 3
