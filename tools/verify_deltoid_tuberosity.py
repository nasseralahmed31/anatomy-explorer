# Geometric validation: compare original landmark mesh vertices to the humerus surface.
import bpy
import json
import os
from pathlib import Path
from mathutils.bvhtree import BVHTree

def world_mesh(obj, depsgraph):
    ev = obj.evaluated_get(depsgraph)
    mesh = ev.to_mesh()
    try:
        verts = [obj.matrix_world @ v.co for v in mesh.vertices]
        faces = [list(p.vertices) for p in mesh.polygons if len(p.vertices) >= 3]
        return verts, faces
    finally:
        ev.to_mesh_clear()

depsgraph = bpy.context.evaluated_depsgraph_get()
humeri = [o for o in bpy.data.objects if "humerus" in o.name.lower() and o.type == "MESH"]
markers = [bpy.data.objects.get("Deltoid tuberosity.i"), bpy.data.objects.get("Deltoid tuberosity.j")]
result = {"humerus_objects": [o.name for o in humeri], "markers": []}

for marker in markers:
    if marker is None:
        continue
    points = [marker.matrix_world @ v.co for v in marker.data.vertices]
    item = {
        "name": marker.name,
        "vertex_count": len(points),
        "face_count": len(marker.data.polygons),
        "world_bounds": {
            "min": [float(min(p[i] for p in points)) for i in range(3)],
            "max": [float(max(p[i] for p in points)) for i in range(3)]
        },
        "nearest_humerus": []
    }
    for humerus in humeri:
        verts, faces = world_mesh(humerus, depsgraph)
        if not verts or not faces:
            continue
        tree = BVHTree.FromPolygons(verts, faces, all_triangles=False)
        distances = []
        for point in points:
            hit = tree.find_nearest(point)
            if hit:
                distances.append(float(hit[3]))
        if distances:
            item["nearest_humerus"].append({
                "object": humerus.name,
                "vertex_distances_m": distances,
                "min_distance_m": min(distances),
                "mean_distance_m": sum(distances) / len(distances),
                "max_distance_m": max(distances)
            })
    item["nearest_humerus"].sort(key=lambda x: x["mean_distance_m"])
    result["markers"].append(item)

out = Path(os.environ["GITHUB_WORKSPACE"]) / "output" / "deltoid-tuberosity-verification.json"
out.write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
