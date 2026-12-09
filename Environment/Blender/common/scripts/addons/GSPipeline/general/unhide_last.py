"""Unhide Last (Ctrl+Shift+H in Object Mode): unhide what was hidden most recently.

Each press brings back one hide: the objects that became hidden together (one H
on three selected objects is one hide). The next press brings back the hide
before that.

Blender doesn't record when an object was hidden, so this module watches for
it: after an update that touches the scene, it compares the view layer's
hidden objects with what it saw last time. That catches every way of hiding:
H, Shift+H, the Outliner's eye, a tool such as LOD Check. Objects already hidden
when a file opens have no known order and aren't on the stack; Alt+H still
shows them. Names are kept, not objects, because undo rebuilds the data.
"""
from __future__ import annotations

import bpy
from bpy.types import Operator

from .. import common
from ..panel import QuickOperator

# Hides remembered per view layer; older ones are dropped.
_MAX_HIDES = 50


class _LayerState:
    def __init__(self, hidden):
        self.hidden = hidden    # names hidden at the last look
        self.stack = []         # one list of names per hide, newest last


_states = {}    # (scene name, view layer name) -> _LayerState


def _hidden_names(view_layer):
    return {obj.name for obj in view_layer.objects if obj.hide_get(view_layer=view_layer)}


def _sync(scene, view_layer):
    """Bring the stack up to date with the view layer and return its state."""
    key = (scene.name, view_layer.name)
    hidden = _hidden_names(view_layer)
    state = _states.get(key)
    if state is None:
        state = _states[key] = _LayerState(hidden)     # first look: nothing to order
        return state
    if hidden == state.hidden:
        return state
    shown = state.hidden - hidden       # unhidden, deleted or renamed since
    if shown:
        state.stack = [[name for name in hide if name not in shown] for hide in state.stack]
        state.stack = [hide for hide in state.stack if hide]
    newly_hidden = hidden - state.hidden
    if newly_hidden:
        state.stack.append(sorted(newly_hidden))
        del state.stack[:-_MAX_HIDES]
    state.hidden = hidden
    return state


@bpy.app.handlers.persistent
def _on_depsgraph_update(scene, depsgraph):
    # Hiding tags the scene, not the object, so updates that only move or edit
    # objects (a drag, every frame of it) skip the comparison.
    if not depsgraph.id_type_updated('SCENE'):
        return
    view_layer = depsgraph.view_layer
    if view_layer is not None:
        _sync(depsgraph.scene, view_layer)


def _look_now():
    """Take the first look at each window's view layer, so a missed update still
    leaves the next press something to compare with."""
    wm = bpy.context.window_manager
    for window in wm.windows if wm else ():
        if window.view_layer is not None:
            _sync(window.scene, window.view_layer)


def _look_soon():
    if not bpy.app.timers.is_registered(_look_now):
        bpy.app.timers.register(_look_now, first_interval=0.1)


@bpy.app.handlers.persistent
def _on_load(_):
    _states.clear()
    _look_soon()


class GS_OT_unhide_last(Operator):
    bl_idname = "gs_pipeline.unhide_last"
    bl_label = "Unhide Last"
    bl_description = ("Unhide the objects you hid most recently. "
                      "Press again for the ones you hid before them")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.view_layer is not None

    def execute(self, context):
        view_layer = context.view_layer
        state = _sync(context.scene, view_layer)
        objects = []
        while state.stack and not objects:
            hide = state.stack.pop()
            objects = [obj for obj in map(view_layer.objects.get, hide)
                       if obj is not None and obj.hide_get(view_layer=view_layer)]
        if not objects:
            self.report({'INFO'}, "Nothing hidden to bring back. Alt+H unhides everything.")
            return {'CANCELLED'}

        for obj in objects:
            obj.hide_set(False, view_layer=view_layer)
            obj.select_set(True, view_layer=view_layer)     # as Alt+H does
        state.hidden.difference_update(obj.name for obj in objects)
        what = objects[0].name if len(objects) == 1 else common.plural(len(objects), "object")
        self.report({'INFO'}, f"Unhid {what}.")
        return {'FINISHED'}


OPERATOR = QuickOperator(GS_OT_unhide_last.bl_idname, "Unhide Last", 'HIDE_OFF', "Object Mode")

CLASSES = (GS_OT_unhide_last,)
_keymap_items = []


def register():
    common.register_classes(CLASSES)
    if _on_depsgraph_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    _look_soon()
    # Ctrl+Shift+H is free in Blender's Object Mode keymap (3.6, 4.5, 5.2).
    _keymap_items[:] = common.register_keymap_items([
        (OPERATOR.keymap, 'EMPTY', OPERATOR.idname, 'H', {"ctrl": True, "shift": True}, {}),
    ])


def unregister():
    common.unregister_keymap_items(_keymap_items)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    if _on_depsgraph_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_update)
    if bpy.app.timers.is_registered(_look_now):
        bpy.app.timers.unregister(_look_now)
    _states.clear()
    common.unregister_classes(CLASSES)
