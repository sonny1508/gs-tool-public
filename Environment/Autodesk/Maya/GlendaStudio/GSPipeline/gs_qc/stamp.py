# -*- coding: utf-8 -*-
"""Writes Maya's up axis into every scene an artist saves, as fileInfo "gsUpAxis".

Maya keeps the up axis in each person's prefs, not in the file, so QC reads it from here.
Exports keep only Maya's own fileInfo, so an exported file has no stamp.
"""

import traceback

import maya.api.OpenMaya as om
import maya.cmds as cmds

UP_AXIS_KEY = "gsUpAxis"

_callback = None


def _stamp(*_):
    try:
        cmds.fileInfo(UP_AXIS_KEY, cmds.upAxis(query=True, axis=True))
    except Exception:
        traceback.print_exc()


def start():
    global _callback
    if _callback is None:
        _callback = om.MSceneMessage.addCallback(om.MSceneMessage.kBeforeSave, _stamp)
