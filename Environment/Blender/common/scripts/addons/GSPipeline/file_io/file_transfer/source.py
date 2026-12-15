"""GS File Transfer: the .json beside each transfer FBX that names the app,
version and scene unit that wrote it, and showing a file in Explorer. The Maya and 3ds Max
tools write and read the same .json."""
from __future__ import annotations

import json
import os
import subprocess

import bpy

# The .json is written just after its FBX. One older than its FBX by more than
# this belongs to an earlier export: the FBX was rewritten by a tool that doesn't
# write one, so its app is unknown.
SLACK = 2.0

# One Blender unit (Unit Scale metres) by its usual name.
_NAMED_SCALES = ((1.0, "meter"), (0.01, "centimeter"), (0.001, "millimeter"),
                 (1000.0, "kilometer"), (0.0254, "inch"), (0.3048, "foot"))


def source_file(fbx_path):
    return os.path.splitext(fbx_path)[0] + ".json"


def scene_unit(scene):
    """What one Blender unit is: 'meter', 'centimeter', 'meter \u00d7 0.5'; None with Unit System None."""
    units = scene.unit_settings
    if units.system == 'NONE':
        return None
    for metres, name in _NAMED_SCALES:
        if abs(units.scale_length - metres) <= metres * 1e-6:
            return name
    return "meter \u00d7 {:g}".format(units.scale_length)


def write_source(fbx_path, scene):
    data = {"app": "Blender", "version": "{}.{}.{}".format(*bpy.app.version)}
    unit = scene_unit(scene)
    if unit:
        data["unit"] = unit
    with open(source_file(fbx_path), "w", encoding="utf-8") as handle:
        json.dump(data, handle)


def read_source_data(fbx_path, fbx_mtime):
    """The .json's contents, or None when it is missing, unreadable or older than its FBX.
    File system only (worker-thread safe)."""
    path = source_file(fbx_path)
    try:
        if os.path.getmtime(path) + SLACK < fbx_mtime:
            return None
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def read_source(fbx_path, fbx_mtime):
    """'Maya 2026 \u00b7 centimeter', 'Blender 4.5.3 \u00b7 meter'..., or None when unknown."""
    data = read_source_data(fbx_path, fbx_mtime) or {}
    name = " ".join(str(data[key]) for key in ("app", "version") if data.get(key))
    if name and data.get("unit"):
        name += u" \u00b7 " + str(data["unit"])
    return name or None


def source_app(fbx_path):
    """'Maya', 'Blender', '3ds Max', or None when unknown."""
    try:
        data = read_source_data(fbx_path, os.path.getmtime(fbx_path))
    except OSError:
        return None
    return str(data["app"]) if data and data.get("app") else None


def show_in_explorer(path):
    """Open Explorer on a file's folder with the file selected, or on a folder."""
    if os.path.isdir(path):
        os.startfile(path)
    else:
        subprocess.Popen('explorer /select,"{}"'.format(os.path.normpath(path)))
