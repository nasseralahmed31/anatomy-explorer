"""Export Z-Anatomy muscle origin/insertion surface patches as reviewable candidates.

Only meshes in the dedicated '2: Muscular insertions' collection are considered.
A patch is exported only when every evaluated vertex lies within 3 mm of its
parent bone/cartilage surface. This is a geometric filter, not proof of
anatomical correctness; candidates are not published to the live app here.
"""
import bpy
import json
import os
import re
from collections import Counter
from mathutils import Vector
from mathutils.bvhtree import BVHTree

OUTDIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "output"))
os.makedirs(OUTDIR, exist_ok=True)
DEPS = bpy.context.evaluated_depsgraph_get()
MAX_DISTANCE_M = 0.003
MIN_TRIANGLES = 1

def evaluated_world_mesh(obj):
    ev = obj.evaluated_get(DEPS)
    mesh = ev.to_mesh()
    if mesh is None:
        raise RuntimeError("Could not evaluate " + obj.name)
    mesh.calc_loop_triangles()
    vertices = [ev.matrix_world @ v.co for v in mesh.vertices]
    faces = [tuple(int(i) for i in tri.vertices) for tri in mesh.loop_triangles]
    return ev, mesh, vertices, faces

def slug(value):
    value = value.lower().replace(".l", "-left").replace(".r", "-right")
    value = value.replace(".el", "-insertion-left").replace(".er", "-insertion-right")
    value = value.replace(".ol", "-origin-left").replace(".or", "-origin-right")
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value

def main():
    collection = bpy.data.collections.get("2: Muscular insertions")
    if collection is None:
        raise RuntimeError("Missing collection: 2: Muscular insertions")

    tree_cache = {}
    results = []
    rejected = []
    total_triangles = 0

    objects = sorted((o for o in collection.objects if o.type == "MESH"), key=lambda o: o.name.lower())
    for obj in objects:
        parent = obj.parent
        if parent is None or parent.type != "MESH":
            rejected.append({"name": obj.name, "reason": "direct parent is not a mesh target"})
            continue

        target = parent
        try:
            if target.name not in tree_cache:
                tev, tm, tv, tf = evaluated_world_mesh(target)
                if not tf:
                    tev.to_mesh_clear()
                    raise RuntimeError("target has no triangles")
                tree_cache[target.name] = BVHTree.FromPolygons(tv, tf, all_triangles=True)
                tev.to_mesh_clear()
            tree = tree_cache[target.name]

            ev, mesh, vertices, faces = evaluated_world_mesh(obj)
            if len(vertices) < 3 or len(faces) < MIN_TRIANGLES:
                ev.to_mesh_clear()
                rejected.append({"name": obj.name, "reason": "insufficient surface geometry"})
                continue

            distances = []
            for point in vertices:
                hit = tree.find_nearest(point)
                if hit is None:
                    raise RuntimeError("nearest-surface query failed")
                distances.append(float((point - hit[0]).length))

            maximum = max(distances)
            median = sorted(distances)[len(distances) // 2]
            if maximum > MAX_DISTANCE_M:
                rejected.append({
                    "name": obj.name,
                    "target": target.name,
                    "reason": "patch vertices exceed 3 mm from parent surface",
                    "max_distance_mm": round(maximum * 1000, 3),
                    "median_distance_mm": round(median * 1000, 3),
                })
                ev.to_mesh_clear()
                continue

            vertices_app = [
                [round(float(v.x), 7), round(float(v.z), 7), round(float(-v.y), 7)]
                for v in vertices
            ]
            side = "left" if obj.name.endswith((".l", ".el", ".ol")) else (
                "right" if obj.name.endswith((".r", ".er", ".or")) else "midline"
            )
            results.append({
                "id": "muscle-attachment-" + slug(obj.name),
                "display_name": obj.name,
                "source_object": obj.name,
                "side": side,
                "target_bone": target.name,
                "coordinate_space": "gltf_y_up_meters",
                "vertices": vertices_app,
                "triangles": [list(face) for face in faces],
                "validation": {
                    "vertex_count": len(vertices),
                    "triangle_count": len(faces),
                    "min_distance_to_target_mm": round(min(distances) * 1000, 3),
                    "median_distance_to_target_mm": round(median * 1000, 3),
                    "max_distance_to_target_mm": round(maximum * 1000, 3),
                    "vertices_within_1mm": sum(d <= 0.001 for d in distances),
                    "vertices_within_3mm": sum(d <= MAX_DISTANCE_M for d in distances),
                },
                "status": "geometric_candidate_requires_anatomical_visual_review",
            })
            total_triangles += len(faces)
            ev.to_mesh_clear()
        except Exception as exc:
            rejected.append({"name": obj.name, "target": target.name, "reason": str(exc)})

    payload = {
        "schema_version": 1,
        "coordinate_space": "gltf_y_up_meters",
        "source": "Z-Anatomy / BodyParts3D Startup.blend",
        "purpose": "Bulk muscle origin/insertion surface candidates; not yet approved for live display",
        "acceptance_filter": {
            "collection": "2: Muscular insertions",
            "max_vertex_distance_to_direct_parent_surface_mm": 3.0,
            "note": "Geometric proximity does not independently prove anatomical labeling or boundary correctness."
        },
        "element_count": len(results),
        "elements": results,
    }
    with open(os.path.join(OUTDIR, "muscle-attachment-candidates.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    report = {
        "source_object_count": len(objects),
        "exported_candidate_count": len(results),
        "rejected_count": len(rejected),
        "exported_triangle_count": total_triangles,
        "rejection_reasons": dict(Counter(x["reason"] for x in rejected)),
        "rejected": rejected,
        "warning": "Candidates require anatomical visual review before publication."
    }
    with open(os.path.join(OUTDIR, "muscle-attachment-candidate-report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("MUSCLE ATTACHMENT CANDIDATES", len(results), "of", len(objects))
    print("REJECTED", len(rejected), "TRIANGLES", total_triangles)
    print("REJECTION REASONS", dict(Counter(x["reason"] for x in rejected)))

main()
