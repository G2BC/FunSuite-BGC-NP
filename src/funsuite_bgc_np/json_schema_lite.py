"""A validator for the JSON Schema subset ``resources/schema/final_report.schema.json`` uses (T623).

``jsonschema`` is not a declared dependency of the package, so the final report's schema is checked by this small function: the keywords ``type`` (one name or
a list), ``required``, ``properties``, ``items``, ``const``, ``enum``, ``pattern``, ``minimum``, ``minItems`` and ``$ref`` to ``#/$defs/<name>``. A keyword it
does not know raises, so a schema never claims a check this function does not make. :func:`validate` returns the problems as ``path: message`` lines (empty:
valid); it reads the instance and changes nothing.
"""

from __future__ import annotations

import re
from typing import Any

_TYPES: dict[str, Any] = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}
_KEYWORDS = frozenset({"$schema", "title", "description", "$defs", "$ref", "type", "required", "properties", "items", "const", "enum", "pattern", "minimum", "minItems"})


def validate(instance: Any, schema: dict[str, Any], *, root: dict[str, Any] | None = None, path: str = "$") -> list[str]:
    """The problems of ``instance`` against ``schema`` (``root``: the schema holding ``$defs``)."""
    root = schema if root is None else root
    unknown = set(schema) - _KEYWORDS
    if unknown:
        raise ValueError(f"json_schema_lite does not implement {sorted(unknown)} (at {path})")
    if "$ref" in schema:
        name = schema["$ref"].removeprefix("#/$defs/")
        if schema["$ref"] == name or name not in root.get("$defs", {}):
            raise ValueError(f"unresolved $ref {schema['$ref']!r} (at {path})")
        return validate(instance, root["$defs"][name], root=root, path=path)
    problems: list[str] = []
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_TYPES[name](instance) for name in names):
            return [f"{path}: expected {'|'.join(names)}, got {type(instance).__name__}"]
    if "const" in schema and instance != schema["const"]:
        problems.append(f"{path}: expected {schema['const']!r}, got {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        problems.append(f"{path}: {instance!r} is not one of {schema['enum']}")
    if "pattern" in schema and isinstance(instance, str) and re.search(schema["pattern"], instance) is None:
        problems.append(f"{path}: {instance!r} does not match {schema['pattern']!r}")
    if "minimum" in schema and _TYPES["number"](instance) and instance < schema["minimum"]:
        problems.append(f"{path}: {instance} is below {schema['minimum']}")
    if isinstance(instance, dict):
        problems += [f"{path}: missing {key!r}" for key in schema.get("required", []) if key not in instance]
        for key, sub in schema.get("properties", {}).items():
            if key in instance:
                problems += validate(instance[key], sub, root=root, path=f"{path}.{key}")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            problems.append(f"{path}: fewer than {schema['minItems']} items")
        if "items" in schema:
            for index, item in enumerate(instance):
                problems += validate(item, schema["items"], root=root, path=f"{path}[{index}]")
    return problems
