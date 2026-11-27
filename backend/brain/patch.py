"""Applying patch ops to the brain.

LLMs never rewrite the brain wholesale. They emit a list of small ops:

    {"op": "add",    "section": "themes", "value": {...}, "reason": "..."}
    {"op": "update", "section": "commitments", "id": "c3", "value": {"status": "done"}}
    {"op": "remove", "section": "hypotheses", "id": "h2", "reason": "..."}
    {"op": "set",    "field": "challenge_level", "value": 0.6}

Each op is validated on its own. Invalid ops are rejected and reported, valid
ones are applied, and the result is re-validated as a whole BrainState. This
keeps one hallucinated op from corrupting the brain.
"""

import copy
import math
from typing import Any, Dict, List, Optional, Tuple

from pydantic import ValidationError

from ..lenses import LENS_IDS
from .schema import LIST_SECTIONS, SET_FIELDS, BrainState, CoachingPlan

MIN_LENS_WEIGHT = 0.08


def _get_list(state: Dict[str, Any], path: Tuple[str, ...]) -> List[Dict[str, Any]]:
    node = state
    for key in path:
        node = node[key]
    return node


def _merge_evidence(old: List[int], new: Optional[List[int]]) -> List[int]:
    merged = list(old or [])
    for e in new or []:
        if isinstance(e, int) and e not in merged:
            merged.append(e)
    return merged


def apply_ops(
    state: BrainState,
    ops: List[Dict[str, Any]],
    session_id: Optional[int] = None,
    default_source: Optional[str] = None,
) -> Tuple[BrainState, List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Apply ops to a copy of `state`.

    Returns (new_state, applied_ops, rejected_ops). Each rejected op carries an
    "error" key. Applied "add" ops get the assigned id written back.
    """
    data = copy.deepcopy(state.model_dump())
    applied, rejected = [], []

    for raw in ops or []:
        op = dict(raw) if isinstance(raw, dict) else {"raw": raw}
        before = copy.deepcopy(data)
        try:
            _apply_one(data, op, session_id, default_source)
            # Validate incrementally so a bad op is pinned to itself.
            BrainState.model_validate(data)
            applied.append(op)
        except (KeyError, ValueError, TypeError, ValidationError) as e:
            data = before  # roll back this op only
            rejected.append({**op, "error": _short_error(e)})

    return BrainState.model_validate(data), applied, rejected


def _short_error(e: Exception) -> str:
    msg = str(e)
    return msg if len(msg) < 300 else msg[:300] + "..."


def _apply_one(
    data: Dict[str, Any],
    op: Dict[str, Any],
    session_id: Optional[int],
    default_source: Optional[str],
) -> None:
    kind = op.get("op")

    if kind == "set":
        field = op.get("field")
        if field not in SET_FIELDS:
            raise ValueError(f"unknown field for set: {field!r}")
        value = op.get("value")
        if field == "profile_summary":
            if not isinstance(value, str):
                raise ValueError("profile_summary must be a string")
            data["profile"]["summary"] = value
        elif field == "challenge_level":
            data["modality"]["challenge_level"] = max(0.0, min(1.0, float(value)))
        elif field == "coaching_plan":
            data["coaching_plan"] = CoachingPlan.model_validate(value).model_dump()
        return

    section = op.get("section")
    if section not in LIST_SECTIONS:
        raise ValueError(f"unknown section: {section!r}")
    model, prefix, path = LIST_SECTIONS[section]
    items = _get_list(data, path)

    if kind == "add":
        value = dict(op.get("value") or {})
        data["id_counter"] += 1
        new_id = f"{prefix}{data['id_counter']}"
        value["id"] = new_id
        if session_id is not None:
            value["evidence"] = _merge_evidence(value.get("evidence", []), [session_id])
        value.setdefault("source", default_source)
        items.append(model.model_validate(value).model_dump())
        op["id"] = new_id
        return

    target_id = op.get("id")
    idx = next((i for i, it in enumerate(items) if it["id"] == target_id), None)
    if idx is None:
        raise KeyError(f"no item {target_id!r} in {section}")

    if kind == "update":
        value = dict(op.get("value") or {})
        value.pop("id", None)
        merged = {**items[idx], **value}
        new_evidence = value.get("evidence", [])
        if session_id is not None:
            new_evidence = list(new_evidence) + [session_id]
        merged["evidence"] = _merge_evidence(items[idx].get("evidence", []), new_evidence)
        items[idx] = model.model_validate(merged).model_dump()
        return

    if kind == "remove":
        items.pop(idx)
        return

    raise ValueError(f"unknown op: {kind!r}")


def update_lens_weights(state: BrainState, resonance: Dict[str, float], rate: float = 0.35) -> BrainState:
    """Shift lens weights toward lenses the user responded to.

    `resonance` maps lens id -> score in [-1, 1] (chair's judgement of how well
    that lens's style landed this session). Multiplicative update, a floor so no
    lens is ever switched off entirely, then renormalized.
    """
    weights = dict(state.modality.lens_weights)
    for lens in LENS_IDS:
        weights.setdefault(lens, 1.0 / len(LENS_IDS))
        r = resonance.get(lens)
        if isinstance(r, (int, float)):
            r = max(-1.0, min(1.0, float(r)))
            weights[lens] *= math.exp(rate * r)
    weights = {k: v for k, v in weights.items() if k in LENS_IDS}
    total = sum(weights.values())
    weights = {k: max(MIN_LENS_WEIGHT, v / total) for k, v in weights.items()}
    total = sum(weights.values())
    weights = {k: round(v / total, 4) for k, v in weights.items()}

    new = state.model_copy(deep=True)
    new.modality.lens_weights = weights
    return new
