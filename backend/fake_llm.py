"""Fake LLM: canned answers by prompt type. Used by tests and by FAKE_LLM=1 (UI dev without API keys)."""

import json


def _text(messages):
    return "\n".join(
        m["content"] if isinstance(m["content"], str) else str(m["content"]) for m in messages
    )


async def fake_complete(model, messages, max_tokens=2000, temperature=None):
    t = _text(messages)
    if "chair of a coaching supervision council" in t:
        return json.dumps({
            "summary": "Talked about delegating at work; agreed to hand off the weekly report.",
            "takeaways": ["Delegation feels like losing control"],
            "mood_shift": "stressed -> lighter",
            "ops": [
                {"op": "add", "section": "goals", "value": {"text": "Delegate more at work"}, "reason": "user said so"},
                {"op": "add", "section": "commitments", "value": {"text": "Hand off weekly report to Anna", "due": "Friday"}, "reason": "agreed"},
                {"op": "add", "section": "people", "value": {"name": "Anna", "text": "team member"}, "reason": "mentioned"},
                {"op": "add", "section": "themes", "value": {"title": "Control", "kind": "pattern", "text": "Keeps tasks to stay in control", "confidence": 0.4}, "reason": "said it twice"},
                {"op": "update", "section": "goals", "id": "does-not-exist", "value": {"status": "achieved"}, "reason": "bad op"},
            ],
            "resonance": {"grow": 0.8, "solution_focused": 0.1, "act": 0.0, "challenger": -0.3},
            "coaching_plan": {"next_focus": "Check how the hand-off went", "open_questions": ["What is the fear behind control?"]},
        })
    if "review other council members" in t:
        return json.dumps({"flags": [{"proposal": "Proposal A", "op": 0, "reason": "over-interprets"}]})
    if "coaching supervision council" in t:
        return "```json\n" + json.dumps({
            "observations": ["User wants to delegate"],
            "ops": [{"op": "add", "section": "goals", "value": {"text": "Delegate more"}, "reason": "said so"}],
        }) + "\n```"
    if "member of a coaching council" in t:
        return "REPLY: What would be the smallest thing you could hand off this week?\nWHY: makes it concrete"
    return "What would you like to focus on today?"
