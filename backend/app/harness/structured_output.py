"""Structured output parsing and Pydantic + JSON Schema validation."""

from __future__ import annotations

import json
import re
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.I)


def build_json_instruction(schema: dict[str, Any] | type[BaseModel]) -> str:
    """Render concise system instructions enforcing valid JSON matching a schema."""
    json_schema = schema.model_json_schema() if isinstance(schema, type) and issubclass(schema, BaseModel) else schema
    compact = json.dumps(json_schema, separators=(",", ":"))
    return (
        "Respond ONLY with a valid JSON object matching this JSON Schema. "
        "Do not include markdown commentary or text outside the JSON.\n"
        f"Schema: {compact}"
    )


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Extract and parse a JSON object from raw LLM output (handles markdown fences)."""
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Empty response cannot be parsed as JSON.")

    candidates: list[str] = [text]
    for match in _CODE_FENCE_RE.finditer(text):
        candidates.insert(0, match.group(1).strip())

    # Fallback: slice from first '{' to last '}'
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidates.append(text[first_brace : last_brace + 1])

    last_error: Exception | None = None
    for cand in candidates:
        try:
            parsed = json.loads(cand)
            if isinstance(parsed, dict):
                return parsed
        except Exception as exc:
            last_error = exc
    raise ValueError(f"Could not parse valid JSON object: {last_error or 'no object found'}")


def validate_against_model(raw_text: str, model_cls: type[T]) -> tuple[T | None, str | None]:
    """Parse raw text and validate against a Pydantic model."""
    try:
        data = extract_json_object(raw_text)
        return model_cls.model_validate(data), None
    except (ValueError, ValidationError) as exc:
        return None, str(exc)


def validate_against_schema(raw_text: str, schema: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """Lightweight JSON Schema validator checking object type, required keys, and primitive types."""
    try:
        data = extract_json_object(raw_text)
    except ValueError as exc:
        return None, str(exc)

    if schema.get("type") == "object" and not isinstance(data, dict):
        return None, "Expected top-level JSON object."

    required = schema.get("required") or []
    missing = [k for k in required if k not in data]
    if missing:
        return None, f"Missing required keys: {', '.join(missing)}"

    props = schema.get("properties") or {}
    type_map: dict[str, tuple[type, ...]] = {
        "string": (str,),
        "integer": (int,),
        "number": (int, float),
        "boolean": (bool,),
        "array": (list,),
        "object": (dict,),
    }
    for key, spec in props.items():
        if key not in data or not isinstance(spec, dict):
            continue
        expected = spec.get("type")
        py_types = type_map.get(str(expected))
        val = data[key]
        if py_types:
            # Exclude bool when checking int/number
            if expected in ("integer", "number") and isinstance(val, bool):
                return None, f"Field '{key}' must be {expected}, got boolean."
            if not isinstance(val, py_types):
                return None, f"Field '{key}' must be {expected}, got {type(val).__name__}."

    return data, None
