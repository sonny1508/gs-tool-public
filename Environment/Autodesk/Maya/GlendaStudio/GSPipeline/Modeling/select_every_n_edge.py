# -*- coding: utf-8 -*-
"""Select Every N Edge: from the selected edges, select every Nth edge along their loop or ring.

A window over Maya's own polySelectEdgesEveryN. Based on Buliarca Cristian's MBSelectEveryNEdge.
"""

import os
import sys
import traceback

import maya.cmds as cmds
import maya.mel as mel

_CORE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_core")
if _CORE not in sys.path:
    sys.path.append(_CORE)

import gs_style  # noqa: E402

WINDOW = "GSSelectEveryNEdge"

# (label, polySelectEdgesEveryN method)
METHODS = (
    ("Loop", "edgeLoop"),
    ("Ring", "edgeRing"),
    ("Border", "edgeBorder"),
    ("Loop or Border", "edgeLoopOrBorder"),
)

OPT_METHOD = "gs_select_every_n_edge_method"
OPT_EVERY = "gs_select_every_n_edge_every"


def select_every_n(method, every):
    """Select every `every`th edge along the loop or ring of the selected edges.

    Returns how many edges end up selected, or None when no edge was selected.
    """
    if not cmds.filterExpand(selectionMask=32):
        return None
    mel.eval('polySelectEdgesEveryN "{}" {};'.format(method, int(every)))
    return len(cmds.filterExpand(selectionMask=32) or [])


def _opt(name, default):
    return cmds.optionVar(query=name) if cmds.optionVar(exists=name) else default


def _on_select(method_menu, every_field, status):
    index = cmds.optionMenu(method_menu, query=True, select=True) - 1
    every = cmds.intField(every_field, query=True, value=True)
    cmds.optionVar(intValue=(OPT_METHOD, index))
    cmds.optionVar(intValue=(OPT_EVERY, every))
    try:
        count = select_every_n(METHODS[index][1], every)
    except Exception:
        traceback.print_exc()
        cmds.text(status, edit=True, label="Couldn't select. The Script Editor says why.")
        cmds.warning("[Select Every N Edge] Couldn't select. The Script Editor says why.")
        return
    if count is None:
        cmds.text(status, edit=True, label="Select one or more edges first.")
    else:
        cmds.text(status, edit=True,
                  label="Selected {} edge{}.".format(count, "" if count == 1 else "s"))


def show():
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
    cmds.window(WINDOW, title="Select Every N Edge", sizeable=False, resizeToFitChildren=True)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=8, columnAttach=("both", 10))
    cmds.separator(style="none", height=2)

    cmds.rowLayout(numberOfColumns=4, columnWidth4=(50, 120, 50, 60),
                   columnAttach4=("left", "left", "left", "left"))
    cmds.text(label="Along:")
    method_menu = cmds.optionMenu()
    for label, _method in METHODS:
        cmds.menuItem(label=label)
    cmds.optionMenu(method_menu, edit=True,
                    select=min(max(int(_opt(OPT_METHOD, 0)), 0), len(METHODS) - 1) + 1)
    cmds.text(label="Every:")
    every_field = cmds.intField(value=max(int(_opt(OPT_EVERY, 2)), 1), minValue=1, step=1,
                                width=55, annotation="1 selects every edge, 2 every other edge.")
    cmds.setParent("..")

    button = cmds.button(label="Select Edges", height=36,
                         backgroundColor=gs_style.rgb(gs_style.STUDIO_RED),
                         annotation="Select every Nth edge along the loop or ring of the selected edges.")
    status = cmds.text(label="Select one or more edges, then Select Edges.", align="left")
    cmds.button(button, edit=True,
                command=lambda *_args: _on_select(method_menu, every_field, status))
    cmds.separator(style="none", height=4)
    cmds.showWindow(WINDOW)


if __name__ == "__main__":
    show()
