"""GS Pipeline Settings: the pop-up behind the gear on the panel.

Operators: each of general.OPERATORS as a button beside its shortcut, which
the artist can change there (Blender saves it with its own preferences).
Reset Preferences: every remembered tool option (common.pref_*) and those
shortcuts back to their defaults.
"""
from __future__ import annotations

import bpy
from bpy.types import Operator

from . import common, general

# Pop-up width, px at 1x.
_WIDTH = 320


def _user_keymap_item(entry):
    """(keymap, item) for ``entry``'s shortcut in the keyconfig Preferences > Keymap
    edits; item is None when the artist removed it."""
    wm = bpy.context.window_manager
    keyconfig = wm.keyconfigs.user if wm else None
    keymap = keyconfig.keymaps.get(entry.keymap) if keyconfig else None
    if keymap is None:
        return None, None
    item = next((i for i in keymap.keymap_items if i.idname == entry.idname), None)
    return keymap, item


class GS_OT_settings(Operator):
    bl_idname = "gs_pipeline.settings"
    bl_label = "GS Pipeline Settings"
    bl_description = "GS Pipeline settings: its operators and their shortcuts, Reset Preferences"

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=_WIDTH)

    def execute(self, context):
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        layout.label(text="GS Pipeline Settings", icon='PREFERENCES')

        box = layout.box()
        box.label(text="Operators", icon='TOOL_SETTINGS')
        for entry in general.OPERATORS:
            row = box.split(factor=0.55)
            row.operator(entry.idname, text=entry.label, icon=entry.icon)
            _, item = _user_keymap_item(entry)
            if item is None:
                row.label(text="No shortcut")
            else:
                row.prop(item, "type", text="", full_event=True)
        hint = box.row()
        hint.active = False
        hint.label(text="Click a shortcut, then press the new keys.")

        box = layout.box()
        box.label(text="Preferences", icon='FILE_REFRESH')
        hint = box.row()
        hint.active = False
        hint.label(text="Tool options are remembered between sessions.")
        box.operator(GS_OT_reset_preferences.bl_idname, icon='LOOP_BACK')


class GS_OT_reset_preferences(Operator):
    bl_idname = "gs_pipeline.reset_preferences"
    bl_label = "Reset Preferences"
    bl_description = ("Put every GS Pipeline option you changed back to its default, "
                      "and the shortcuts under Operators")

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        common.pref_reset()
        for entry in general.OPERATORS:
            keymap, item = _user_keymap_item(entry)
            if item is not None and item.is_user_modified:
                keymap.restore_item_to_default(item)
        self.report({'INFO'}, "GS Pipeline is back on its default settings.")
        return {'FINISHED'}


CLASSES = (GS_OT_reset_preferences, GS_OT_settings)


def register():
    common.register_classes(CLASSES)


def unregister():
    common.unregister_classes(CLASSES)
