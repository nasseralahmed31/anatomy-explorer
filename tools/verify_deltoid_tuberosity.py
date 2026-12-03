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

# Inspect the actual deltoid insertion meshes from the source's "Muscular insertions"
# collection. Their proximity to the humerus is evidence to review, not by itself proof
# that a particular vertex is the deltoid tuberosity.
insertion_objects = [
    o for o in bpy.data.objects
    if o.type == "MESH"
    and "deltoid" in o.name.lower()
    and "muscle" in o.name.lower()
]
insertion_report = []
for obj in insertion_objects:
    verts, faces = evaluated_world_mesh(obj, depsgraph)
    nearest = []
    for hname, tree in trees.items():
        distances = []
        hit_points = []
        for p in verts:
            hit = tree.find_nearest(p)
            if hit:
                distances.append(float(hit[3]))
                hit_points.append(vec(hit[0]))
        if distances:
            ordered = sorted(distances)
            nearest.append({
                "humerus": hname,
                "vertex_count": len(verts),
                "face_count": len(faces),
                "min_distance_m": min(distances),
                "median_distance_m": ordered[len(ordered)//2],
                "mean_distance_m": sum(distances)/len(distances),
                "vertices_within_1mm": sum(d <= 0.001 for d in distances),
                "vertices_within_3mm": sum(d <= 0.003 for d in distances),
                "closest_humerus_points_world": hit_points[:8]
            })
    insertion_report.append({
        "name": obj.name,
        "collections": sorted(c.name for c in obj.users_collection),
        "vertex_count": len(verts),
        "face_count": len(faces),
        "bounds_world": {
            "min": [float(min(v[i] for v in verts)) for i in range(3)] if verts else None,
            "max": [float(max(v[i] for v in verts)) for i in range(3)] if verts else None
        },
        "nearest_humerus_surfaces": sorted(nearest, key=lambda x: x["mean_distance_m"])
    })
result["deltoid_insertion_meshes"] = insertion_report
out.write_text(json.dumps(result, indent=2), encoding="utf-8")
print("DELT0ID INSERTION MESH ANALYSIS")
print(json.dumps(insertion_report, indent=2))
