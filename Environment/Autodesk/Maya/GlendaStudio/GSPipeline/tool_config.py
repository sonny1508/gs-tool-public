# -*- coding: utf-8 -*-
"""
GSPipeline tool configuration.

Defines exactly which tools appear in the GSPipeline menu/shelf, their order,
their display names, and their icons. Nothing is inferred from filenames - if a
script is not listed here, it is not loaded.

Tools that have moved into the GSPipeline panel (gs_panel; File I/O so far) are
not listed: the panel is their only way in.

Project tools go in Projects/project_config.py, never here.

Structure
---------
TOOLS is a list of entries. Each entry is one of:

  * A GROUP - a (label, children) tuple. It becomes a submenu. Children is
    itself a list of entries, so groups can nest to any depth:

        GSPipeline > 04 Review > LOD Checker

  * A TOOL - a dict:

        {
            "id":     "lod_checker",                            # stable usage id, see below
            "name":   "LOD Checker",                            # menu/shelf label
            "script": "Review/LOD_Checker/LOD_Checker_UI.py",   # relative to this folder
            "icon":   "LOD_Checker_Icon.png",                   # optional; in Icons/, omit for default
            "hotkey": "Ctrl+Alt+L",                             # optional; see below
        }

"id" is required and unique: snake_case, never renamed once the tool has been
used, since usage data is grouped by it. A tool that also exists in Blender or
3ds Max uses the same id there (file_transfer, lod_checker).

Both name and icon are explicit. Icons live in the Icons/ folder next to this
file; a tool with no "icon" (or a missing icon file) uses Maya's default.

"hotkey" binds a shortcut to the tool at startup, in the editable "GSTools"
hotkey set (cloned from Maya_Default if that's current, since Maya_Default is
locked). Modifiers are Ctrl, Alt and Shift, joined with '+'. A shortcut the
artist has already bound to something else is left alone, with a warning. Check
Maya's factory keys first: Maya20XX/scripts/startup/hotkeySetup.mel, where an
upper-case key means Shift.
"""

TOOLS = [
    ("01 Modeling", [
        {"id": "edge_sensei", "name": "Edge Sensei",     "script": "Modeling/Edge_Sensei_UI.py",                  "icon": "Edge_Sensei_Icon.png"},
        {"id": "vertex_painter", "name": "Vertex Painter",  "script": "Modeling/Vertex_Painter_UI.py"},
        {"id": "speed_workflow", "name": "Speed Workflow",  "script": "Modeling/Speed_Workflow/Speed_Workflow_UI.py"},
    ]),

    ("02 Normals", [
        {"id": "normal_tools", "name": "GS Normal Tools", "script": "Normals/GS_Normal_Tools_UI.py", "icon": "GS_Normal_Tools_Icon.png"},
    ]),

    ("03 UV", [
        {"id": "texel_density_visualizer", "name": "Texel Density Visualizer",   "script": "UV/texel-density-visualizer/texel-density-visualizer.py",   "icon": "texel-density-visualzier-icon.png"},
        {"id": "uv_shell_scaler", "name": "UV Shell Scaler",            "script": "UV/uv-shell-scaler/uv-shell-scaler.py"},
    ]),

    ("04 Review", [
        {"id": "lod_checker", "name": "LOD Checker",   "script": "Review/LOD_Checker/LOD_Checker_UI.py",     "icon": "LOD_Checker_Icon.png"},
        {"id": "model_checker", "name": "Model Checker", "script": "Review/Model_Checker/modelChecker_UI.py", "icon": "Model_Checker_Icon.png"},
    ]),
]
