"""Run in Blender before -a. No saved preferences or scene edits."""

import bpy

scene = bpy.context.scene
if (scene.frame_start, scene.frame_end, scene.render.fps) != (1, 660, 30):
    raise RuntimeError("Expected the 660-frame TRAIL 407 R1 scene at 30 fps.")
if len([o for o in scene.objects if "STEP solid index" in o]) != 245:
    raise RuntimeError("Expected 245 imported STEP solids.")
for side in ("T", "B"):
    image = bpy.data.images.get("T_Trail407_" + side)
    if image is None or not image.packed_file:
        raise RuntimeError(f"Missing packed PCB texture for side {side}.")

# A background Blender session can have CPU-only defaults even when the
# project was saved with GPU rendering enabled. Select the backend explicitly.
prefs = bpy.context.preferences.addons["cycles"].preferences
optix = []
if "OPTIX" in {item[0] for item in prefs.get_device_types(bpy.context)}:
    prefs.compute_device_type = "OPTIX"
    prefs.refresh_devices()
    optix = [d for d in prefs.devices if d.type == "OPTIX"]
if optix:
    for device in prefs.devices:
        device.use = device.type == "OPTIX"
    scene.cycles.device = "GPU"
    scene.cycles.denoiser = "OPTIX"
    print("TRAIL 407 | OptiX:", ", ".join(d.name for d in optix), flush=True)
else:
    scene.cycles.device = "CPU"
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    print("TRAIL 407 | OptiX unavailable, using CPU and OpenImageDenoise", flush=True)
