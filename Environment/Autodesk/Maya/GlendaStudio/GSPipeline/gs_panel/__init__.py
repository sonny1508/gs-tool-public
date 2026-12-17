# -*- coding: utf-8 -*-
"""
The GS Pipeline panel: one panel for the studio tools, in a classic Maya dock
(dockControl) at the left of the main window. Maya draws its title bar, with
buttons to float it in a window of its own and to close it. It never stays
floating: opening it (the shelf, the menu, the hotkey, Maya's launch) docks a
floating panel back.

    import gs_panel
    gs_panel.toggle()                       # Ctrl+Shift+G
    gs_panel.show("File I/O", "Export")     # open on a tab

Maya doesn't save classic docks with its layout, so the studio startup calls
reopen(), which opens the panel when it was open at the end of the last session.
"""

import os
import sys
import traceback

_CORE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_core")
if _CORE not in sys.path:
    sys.path.append(_CORE)

import maya.cmds as cmds  # noqa: E402
import maya.OpenMayaUI as omui  # noqa: E402
import maya.utils  # noqa: E402

import gs_usage  # noqa: E402
from gs_qt import QtWidgets, widget_pointer, wrapInstance  # noqa: E402

from .framework import OBJECT_NAME, PipelinePanel  # noqa: E402

DOCK = "GSPipelinePanelDock"
WINDOW = "GSPipelinePanelWindow"
FORM = "GSPipelinePanelForm"
LABEL = "GS Pipeline"
WIDTH = 330
MIN_WIDTH = 280
# The panel's shortcut, as GSPipeline.py last bound it; missing when the key was taken.
OPTVAR_SHORTCUT = "gs_panel_shortcut"
# 1 while the panel is open, so the next launch reopens it.
OPTVAR_OPEN = "gs_panel_open"
# The workspace dock the panel lived in until 2026-12-10. Artists' saved layouts
# still hold it, with a uiScript that calls restore().
OLD_WORKSPACE_CONTROL = "GSPipelinePanelWorkspaceControl"


def _categories():
    """The panel's categories in bar order. Each tool module has a GROUP."""
    from Files_IO import CATEGORY as FILE_IO
    from Tools import CATEGORY as TOOLS
    categories = [TOOLS, FILE_IO]
    try:
        from gs_qc.panel import category as projects
        projects = projects()
    except Exception:
        traceback.print_exc()
        projects = None
    if projects is not None:
        categories.append(projects)
    return tuple(categories)


def _exists():
    return bool(cmds.dockControl(DOCK, exists=True))


def _dock_widget():
    """The dock's QDockWidget, or None."""
    pointer = omui.MQtUtil.findControl(DOCK) if _exists() else None
    return wrapInstance(int(pointer), QtWidgets.QWidget) if pointer else None


def _form():
    """Full path of the formLayout the panel sits in. Asked of Qt: the dock moves the
    window, so the path it had when it was made no longer resolves."""
    dock = _dock_widget()
    form = dock.findChild(QtWidgets.QWidget, FORM) if dock is not None else None
    return omui.MQtUtil.fullName(widget_pointer(form)) if form is not None else None


def _panel():
    """The working panel in the dock, or None (also for one from before a reload of this module)."""
    dock = _dock_widget()
    if dock is None:
        return None
    for widget in dock.findChildren(QtWidgets.QWidget, OBJECT_NAME):
        if isinstance(widget, PipelinePanel):
            return widget
    return None


def _shortcut():
    """The panel's shortcut, such as 'Ctrl+Shift+G', or '' when it has none."""
    return cmds.optionVar(query=OPTVAR_SHORTCUT) if cmds.optionVar(exists=OPTVAR_SHORTCUT) else ""


def _remember_open(is_open):
    cmds.optionVar(intValue=(OPTVAR_OPEN, int(is_open)))


def _fill(form):
    """Put a new panel into `form` (a full path), filling it."""
    for old in cmds.formLayout(form, query=True, childArray=True) or ():
        cmds.deleteUI("{}|{}".format(form, old))
    panel = PipelinePanel(_categories(), shortcut=_shortcut)
    panel.setMinimumWidth(MIN_WIDTH)
    omui.MQtUtil.addWidgetToMayaLayout(widget_pointer(panel), int(omui.MQtUtil.findLayout(form)))
    name = omui.MQtUtil.fullName(widget_pointer(panel))
    cmds.formLayout(form, edit=True,
                    attachForm=[(name, side, 0) for side in ("top", "bottom", "left", "right")])
    return panel


def _create():
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
    window = cmds.window(WINDOW, title=LABEL)
    form = cmds.formLayout(FORM)
    panel = _fill(form)
    cmds.dockControl(DOCK, label=LABEL, content=window, area="left",
                     allowedArea=["left", "right"], floating=False, width=WIDTH,
                     closeCommand=lambda *_args: _remember_open(False))
    return panel


def _is_floating():
    return _exists() and bool(cmds.dockControl(DOCK, query=True, floating=True))


def show(category=None, group=None, tab=None, source=None):
    """Open the panel, docked, on the given tab if one is named.

    `source` (menu, shelf, hotkey) is set when an artist opened it, and reports the use.
    """
    if source:
        gs_usage.record("pipeline_panel", LABEL, source)
    if _exists():
        if _is_floating():
            cmds.dockControl(DOCK, edit=True, floating=False)
        cmds.dockControl(DOCK, edit=True, visible=True)
        cmds.dockControl(DOCK, edit=True, r=True)
        panel = _panel() or _fill(_form())
    else:
        panel = _create()
    _remember_open(True)
    if category:
        panel.select(category, group, tab)
    return panel


def hide():
    if _exists():
        cmds.dockControl(DOCK, edit=True, visible=False)
    _remember_open(False)


def toggle(source=None):
    """Close the panel if it is on screen, otherwise open it."""
    if _exists() and cmds.dockControl(DOCK, query=True, visible=True):
        hide()
    else:
        show(source=source)


def _retire_workspace_control():
    """Delete the workspace dock older versions made. True if it was open."""
    if not cmds.workspaceControl(OLD_WORKSPACE_CONTROL, exists=True):
        return False
    was_open = bool(cmds.workspaceControl(OLD_WORKSPACE_CONTROL, query=True, visible=True))
    cmds.deleteUI(OLD_WORKSPACE_CONTROL)
    return was_open


def reopen():
    """At launch, from the studio startup: open the panel if it was open when Maya last closed."""
    try:
        was_open = _retire_workspace_control()
    except Exception:
        traceback.print_exc()
        was_open = False
    if was_open or (cmds.optionVar(exists=OPTVAR_OPEN) and cmds.optionVar(query=OPTVAR_OPEN)):
        show()


def restore():
    """The uiScript older versions saved in artists' layouts. Maya runs it while it lays
    out the old workspace dock, so wait until it is done, then move to the new dock."""
    maya.utils.executeDeferred(reopen)
