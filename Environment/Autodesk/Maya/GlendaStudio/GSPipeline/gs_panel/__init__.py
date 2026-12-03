# -*- coding: utf-8 -*-
"""
The GSPipeline panel: one panel for the studio tools, docked at the left of
Maya's main window. It can be moved to another dock, but it never stays
floating: opening it docks a floating panel back on the left, since a floating
one couldn't be docked back where it was (Sonny, 2026-12-03).

    import gs_panel
    gs_panel.toggle()                       # Ctrl+Shift+G
    gs_panel.show("File I/O", "Export")     # open on a tab

It lives in a workspaceControl (what the Outliner and Attribute Editor live in).
The control's uiScript rebuilds the panel when Maya reopens its saved layout.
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

CONTROL = "GSPipelinePanelWorkspaceControl"
LABEL = "GSPipeline"
WIDTH = 330
MIN_WIDTH = 280

# Run by Maya to rebuild the panel when it restores a layout. It may run before
# the studio startup has put GSPipeline on sys.path, so it finds it through the
# variable modules/GlendaStudio.mod sets.
_UI_SCRIPT = (
    "import os, sys\n"
    "_gs_dir = os.environ.get('GSPIPELINE')\n"
    "if _gs_dir and _gs_dir not in sys.path:\n"
    "    sys.path.append(_gs_dir)\n"
    "import gs_panel\n"
    "gs_panel.restore()\n"
)


def _categories():
    """The panel's categories in bar order. Each tool module has a GROUP."""
    from Files_IO import CATEGORY as FILE_IO
    return (FILE_IO,)


def _control():
    """The workspaceControl's widget, or None."""
    pointer = omui.MQtUtil.findControl(CONTROL)
    return wrapInstance(int(pointer), QtWidgets.QWidget) if pointer else None


def _panel_in(control):
    """The working panel inside `control`, or None.

    Asks the control rather than remembering the panel: at launch Maya can
    rebuild the control's contents after our uiScript ran, which left the dock
    blank until it was closed and reopened.
    """
    if control is None:
        return None
    for widget in control.findChildren(QtWidgets.QWidget, OBJECT_NAME):
        if isinstance(widget, PipelinePanel):  # one from before a reload of this module isn't
            return widget
    return None


def _fill(control):
    """Put a new panel into `control` (the workspaceControl's widget)."""
    for old in control.findChildren(QtWidgets.QWidget, OBJECT_NAME):
        old.setParent(None)
        old.deleteLater()
    panel = PipelinePanel(_categories())
    omui.MQtUtil.addWidgetToMayaLayout(widget_pointer(panel), widget_pointer(control))
    return panel


def _ensure_filled(*_args):
    """Fill the control if it is there but empty. Runs whenever it is shown."""
    try:
        control = _control()
        if control is not None and _panel_in(control) is None:
            _fill(control)
    except Exception:
        traceback.print_exc()
        cmds.warning("[GSPipeline] Couldn't build the panel, see the Script Editor.")


def _watch():
    """Re-check the control whenever it becomes visible. Not saved with the layout,
    so it is set again every session."""
    cmds.workspaceControl(CONTROL, edit=True, visibleChangeCommand=_ensure_filled)


def _dock_if_floating():
    """Dock a floating panel back at the left of the main window."""
    try:
        if cmds.workspaceControl(CONTROL, query=True, floating=True):
            cmds.workspaceControl(CONTROL, edit=True, dockToMainWindow=("left", False))
    except Exception:
        traceback.print_exc()
        cmds.warning("[GSPipeline] Couldn't dock the panel back. "
                     "Windows > Workspaces > Reset Current puts it back.")


def _after_launch():
    _dock_if_floating()
    _ensure_filled()


def restore():
    """The control's uiScript: build the panel into the control Maya is restoring."""
    try:
        pointer = omui.MQtUtil.findControl(CONTROL) or omui.MQtUtil.getCurrentParent()
        _fill(wrapInstance(int(pointer), QtWidgets.QWidget))
        _watch()
    except Exception:
        traceback.print_exc()
        cmds.warning("[GSPipeline] Couldn't restore the panel, see the Script Editor.")
    # Maya may still be laying out its saved workspace: dock it and check it once
    # Maya is idle.
    maya.utils.executeDeferred(_after_launch)


def show(category=None, group=None, tab=None, source=None):
    """Open the panel (docked left the first time, and whenever it was left
    floating), on the given tab if one is named.

    `source` (menu, shelf, hotkey) is set when an artist opened it, and reports the use.
    """
    if source:
        gs_usage.record("pipeline_panel", LABEL, source)
    if cmds.workspaceControl(CONTROL, exists=True):
        cmds.workspaceControl(CONTROL, edit=True, restore=True)
        _dock_if_floating()
        control = _control()
        panel = _panel_in(control) or _fill(control)
    else:
        cmds.workspaceControl(CONTROL, label=LABEL, loadImmediately=True,
                              dockToMainWindow=("left", False),
                              initialWidth=WIDTH, minimumWidth=MIN_WIDTH,
                              widthProperty="preferred")
        panel = _fill(_control())
        # Set after filling, so making the control doesn't build a second panel.
        cmds.workspaceControl(CONTROL, edit=True, uiScript=_UI_SCRIPT)
    _watch()
    if category:
        panel.select(category, group, tab)
    return panel


def toggle(source=None):
    """Close the panel if it is on screen, otherwise open it. Maya's own docks
    (HumanIK's hikToggleWidget) toggle the same way."""
    if not cmds.workspaceControl(CONTROL, exists=True):
        show(source=source)
        return
    on_screen = (cmds.workspaceControl(CONTROL, query=True, visible=True)
                 and not cmds.workspaceControl(CONTROL, query=True, collapse=True)
                 # Tabbed behind another dock counts as off screen: raise it.
                 and cmds.workspaceControl(CONTROL, query=True, **{"raise": True}))
    if on_screen:
        cmds.workspaceControl(CONTROL, edit=True, visible=False)
    else:
        show(source=source)
