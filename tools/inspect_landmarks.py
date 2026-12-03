"""Build a broad inventory of anatomical landmark annotations in Z-Anatomy.

This is discovery only: it never publishes geometry as an accepted landmark.
"""
import bpy
import json
import os
from pathlib import Path
from mathutils import Vector

NAME_KEYWORDS = (
    "tuberos", "tuberc", "acromion", "insertion", "origin", "epicondyle",
    "trochanter", "condyle", "malleolus", "spine", "fossa", "crest",
    "process", "foramen", "notch", "groove", "sulcus", "canal",
    "meatus", "facet", "linea", "head of", "neck of", "attachment",
    "ligament", "tendon", "landmark", "prominence", "eminence",
)
COLLECTION_KEYWORDS = ("insertion", "origin", "landmark", "attachment")


def world_bounds(obj):
    corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    return {
        "min": [float(min(v[i] for v in corners)) for i in range(3)],
        "max": [float(max(v[i] for v in corners)) for i in range(3)]
    }


def parent_chain(obj):
    chain = []
    parent = obj.parent
    while parent and len(chain) < 8:
        chain.append(parent.name)
        parent = parent.parent
    return chain


results = []
for obj in bpy.data.objects:
    collections = sorted(c.name for c in obj.users_collection)
    name_match = any(key in obj.name.lower() for key in NAME_KEYWORDS)
    collection_match = any(
        key in collection.lower()
        for collection in collections
        for key in COLLECTION_KEYWORDS
    )
    if not (name_match or collection_match):
        continue

    mesh_stats = None
    if obj.type == "MESH":
        mesh_stats = {
            "vertices": len(obj.data.vertices),
            "edges": len(obj.data.edges),
            "polygons": len(obj.data.polygons),
            "triangles": sum(max(0, len(poly.vertices) - 2) for poly in obj.data.polygons),
        }

    results.append({
        "name": obj.name,
        "type": obj.type,
        "collections": collections,
        "parent_chain": parent_chain(obj),
        "location_world": [float(v) for v in obj.matrix_world.translation],
        "dimensions_world": [float(v) for v in obj.dimensions],
        "bounds_world": world_bounds(obj) if obj.type in {"MESH", "CURVE", "FONT", "SURFACE"} else None,
        "mesh_stats": mesh_stats,
        "materials": [m.name for m in obj.data.materials if m] if hasattr(obj.data, "materials") else [],
        "hide_viewport": bool(obj.hide_viewport),
        "hide_render": bool(obj.hide_render),
        "name_keyword_match": name_match,
        "collection_keyword_match": collection_match,
    })

results.sort(key=lambda item: (item["type"], item["name"].lower()))
output = {
    "source_blend": bpy.data.filepath,
    "object_count": len(bpy.data.objects),
    "matched_count": len(results),
    "matches": results,
    "warning": "Discovery inventory only. Mesh presence and proximity do not establish anatomical correctness."
}

out_path = Path(os.environ["GITHUB_WORKSPACE"]) / "output" / "landmarks-inspection.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Anatomical landmark inventory: {len(results)} candidates from {len(bpy.data.objects)} objects -> {out_path}")
