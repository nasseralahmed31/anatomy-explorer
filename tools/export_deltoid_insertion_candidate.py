"""Export verified Z-Anatomy muscle insertion patches as JSON and aligned GLB."""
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
    "note": "Insertion-area patches; not the named deltoid tuberosity until anatomically confirmed.",
    "elements": patches,
}
with open(os.path.join(OUTDIR, "deltoid-insertion-candidate.json"), "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

# Build a standalone overlay GLB from the exact same world-space vertices.
# Export with the same Blender-to-glTF Y-up conversion used for the anatomy GLBs.
collection = bpy.data.collections.new("deltoid_insertion_overlay")
bpy.context.scene.collection.children.link(collection)
mat = bpy.data.materials.new("Deltoid insertion highlight")
mat.diffuse_color = (1.0, 0.24, 0.035, 1.0)
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
if bsdf:
    bsdf.inputs["Base Color"].default_value = (1.0, 0.12, 0.015, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.48

overlay_objects = []
for item in patches:
    mesh = bpy.data.meshes.new(item["id"])
    mesh.from_pydata(item["vertices"], [], item["triangles"])
    mesh.materials.append(mat)
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new(item["id"], mesh)
    collection.objects.link(obj)
    overlay_objects.append(obj)

bpy.ops.object.select_all(action="DESELECT")
for obj in overlay_objects:
    obj.select_set(True)
bpy.context.view_layer.objects.active = overlay_objects[0]
bpy.ops.export_scene.gltf(
    filepath=os.path.join(OUTDIR, "deltoid-insertion-overlay.glb"),
    export_format="GLB",
    use_selection=True,
    export_yup=True,
    export_apply=False,
    export_texcoords=False,
    export_normals=True,
    export_materials="EXPORT",
    export_extras=False,
    export_animations=False,
    export_skins=False,
    export_morph=False,
)
print("EXPORTED DELTOID INSERTION CANDIDATES")
for p in patches:
    print(p["id"], p["validation"])
print("OUTPUT", OUTDIR)
