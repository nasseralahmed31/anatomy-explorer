import bpy
import json
import os
from pathlib import Path
from mathutils import Vector

KEYWORDS = (
    "deltoid", "tuberos", "acromion", "insertion", "epicondyle",
    "trochanter", "tubercle", "condyle", "malleolus", "spine",
    "fossa", "crest", "process", "foramen", "notch"
)

def world_bounds(obj):
    corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    return {
        "min": [float(min(v[i] for v in corners)) for i in range(3)],
        "max": [float(max(v[i] for v in corners)) for i in range(3)]
    }

results = []
for obj in bpy.data.objects:
    name = obj.name
    if not any(key in name.lower() for key in KEYWORDS):
        continue
    results.append({
        "name": name,
        "type": obj.type,
        "collections": sorted(c.name for c in obj.users_collection),
        "location_world": [float(v) for v in obj.matrix_world.translation],
        "dimensions_world": [float(v) for v in obj.dimensions],
        "bounds_world": world_bounds(obj) if obj.type in {"MESH", "CURVE", "FONT", "SURFACE"} else None,
        "hide_viewport": bool(obj.hide_viewport),
        "hide_render": bool(obj.hide_render)
    })

results.sort(key=lambda item: item["name"].lower())
output = {
    "source_blend": bpy.data.filepath,
    "object_count": len(bpy.data.objects),
    "matched_count": len(results),
    "matches": results
}

out_path = Path(os.environ["GITHUB_WORKSPACE"]) / "output" / "landmarks-inspection.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Landmark inspection: {len(results)} matches -> {out_path}")
