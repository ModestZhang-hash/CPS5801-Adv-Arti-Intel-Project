import json
import re


SUPPORTED_KEYWORDS = frozenset({
    "$schema",
    "type",
    "required",
    "additionalProperties",
    "properties",
    "items",
    "enum",
    "const",
    "oneOf",
    "allOf",
    "minItems",
    "uniqueItems",
    "pattern",
    "minLength",
    "minimum",
})


class UnsupportedSchemaKeyword(ValueError):
    pass


def assert_supported_schema(schema: dict) -> None:
    if not isinstance(schema, dict):
        raise TypeError("SCHEMA_MUST_BE_OBJECT")
    for keyword, value in schema.items():
        if keyword not in SUPPORTED_KEYWORDS:
            raise UnsupportedSchemaKeyword(keyword)
        if keyword == "properties":
            if not isinstance(value, dict):
                raise TypeError("PROPERTIES_MUST_BE_OBJECT")
            for child in value.values():
                assert_supported_schema(child)
        elif keyword == "items":
            assert_supported_schema(value)
        elif keyword in {"oneOf", "allOf"}:
            if not isinstance(value, list):
                raise TypeError(f"{keyword}_MUST_BE_ARRAY")
            for child in value:
                assert_supported_schema(child)


def _type_matches(instance: object, expected: str) -> bool:
    return {
        "object": isinstance(instance, dict),
        "array": isinstance(instance, list),
        "string": isinstance(instance, str),
        "integer": isinstance(instance, int) and not isinstance(instance, bool),
        "number": isinstance(instance, (int, float)) and not isinstance(instance, bool),
        "boolean": isinstance(instance, bool),
        "null": instance is None,
    }.get(expected, False)


def _validate(instance: object, schema: dict, path: str) -> list[str]:
    errors: list[str] = []
    expected = schema.get("type")
    if expected is not None:
        choices = expected if isinstance(expected, list) else [expected]
        if not any(_type_matches(instance, choice) for choice in choices):
            return [f"{path}: expected type {expected}"]
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value not in enum")
    if isinstance(instance, dict):
        properties = schema.get("properties", {})
        for required in schema.get("required", []):
            if required not in instance:
                errors.append(f"{path}.{required}: required property missing")
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in properties:
                    errors.append(f"{path}.{key}: additional property forbidden")
        for key, child_schema in properties.items():
            if key in instance:
                errors.extend(_validate(instance[key], child_schema, f"{path}.{key}"))
    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0):
            errors.append(f"{path}: minItems violated")
        if schema.get("uniqueItems"):
            encoded = [json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")) for item in instance]
            if len(encoded) != len(set(encoded)):
                errors.append(f"{path}: uniqueItems violated")
        if "items" in schema:
            for index, item in enumerate(instance):
                errors.extend(_validate(item, schema["items"], f"{path}[{index}]"))
    if isinstance(instance, str):
        if len(instance) < schema.get("minLength", 0):
            errors.append(f"{path}: minLength violated")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            errors.append(f"{path}: pattern mismatch")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: minimum violated")
    if "allOf" in schema:
        for child in schema["allOf"]:
            errors.extend(_validate(instance, child, path))
    if "oneOf" in schema:
        matches = sum(not _validate(instance, child, path) for child in schema["oneOf"])
        if matches != 1:
            errors.append(f"{path}: oneOf matched {matches} branches")
    return errors


def validate_instance(instance: object, schema: dict) -> list[str]:
    assert_supported_schema(schema)
    return _validate(instance, schema, "$")

