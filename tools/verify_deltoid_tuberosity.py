# Inspect the actual source landmark geometry and its relationship to humerus meshes.
import bpy, json, os
from pathlib import Path
from mathutils.bvhtree import BVHTree

def vec(v):
    return [float(x) for x in v]

def evaluated_world_mesh(obj, depsgraph):
    ev = obj.evaluated_get(depsgraph)
    mesh = ev.to_mesh()
    try:
        matrix = ev.matrix_world.copy()
        verts = [matrix @ v.co for v in mesh.vertices]
        faces = [list(p.vertices) for p in mesh.polygons if len(p.vertices) >= 3]
        return verts, faces
    finally:
        ev.to_mesh_clear()

depsgraph = bpy.context.evaluated_depsgraph_get()
humeri = [o for o in bpy.data.objects if "humerus" in o.name.lower() and o.type == "MESH"]
markers = [bpy.data.objects.get("Deltoid tuberosity.i"), bpy.data.objects.get("Deltoid tuberosity.j")]
result = {
    "source": bpy.data.filepath,
    "humerus_objects": [o.name for o in humeri],
    "markers": []
}

trees = {}
for h in humeri:
    verts, faces = evaluated_world_mesh(h, depsgraph)
    if verts and faces:
        trees[h.name] = BVHTree.FromPolygons(verts, faces, all_triangles=False)

for marker in markers:
    if marker is None:
        continue
    matrix = marker.matrix_world.copy()
    local_points = [v.co.copy() for v in marker.data.vertices]
    world_points = [matrix @ p for p in local_points]
    item = {
        "name": marker.name,
        "type": marker.type,
        "parent": marker.parent.name if marker.parent else None,
        "collections": [c.name for c in marker.users_collection],
        "vertex_count": len(local_points),
        "face_count": len(marker.data.polygons),
        "edge_count": len(marker.data.edges),
        "origin_world": vec(matrix.translation),
        "local_vertices": [vec(p) for p in local_points],
        "world_vertices": [vec(p) for p in world_points],
        "distances_to_humerus_surfaces": []
    }
    for hname, tree in trees.items():
        d = []
        projections = []
        for p in world_points:
            hit = tree.find_nearest(p)
            if hit:
                projections.append(vec(hit[0]))
                d.append(float(hit[3]))
        if d:
            item["distances_to_humerus_surfaces"].append({
                "humerus": hname,
                "per_vertex_distance_m": d,
                "nearest_surface_points_world": projections,
                "min_distance_m": min(d),
                "mean_distance_m": sum(d) / len(d),
                "max_distance_m": max(d)
            })
    item["distances_to_humerus_surfaces"].sort(key=lambda x: x["mean_distance_m"])
    result["markers"].append(item)

out = Path(os.environ["GITHUB_WORKSPACE"]) / "output" / "deltoid-tuberosity-verification.json"
out.write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))

# Detailed coordinate and nearest-surface report.
