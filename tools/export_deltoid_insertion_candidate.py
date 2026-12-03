"""Export verified Z-Anatomy muscle insertion patches as landmark-import candidates.

This deliberately exports only the deltoid pilot. Coordinates remain in original
Z-Anatomy world space (metres); the app must apply the same body transform as its GLBs.
The output is a candidate footprint, not a claim that the footprint equals a named
bony landmark such as the deltoid tuberosity.
"""
import json
import os

import bpy
from mathutils.bvhtree import BVHTree
from mathutils import Vector

OUT = os.path.join(os.path.dirname(__file__), "..", "output", "deltoid-insertion-candidate.json")
os.makedirs(os.path.dirname(OUT), exist_ok=True)

SCENES = bpy.context.scene
DEPS = bpy.context.evaluated_depsgraph_get()

def find_mesh(name):
    obj = bpy.data.objects.get(name)
    if obj is None or obj.type != "MESH":
        raise RuntimeError(f"Required source mesh not found: {name}")
    return obj

def evaluated_world_mesh(obj):
    ev = obj.evaluated_get(DEPS)
    mesh = ev.to_mesh()
    if mesh is None:
        raise RuntimeError(f"Could not evaluate mesh: {obj.name}")
    mesh.calc_loop_triangles()
    matrix = ev.matrix_world.copy()
    vertices = [matrix @ v.co for v in mesh.vertices]
    faces = [tuple(t.vertices) for t in mesh.loop_triangles]
    return ev, mesh, vertices, faces

def surface_tree(obj):
    ev, mesh, vertices, faces = evaluated_world_mesh(obj)
    tree = BVHTree.FromPolygons(vertices, faces, all_triangles=True)
    ev.to_mesh_clear()
    return tree

def export_patch(name, side, humerus_name):
    obj = find_mesh(name)
    ev, mesh, vertices, faces = evaluated_world_mesh(obj)
    tree = surface_tree(find_mesh(humerus_name))
    distances = []
    for point in vertices:
        hit = tree.find_nearest(point)
        if hit is None:
            raise RuntimeError(f"No nearest surface point for {name}")
        distances.append(float((point - hit[0]).length))
    result = {
        "id": "deltoid-muscle-insertion-" + side,
        "display_name": "Deltoid muscle insertion footprint",
        "source_object": name,
        "side": side,
        "target_bone": humerus_name,
        "coordinate_space": "zanatomy_world_meters",
        "vertices": [[round(float(c), 7) for c in v] for v in vertices],
        "triangles": [list(map(int, f)) for f in faces],
        "validation": {
            "vertex_count": len(vertices),
            "triangle_count": len(faces),
            "min_distance_to_bone_mm": round(min(distances) * 1000, 3),
            "median_distance_to_bone_mm": round(sorted(distances)[len(distances)//2] * 1000, 3),
            "max_distance_to_bone_mm": round(max(distances) * 1000, 3),
            "vertices_within_1mm": sum(d <= 0.001 for d in distances),
            "vertices_within_3mm": sum(d <= 0.003 for d in distances),
        },
        "status": "candidate_requires_visual_review",
    }
    ev.to_mesh_clear()
    return result

patches = [
    export_patch("Deltoid muscle.el", "left", "Humerus.l"),
    export_patch("Deltoid muscle.er", "right", "Humerus.r"),
]

payload = {
    "schema_version": 1,
    "source": "Z-Anatomy / BodyParts3D Startup.blend",
    "purpose": "Pilot import of deltoid muscle insertion footprints",
    "note": "These are insertion-area surface patches. Do not relabel them as the deltoid tuberosity without anatomical visual confirmation.",
    "elements": patches,
}

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
print("EXPORTED DELTOID INSERTION CANDIDATES")
for p in patches:
    print(p["id"], p["validation"])
print("OUTPUT", OUT)
