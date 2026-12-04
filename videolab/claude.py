"""One structured-output call to Claude, shared by the story and tech planners."""
from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel

M = TypeVar("M", bound=BaseModel)


def structured(cfg: dict, system: str, user: str, model: type[M], log=print, what: str = "plan") -> M | None:
    """Claude first; if Claude can't answer (no key, no credit, an error), the free Gemini keys in .env."""
    out = _claude_structured(cfg, system, user, model, log, what)
    if out is not None:
        return out
    from .llm import gemini_keys, json_long
    if not gemini_keys():
        return None
    log(f"  writing the {what} with Gemini instead (free keys)…")
    out = json_long(system, user, model, log=log)
    if out is None:
        log(f"  ! Gemini couldn't write the {what} either")
    return out


def _claude_structured(cfg: dict, system: str, user: str, model: type[M], log=print, what: str = "plan") -> M | None:
    """Ask Claude for JSON matching `model`. Returns None (after logging why) on any failure,
    so callers can fall back to a local path."""
    import anthropic
    from anthropic import transform_schema

    import os
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        from .llm import _dotenv
        k = _dotenv().get("ANTHROPIC_API_KEY") or _dotenv().get("ANTHROPIC_KEY")   # .env (never printed)
        if k:
            os.environ["ANTHROPIC_API_KEY"] = k
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        log(f"  ! Claude: no API key found (ANTHROPIC_KEY in .env or ANTHROPIC_API_KEY) — can't write the {what} with AI")
        return None
    client = anthropic.Anthropic()
    try:
        with client.beta.messages.stream(
            model=cfg["ai"]["model"],
            max_tokens=32000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={
                "effort": cfg["ai"]["effort"],
                "format": {"type": "json_schema", "schema": transform_schema(model)},
            },
            system=system,
            messages=[{"role": "user", "content": user}],
        ) as stream:
            msg = stream.get_final_message()
    except anthropic.AuthenticationError:
        log(f"  ! Claude: no valid API key (set ANTHROPIC_API_KEY) — can't write the {what} with AI")
        return None
    except anthropic.RateLimitError:
        log(f"  ! Claude: rate limited — try again in a minute")
        return None
    except anthropic.APIStatusError as e:
        log(f"  ! Claude API error {e.status_code}: {e.message}")
        return None
    except anthropic.APIConnectionError:
        log("  ! Claude: network error")
        return None
    if msg.stop_reason in ("refusal", "max_tokens"):
        log(f"  ! Claude stopped ({msg.stop_reason})")
        return None
    text = next((b.text for b in msg.content if b.type == "text"), "")
    try:
        result = model.model_validate_json(text)
    except ValueError as e:
        log(f"  ! Claude returned an invalid {what} ({e})")
        return None
    log(f"  Claude {what} ready ({msg.usage.input_tokens} in / {msg.usage.output_tokens} out tokens)")
    return result
