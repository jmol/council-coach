"""Thin LLM wrapper. All model calls go through `complete`, so tests and the
persona simulator can swap it for a fake (see tests/fakes.py)."""

import asyncio
import json
import re
from typing import Any, Dict, List, Optional

from .openrouter import query_model


class LLMError(RuntimeError):
    pass


async def complete(
    model: str,
    messages: List[Dict[str, Any]],
    max_tokens: int = 2000,
    temperature: Optional[float] = None,
) -> str:
    resp = await query_model(model, messages, max_tokens=max_tokens, temperature=temperature)
    if resp is None or "error" in resp:
        raise LLMError(f"{model}: {resp.get('error') if resp else 'no response'}")
    return resp.get("content") or ""


async def complete_many(calls: List[Dict[str, Any]]) -> List[Any]:
    """Run several `complete` calls in parallel. Returns str or Exception per call."""
    # Resolve `complete` at call time so a monkeypatched version is used.
    from . import llm as _self

    return await asyncio.gather(
        *[_self.complete(**c) for c in calls], return_exceptions=True
    )


def extract_json(text: str) -> Any:
    """Parse the first JSON object/array in a model response (tolerates ``` fences)."""
    if not text:
        raise ValueError("empty response")
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else text
    start = min([i for i in (candidate.find("{"), candidate.find("[")) if i != -1], default=-1)
    if start == -1:
        raise ValueError("no JSON found")
    decoder = json.JSONDecoder()
    obj, _ = decoder.raw_decode(candidate[start:])
    return obj
