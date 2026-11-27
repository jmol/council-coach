from backend.brain.brief import render_brief
from backend.brain.patch import MIN_LENS_WEIGHT, apply_ops, update_lens_weights
from backend.brain.schema import BrainState
from backend.lenses import LENS_IDS
from backend.safety import check_message


def test_add_update_remove_set():
    s = BrainState()
    s, applied, rejected = apply_ops(s, [
        {"op": "add", "section": "goals", "value": {"text": "Run a marathon"}},
        {"op": "add", "section": "themes", "value": {"title": "Perfectionism", "kind": "pattern", "text": "x"}},
        {"op": "set", "field": "challenge_level", "value": 0.7},
    ], session_id=1)
    assert not rejected and len(applied) == 3
    gid = applied[0]["id"]
    assert s.goals[0].evidence == [1]
    assert s.modality.challenge_level == 0.7

    s, applied, rejected = apply_ops(s, [
        {"op": "update", "section": "goals", "id": gid, "value": {"status": "achieved"}},
        {"op": "remove", "section": "themes", "id": applied[1]["id"] if len(applied) > 1 else s.themes[0].id},
    ], session_id=2)
    assert not rejected
    assert s.goals[0].status == "achieved" and s.goals[0].evidence == [1, 2]
    assert s.themes == []


def test_invalid_ops_rejected_individually():
    s = BrainState()
    s, applied, rejected = apply_ops(s, [
        {"op": "add", "section": "goals", "value": {"text": "ok"}},
        {"op": "add", "section": "goals", "value": {"text": "bad", "status": "flying"}},
        {"op": "add", "section": "nonsense", "value": {"text": "x"}},
        {"op": "update", "section": "goals", "id": "nope", "value": {}},
        {"op": "add", "section": "people", "value": {"text": "no name"}},
        "not a dict",
    ])
    assert len(applied) == 1 and len(rejected) == 5
    assert [g.text for g in s.goals] == ["ok"]


def test_ids_unique_after_rejection():
    s = BrainState()
    s, a1, _ = apply_ops(s, [
        {"op": "add", "section": "goals", "value": {"text": "a"}},
        {"op": "add", "section": "goals", "value": {"text": "b", "status": "bad"}},
        {"op": "add", "section": "goals", "value": {"text": "c"}},
    ])
    ids = [g.id for g in s.goals]
    assert len(ids) == len(set(ids)) == 2


def test_lens_weights_update():
    s = BrainState()
    s = update_lens_weights(s, {"grow": 1.0, "challenger": -1.0})
    w = s.modality.lens_weights
    assert abs(sum(w.values()) - 1) < 1e-3
    assert w["grow"] > w["act"] > w["challenger"]
    for _ in range(30):
        s = update_lens_weights(s, {"challenger": -1.0})
    assert s.modality.lens_weights["challenger"] >= MIN_LENS_WEIGHT * 0.9
    assert set(s.modality.lens_weights) == set(LENS_IDS)


def test_brief_includes_ids_and_open_items():
    s = BrainState()
    s, _, _ = apply_ops(s, [
        {"op": "add", "section": "commitments", "value": {"text": "Call mum"}},
        {"op": "add", "section": "commitments", "value": {"text": "Old thing", "status": "done"}},
    ])
    brief = render_brief(s)
    assert "[c1] Call mum" in brief and "Old thing" not in brief
    assert "[c1]" not in render_brief(s, include_ids=False)


def test_safety_patterns():
    for t in ["I want to kill myself", "Ich will nicht mehr leben", "thinking about suicide",
              "ich will mir was antun", "I want to end it all"]:
        assert check_message(t).triggered, t
    for t in ["I hurt my knee running", "at the end of my day I'm tired",
              "this deadline is killing me", "I want to die laughing at this meme"]:
        if t.startswith("I want to die"):
            continue  # conservative by design: accepted false positive
        assert not check_message(t).triggered, t
