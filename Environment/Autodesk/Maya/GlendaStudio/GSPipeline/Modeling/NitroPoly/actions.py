# -*- coding: utf-8 -*-
"""NitroPoly's actions, settings and hotkeys, shared by its window and its hotkeys.

The hotkeys are runtime commands in the Hotkey Editor's NitroPoly category, under the names
NitroPoly has always used, so keys artists bound before keep working. They read the
window's settings from optionVars.
"""

import collections
import html
import traceback

import maya.cmds as cmds

import gs_usage
from Modeling.NitroPoly import core

TOOL_ID = "nitropoly"
NAME = "NitroPoly"
HOTKEY_CATEGORY = "NitroPoly"

# setting -> (optionVar, default, type)
SETTINGS = {
    "skip": ("gs_nitropoly_skip", 1, int),
    "weld": ("gs_nitropoly_weld", 0.1, float),
    "bevel": ("gs_nitropoly_bevel", 10, int),
    "reach": ("gs_nitropoly_reach", 10.0, float),
}

_slots = {"edges": [], "vertex": None}


def setting(name):
    var, default, kind = SETTINGS[name]
    return kind(cmds.optionVar(query=var)) if cmds.optionVar(exists=var) else default


def set_setting(name, value):
    var, _default, kind = SETTINGS[name]
    if kind is int:
        cmds.optionVar(intValue=(var, int(value)))
    else:
        cmds.optionVar(floatValue=(var, float(value)))


def loaded_edges():
    return list(_slots["edges"])


def loaded_vertex():
    return _slots["vertex"]


def _load_edges():
    _slots["edges"] = core.selected_edges()
    count = len(_slots["edges"])
    return "Loaded {} edge{}.".format(count, "" if count == 1 else "s")


def _load_vertex():
    _slots["vertex"] = core.selected_vertex()
    return "Loaded {}.".format(_slots["vertex"])


Action = collections.namedtuple("Action", "id label tip run hotkey primary")

ACTIONS = (
    Action("grow_loop", "Grow Loop", "Grow the selected edges one edge further along their loops.",
           core.grow_loop, "GrowLoop", False),
    Action("shrink_loop", "Shrink Loop", "Shrink the selected edges one edge in from both ends of their loops.",
           core.shrink_loop, "ShrinkLoop", False),
    Action("grow_ring", "Grow Ring", "Grow the selected edges one edge further along their rings.",
           core.grow_ring, "GrowRing", False),
    Action("shrink_ring", "Shrink Ring", "Shrink the selected edges one edge in from both ends of their rings.",
           core.shrink_ring, "ShrinkRing", False),
    Action("dot_loop", "Dot Loop", "Select edges along the loop with Skip edges between them.\n"
           "On two faces side by side, faces of their strip with Skip faces between them.",
           lambda: core.dot_loop(setting("skip")), "DotLoop", False),
    Action("dot_ring", "Dot Ring", "Select edges along the ring with Skip edges between them.",
           lambda: core.dot_ring(setting("skip")), "DotRing", False),
    Action("hard_edges", "Hard Edges", "Select the hard edges of the selected object.",
           core.select_hard_edges, "SelecthardEdge", False),
    Action("uv_edges", "UV Edges", "Select the UV seams of the selected object.",
           core.select_uv_edges, "SelectUVEdge", False),
    Action("point_to_point", "Point to Point", "Select the shortest edge path between two vertices.",
           core.point_to_point, "PointToPoint", False),
    Action("face_fill", "Face Fill", "Select the faces inside the ring two selected faces span.",
           core.face_fill, "FaceFill", False),

    Action("clean_combine", "Clean Combine",
           "Combine the selected meshes into the first one, keeping its name, parent and pivot.",
           core.clean_combine, "CleanCombine", False),
    Action("clean_detach", "Clean Detach", "Move the selected faces into a mesh of their own.",
           core.clean_detach, "CleanDetach", False),
    Action("uni_connect", "UniConnect", "Connect what is selected: vertices, edges, borders or faces.\n"
           "Nothing selected opens the Multi-Cut tool.",
           core.uni_connect, "UniConnect", True),
    Action("uni_remove", "UniRemove", "Remove what is selected: collapse, delete or merge, as fits.",
           core.uni_remove, "uniRemove", True),

    Action("base_pivot", "Base Pivot", "Put each selected object's pivot at the bottom centre of its bounds.",
           core.base_pivot, "basePivot", False),
    Action("world_pivot", "World Pivot", "Put the selected objects' pivots at the world origin.",
           core.world_pivot, "WorldPivot", False),
    Action("unfreeze_translate", "Unfreeze", "Give frozen objects their translate values back, from their pivots.",
           core.unfreeze_translate, "UnFreezeTransform", False),
    Action("move_to_origin", "To Origin", "Move the selected objects so their pivots sit at the world origin.",
           core.move_to_origin, "MoveToOrigin", False),

    Action("corner_plus", "Corner Rotate +", "Swing the selected faces 90 degrees around the selected edge.",
           lambda: core.corner_rotate(True), "CornerRot_Plus", False),
    Action("corner_minus", "Corner Rotate -", "Swing the selected faces 90 degrees the other way.",
           lambda: core.corner_rotate(False), "CornerRot_Minus", False),
    Action("edge_extend", "F2 Extend", "On a border edge, bridge it to the next border edge.\n"
           "On a border corner vertex, fill the corner with a quad, welded within Weld.",
           lambda: core.edge_extend(setting("weld")), "F2Extend", False),
    Action("bevel_plus", "Bevel +", "Push a run of three or more edges out, by Amount per click.",
           lambda: core.bevel(True, setting("bevel") / 100.0), "Bevel_Plus", False),
    Action("bevel_minus", "Bevel -", "Pull a run of three or more edges in, by Amount per click.",
           lambda: core.bevel(False, setting("bevel") / 100.0), "Bevel_Minus", False),

    Action("corner_connect", "Corner", "Connect the selection and turn the corners it makes into quads.",
           core.corner_connect, "CornerConnect", False),
    Action("end_connect", "Quad End", "End a loop at the selected edge, beside a six-sided face.",
           core.end_connect, "EndConnect", False),
    Action("distance_connect", "Distance", "Connect two edges of one ring through every edge between them.",
           core.distance_connect, "DistanceConnect", False),
    Action("flow_connect", "Flow", "Connect the selected edges, following the surface's flow.",
           core.flow_connect, "FlowConnect", False),
    Action("vertex_to_edge", "Vert to Edge", "Connect the selected vertex to the closest point of the selected edge.",
           core.vertex_to_edge, "VertEdge", False),
    Action("load_vertex", "Load Vertex", "Load the selected vertex for Connect to Vertex.",
           _load_vertex, None, False),
    Action("connect_to_vertex", "Connect to Vertex", "Connect each selected vertex to the loaded vertex.",
           lambda: core.connect_to_vertex(_slots["vertex"]), None, False),
    Action("load_edges", "Load Edges", "Load the selected edge loop for Cut and Stitch.",
           _load_edges, None, False),
    Action("cut_and_stitch", "Cut and Stitch",
           "Cut the selected edges where the loaded loop meets them, and weld them to it.",
           lambda: core.cut_and_stitch(_slots["edges"], setting("reach")), None, True),

    Action("space", "Space", "Space the vertices of each selected run of edges evenly.",
           core.space_loop, "Space", False),
    Action("straight", "Straight", "Line up each selected run of edges between its ends.",
           core.straight_loop, "Straight", False),
    Action("circle", "Circle", "Round each selected edge loop into an evenly spaced circle.",
           core.circle, "Circle", False),
    Action("geo_poly", "Geo Poly", "Round off the selected faces and relax their inside.",
           core.geo_poly, "Geopoly", False),
    Action("view_planar", "View Planar", "Flatten the selection onto a plane facing the camera.",
           core.view_planar, "ViewPlanar", False),
    Action("average_planar", "Average Planar", "Flatten the selection onto the plane of its faces.",
           core.average_planar, "MakePlanar", False),
    Action("center", "Center", "Even out the edge flow of the selected edges.",
           core.center_loop, "Center", False),
    Action("relax", "Relax", "Relax the selected components a little. Click again for more.",
           core.relax, "Relax", False),
)

_BY_ID = dict((action.id, action) for action in ACTIONS)


def get(action_id):
    return _BY_ID[action_id]


def run(action_id, source):
    """Run one action as one undo step. Returns a message for the artist or None; raises core.UserError."""
    action = _BY_ID[action_id]
    cmds.undoInfo(openChunk=True, chunkName="{}: {}".format(NAME, action.label))
    error = None
    try:
        return action.run()
    except core.UserError:
        raise
    except Exception as exc:
        error = exc
        raise
    finally:
        cmds.undoInfo(closeChunk=True)
        if action.primary:
            gs_usage.record(TOOL_ID, NAME, source, action=action_id, error=error)


def run_hotkey(action_id):
    """What a NitroPoly hotkey runs: the action, with problems shown in the viewport."""
    action = _BY_ID[action_id]
    try:
        run(action_id, "hotkey")
    except core.UserError as exc:
        cmds.inViewMessage(assistMessage=html.escape(str(exc)), position="midCenter", fade=True)
        cmds.warning("[GS Pipeline] {}: {}".format(NAME, exc))
    except Exception:
        traceback.print_exc()
        cmds.warning("[GS Pipeline] {}: {} failed. The Script Editor says why.".format(
            NAME, action.label))


def _hotkey_command(action_id):
    return "from Modeling.NitroPoly import actions; actions.run_hotkey({!r})".format(action_id)


def register_hotkeys(create=True):
    """Point NitroPoly's runtime commands at this code; with create, add the missing ones."""
    for action in ACTIONS:
        if not action.hotkey:
            continue
        command = _hotkey_command(action.id)
        if cmds.runTimeCommand(action.hotkey, exists=True):
            if cmds.runTimeCommand(action.hotkey, query=True, category=True) != HOTKEY_CATEGORY:
                continue
            if cmds.runTimeCommand(action.hotkey, query=True, command=True) != command:
                cmds.runTimeCommand(action.hotkey, edit=True, command=command,
                                    commandLanguage="python", annotation=action.tip)
        elif create:
            cmds.runTimeCommand(action.hotkey, command=command, commandLanguage="python",
                                category=HOTKEY_CATEGORY, annotation=action.tip)
