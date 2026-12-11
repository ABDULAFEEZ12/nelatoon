"""Runs INSIDE Blender. Pick the Cycles render device (NVIDIA GPU or CPU).

Used by build_scene.py's `frames` mode (the Kaggle / GPU worker path) and by
kaggle/blender_gpu_check.py. The local preview path (`render` mode) does not
call this, so laptop renders are unchanged.

    info = configure(scene, device="GPU", backends=("CUDA", "OPTIX"), require=False)

`info` is a plain dict (JSON-safe) describing what was found and what was chosen.
"""
import bpy


def _cycles_prefs():
    addon = bpy.context.preferences.addons.get("cycles")
    return addon.preferences if addon else None


def _refresh(prefs):
    if hasattr(prefs, "refresh_devices"):
        prefs.refresh_devices()
    else:  # older API
        prefs.get_devices()


def list_devices(backends=("CUDA", "OPTIX")):
    """{backend: [device names]} for every backend Blender can enumerate here."""
    prefs = _cycles_prefs()
    found = {}
    if prefs is None:
        return found
    previous = prefs.compute_device_type
    for backend in backends:
        try:
            prefs.compute_device_type = backend
        except TypeError:  # backend not compiled into this Blender
            found[backend] = None
            continue
        _refresh(prefs)
        found[backend] = [d.name for d in prefs.devices if d.type == backend]
    try:
        prefs.compute_device_type = previous
    except TypeError:
        pass
    return found


def configure(scene, device="GPU", backends=("CUDA", "OPTIX"), require=False, gpu_limit=None):
    """Set scene.cycles.device. Tries each GPU backend in order; falls back to CPU unless require."""
    info = {"requested": device, "backends_tried": list(backends), "cycles": "cycles" in bpy.context.preferences.addons,
            "available": {}, "backend": None, "gpus": [], "device": "CPU"}
    prefs = _cycles_prefs()
    if prefs is None:
        if require:
            raise RuntimeError("Cycles add-on is not available in this Blender build")
        return info
    if str(device).upper() == "GPU":
        for backend in backends:
            try:
                prefs.compute_device_type = backend
            except TypeError:
                info["available"][backend] = None
                continue
            _refresh(prefs)
            gpus = [d for d in prefs.devices if d.type == backend]
            info["available"][backend] = [d.name for d in gpus]
            if not gpus:
                continue
            use = gpus[:gpu_limit] if gpu_limit else gpus      # gpu_limit: benchmark 1 vs all GPUs
            chosen = {d.as_pointer() for d in use}
            for d in prefs.devices:  # GPUs only: mixing in the CPU slows T4 renders down
                d.use = d.as_pointer() in chosen
            scene.cycles.device = "GPU"
            if hasattr(scene.cycles, "denoising_use_gpu"):    # OIDN on the GPU too (Blender 4.1+)
                scene.cycles.denoising_use_gpu = True
            info.update(backend=backend, gpus=[d.name for d in use], device="GPU")
            return info
        if require:
            raise RuntimeError(f"No NVIDIA GPU found through {', '.join(backends)} "
                               f"(found: {info['available']})")
    try:
        prefs.compute_device_type = "NONE"
    except TypeError:
        pass
    scene.cycles.device = "CPU"
    return info
