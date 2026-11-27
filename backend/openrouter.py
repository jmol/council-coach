"""OpenRouter API client for making LLM requests."""

import httpx
import asyncio
from typing import List, Dict, Any, Optional
from .config import OPENROUTER_API_KEY, OPENROUTER_API_URL

async def query_model(
    model: str,
    messages: List[Dict[str, Any]],
    timeout: float = 180.0,
    max_tokens: int = 4000,
    session_id: Optional[str] = None,
    temperature: Optional[float] = None,
    reasoning_effort: Optional[str] = None,
    allow_reasoning_fallback: bool = True
) -> Optional[Dict[str, Any]]:
    """
    Query a single model via OpenRouter API.

    Args:
        model: OpenRouter model identifier
        messages: List of message dicts with 'role' and 'content'.
                  Content can be a string OR an array for multimodal messages.
        timeout: Request timeout in seconds
        max_tokens: Max completion tokens to generate
        session_id: Optional session identifier for sticky routing and caching
        temperature: Optional sampling temperature

    Returns:
        Response dict with 'content' and optional 'reasoning_details', or None if failed
    """
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://council-coach.local",  # Required by OpenRouter for usage stats
        "X-Title": "Council Coach"
    }
    if session_id:
        headers["X-Session-Id"] = session_id

    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens
    }
    if session_id:
        payload["session_id"] = session_id
    if temperature is not None:
        payload["temperature"] = temperature
    if reasoning_effort:
        # OpenRouter unified reasoning control; keeps thinking from eating the whole budget
        payload["reasoning"] = {"effort": reasoning_effort, "exclude": True}

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                OPENROUTER_API_URL,
                headers=headers,
                json=payload
            )
            response.raise_for_status()

            data = response.json()
            if not data.get('choices'):
                error_msg = f"No choices returned: {data.get('error', data)}"
                print(f"No choices returned for model {model}: {data}")
                return {"error": error_msg, "error_type": "EmptyResponse"}
                
            choice = data['choices'][0]
            message = choice['message']
            content = message.get('content') or ''
            if not content and message.get('reasoning'):
                if not allow_reasoning_fallback:
                    return {
                        "error": f"Model produced only reasoning, no final answer (finish_reason={choice.get('finish_reason')})",
                        "error_type": "ReasoningOnly"
                    }
                content = message.get('reasoning')

            return {
                'content': content,
                'reasoning_details': message.get('reasoning_details', None) # Handle Grok/Reasoning models if available
            }

    except Exception as e:
        print(f"Error querying model {model}: {e}")
        error_detail = str(e)
        if isinstance(e, httpx.HTTPStatusError):
            error_detail = f"HTTP {e.response.status_code}: {e.response.text[:200]}"
            print(f"Response text: {e.response.text}")
        return {"error": error_detail, "error_type": type(e).__name__}


async def query_models_parallel(
    models: List[str],
    messages: List[Dict[str, Any]],
    max_tokens: int = 4000,
    session_id: Optional[str] = None,
    temperature: Optional[float] = None
) -> Dict[str, Optional[Dict[str, Any]]]:
    """
    Query multiple models in parallel.

    Args:
        models: List of OpenRouter model identifiers
        messages: List of message dicts to send to each model
        max_tokens: Max completion tokens to generate per model
        session_id: Optional session identifier for sticky routing and caching
        temperature: Optional sampling temperature

    Returns:
        Dict mapping model identifier to response dict (or None if failed)
    """
    # Create tasks for all models
    tasks = [query_model(model, messages, max_tokens=max_tokens, session_id=session_id, temperature=temperature) for model in models]

    # Wait for all to complete
    responses = await asyncio.gather(*tasks)

    # Map models to their responses
    return {model: response for model, response in zip(models, responses)}




