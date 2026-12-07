"""Claude calls with structured outputs and an on-disk cache. Returns None when Claude is unavailable."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import TypeVar

import anthropic
from pydantic import BaseModel

MODEL = os.environ.get("DELTA_MODEL", "claude-opus-5-5")
CACHE_DIR = Path(os.environ.get("DELTA_CACHE", Path(__file__).resolve().parent.parent / ".cache" / "llm"))

T = TypeVar("T", bound=BaseModel)
_warned = False


def ask(system: str, prompt: str, schema: type[T], effort: str = "medium") -> T | None:
    """One structured call. Cached by model, prompt and schema so reruns are reproducible and free."""
    key = json.dumps([MODEL, system, prompt, schema.model_json_schema(), effort], sort_keys=True)
    path = CACHE_DIR / f"{hashlib.sha256(key.encode()).hexdigest()}.json"
    if path.exists():
        return schema.model_validate_json(path.read_text(encoding="utf-8"))
    try:
        response = anthropic.Anthropic().beta.messages.parse(
            model=MODEL,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_format=schema,
            output_config={"effort": effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    # TypeError is what the SDK raises when no credentials are configured at all.
    except (anthropic.AnthropicError, TypeError) as exc:
        _warn(f"Claude unavailable ({type(exc).__name__}); showing retrieval scores only.")
        return None
    if response.stop_reason == "refusal" or response.parsed_output is None:
        _warn(f"Claude returned no answer (stop reason: {response.stop_reason}); showing retrieval scores only.")
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(response.parsed_output.model_dump_json(), encoding="utf-8")
    return response.parsed_output


def _warn(message: str) -> None:
    global _warned
    if not _warned:
        print(message, file=sys.stderr)
        _warned = True
