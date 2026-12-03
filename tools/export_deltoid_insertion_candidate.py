"""Export deltoid insertion-area patches in the app's GLB coordinate space."""
import json
import os
import bpy
from mathutils.bvhtree import BVHTree

OUTDIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "output"))
os.makedirs(OUTDIR, exist_ok=True)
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
    vertices = [ev.matrix_world @ v.co for v in mesh.vertices]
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
    # Blender Z-up -> glTF Y-up, same basis conversion used by the source GLB exporter.
    app_vertices = [[round(float(v.x), 7), round(float(v.z), 7), round(float(-v.y), 7)] for v in vertices]
    result = {
        "id": "deltoid-muscle-insertion-" + side,
        "display_name": "Deltoid muscle insertion footprint",
        "source_object": name,
        "side": side,
        "target_bone": humerus_name,
        "coordinate_space": "gltf_y_up_meters",
        "vertices": app_vertices,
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
    "note": "Insertion-area patches; not the named deltoid tuberosity until anatomically confirmed.",
    "elements": patches,
}
with open(os.path.join(OUTDIR, "deltoid-insertion-candidate.json"), "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
print("EXPORTED DELTOID INSERTION CANDIDATES")
for p in patches:
    print(p["id"], p["validation"])
print("OUTPUT", OUTDIR)
