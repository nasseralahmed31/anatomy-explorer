#!/usr/bin/env python3
"""Validate and merge version-1 anatomical landmark JSON documents.

Existing elements are preserved. Identical IDs with identical content are ignored;
conflicting IDs fail unless --replace-existing is explicitly supplied.
"""
import argparse
import copy
import json
import math
import os
import sys


SUPPORTED_SPACE = "gltf_y_up_meters"


def load_document(path):
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValueError(f"{path}: expected schema_version=1")
    elements = data.get("elements")
    if not isinstance(elements, list):
        raise ValueError(f"{path}: elements must be an array")
    return data


def validate_element(element, source):
    if not isinstance(element, dict):
        raise ValueError(f"{source}: each element must be an object")
    element_id = element.get("id")
    if not isinstance(element_id, str) or not element_id.strip():
        raise ValueError(f"{source}: every element needs a non-empty id")
    if element.get("coordinate_space") != SUPPORTED_SPACE:
        raise ValueError(f"{source}/{element_id}: unsupported coordinate_space")

    vertices = element.get("vertices")
    triangles = element.get("triangles")
    if not isinstance(vertices, list) or len(vertices) < 3:
        raise ValueError(f"{source}/{element_id}: vertices must contain at least 3 points")
    if not isinstance(triangles, list) or not triangles:
        raise ValueError(f"{source}/{element_id}: triangles must be a non-empty array")

    for index, vertex in enumerate(vertices):
        if not isinstance(vertex, list) or len(vertex) != 3:
            raise ValueError(f"{source}/{element_id}: vertex {index} must have 3 coordinates")
        for value in vertex:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{source}/{element_id}: vertex {index} contains a non-finite coordinate")

    for index, triangle in enumerate(triangles):
        if not isinstance(triangle, list) or len(triangle) != 3:
            raise ValueError(f"{source}/{element_id}: triangle {index} must have 3 indices")
        for vertex_index in triangle:
            if isinstance(vertex_index, bool) or not isinstance(vertex_index, int):
                raise ValueError(f"{source}/{element_id}: triangle {index} indices must be integers")
            if vertex_index < 0 or vertex_index >= len(vertices):
                raise ValueError(f"{source}/{element_id}: triangle {index} index is out of range")

    target_bone = element.get("target_bone")
    if not isinstance(target_bone, str) or not target_bone.strip():
        raise ValueError(f"{source}/{element_id}: target_bone is required")

    validation = element.get("validation", {})
    if validation:
        if validation.get("vertex_count", len(vertices)) != len(vertices):
            raise ValueError(f"{source}/{element_id}: validation vertex_count mismatch")
        if validation.get("triangle_count", len(triangles)) != len(triangles):
            raise ValueError(f"{source}/{element_id}: validation triangle_count mismatch")
    return element_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="Merged JSON destination")
    parser.add_argument("--replace-existing", action="store_true",
                        help="Replace an existing element when the same ID has different content")
    parser.add_argument("inputs", nargs="+", help="One or more version-1 landmark JSON files")
    args = parser.parse_args()

    output = os.path.abspath(args.output)
    merged = {"schema_version": 1, "coordinate_space": SUPPORTED_SPACE,
              "source": "merged anatomical landmark datasets", "elements": []}
    by_id = {}

    if os.path.exists(output):
        existing = load_document(output)
        for element in existing["elements"]:
            element_id = validate_element(element, output)
            if element_id in by_id:
                raise ValueError(f"{output}: duplicate existing element ID {element_id}")
            by_id[element_id] = copy.deepcopy(element)

    added = 0
    replaced = 0
    for input_path in args.inputs:
        document = load_document(input_path)
        for element in document["elements"]:
            element_id = validate_element(element, input_path)
            incoming = copy.deepcopy(element)
            if element_id in by_id:
                if by_id[element_id] == incoming:
                    continue
                if not args.replace_existing:
                    raise ValueError(
                        f"{input_path}: conflicting element ID {element_id}; "
                        "use --replace-existing only after reviewing the change"
                    )
                by_id[element_id] = incoming
                replaced += 1
            else:
                by_id[element_id] = incoming
                added += 1

    merged["elements"] = [by_id[key] for key in sorted(by_id)]
    merged["element_count"] = len(merged["elements"])
    os.makedirs(os.path.dirname(output), exist_ok=True)
    temporary = output + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(merged, handle, ensure_ascii=False, separators=(",", ":"))
    os.replace(temporary, output)

    print(f"Validated {len(merged['elements'])} elements; added={added}, replaced={replaced}")
    print(f"Output: {output}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
