import bpy
import os
from mathutils import Vector

OUT = os.path.join(os.environ.get("GITHUB_WORKSPACE", "/tmp"), "output")
os.makedirs(OUT, exist_ok=True)

scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x = 1200
scene.render.resolution_y = 1200
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
scene.display.render_aa = "16"
scene.display.shading.light = "STUDIO"
scene.display.shading.studio_light = "paint.sl"
scene.display.shading.color_type = "MATERIAL"
scene.display.shading.show_shadows = True
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = "WORLD"
scene.display.shading.cavity_ridge_factor = 1.2
scene.display.shading.cavity_valley_factor = 1.0
scene.world.color = (0.035, 0.035, 0.035)

# Hide the rest of the anatomy so the bone/attachment interface is unambiguous.
for collection in bpy.data.collections:
    collection.hide_render = False
for obj in bpy.data.objects:
    obj.hide_render = True

camera_data = bpy.data.cameras.new("Landmark inspection camera")
camera = bpy.data.objects.new("Landmark inspection camera", camera_data)
scene.collection.objects.link(camera)
camera_data.type = "ORTHO"
camera_data.ortho_scale = 0.17
camera_data.lens = 50
camera_data.dof.use_dof = False
scene.camera = camera

orange = bpy.data.materials.new("Deltoid insertion pilot - orange")
orange.diffuse_color = (1.0, 0.12, 0.015, 1.0)

def render_side(side, bone_name, patch_name):
    bone = bpy.data.objects.get(bone_name)
    patch = bpy.data.objects.get(patch_name)
    if bone is None or patch is None:
        raise RuntimeError(f"Missing source objects: {bone_name}, {patch_name}")
    bone.hide_render = False
    patch.hide_render = False

    patch.data.materials.clear()
    patch.data.materials.append(orange)
    for polygon in patch.data.polygons:
        polygon.material_index = 0

    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = patch.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    matrix = evaluated.matrix_world
    normal_matrix = matrix.to_3x3().inverted().transposed()

    mesh.calc_loop_triangles()
    points = [matrix @ vertex.co for vertex in mesh.vertices]
    center = sum(points, Vector()) / max(1, len(points))
    normal = Vector()
    for triangle in mesh.loop_triangles:
        a, b, c = (points[index] for index in triangle.vertices)
        face_normal = (b - a).cross(c - a)
        normal += face_normal
    evaluated.to_mesh_clear()

    if normal.length < 1e-8:
        raise RuntimeError(f"Could not calculate insertion normal for {patch_name}")
    normal.normalize()
    if normal.x * center.x < 0:
        normal.negate()

    target = center
    camera.location = center + normal * 0.42
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.ortho_scale = 0.17
    bpy.context.view_layer.update()

    scene.render.filepath = os.path.join(OUT, f"deltoid-insertion-{side}.png")
    bpy.ops.render.render(write_still=True)
    print(f"Rendered {side}: center={tuple(round(v, 5) for v in center)}, normal={tuple(round(v, 4) for v in normal)}")

render_side("left", "Humerus.l", "Deltoid muscle.el")
render_side("right", "Humerus.r", "Deltoid muscle.er")
