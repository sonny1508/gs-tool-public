# -*- coding: utf-8 -*-
"""GS Pipeline panel > Tools: one click to Maya editors buried in its menus, and to tools with windows of their own."""

import importlib.util
import os
import sys
import traceback

import maya.mel as mel

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CORE = os.path.join(_ROOT, "_core")
if _CORE not in sys.path:
    sys.path.append(_CORE)

import gs_usage  # noqa: E402
from gs_qt import QtWidgets  # noqa: E402

from gs_panel.framework import (Group, Section, Tab, big_button, button_pair,  # noqa: E402
                                field_label)

# (tool id, button label, Maya runtime command, where Maya keeps it, what it is for)
MAYA_EDITORS = (
    ("file_path_editor", "File Path Editor", "FilePathEditor",
     "Windows > General Editors > File Path Editor",
     "Find missing textures, references and caches, and point them at the right folder."),
)

# (tool id, button label, script under GSPipeline with a show(), what it is for).
# A script that isn't there (the public copy has no Speed Workflow) gets no button.
MODELING = (
    ("select_every_n_edge", "Select Every N Edge", "Modeling/select_every_n_edge.py",
     "Select every Nth edge along the loop or ring of the selected edges."),
    ("speed_workflow", "Speed Workflow", "Modeling/Speed_Workflow/speed_workflow.py",
     "Booleans, bevels, topology, UV and ID-colour helpers."),
)


def _show_script(script):
    """Load `script` fresh (so a deploy needs no Maya restart) and open its window."""
    path = os.path.join(_ROOT, script)
    name = "gs_tools_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.show()


class ToolsTab(QtWidgets.QWidget):

    def __init__(self, log, parent=None):
        super(ToolsTab, self).__init__(parent)
        self.log = log
        log.set_hint("Opens Maya's editors and the modeling tools.")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        editors = Section("Maya Editors", "tools_maya_editors", "Maya's own editors.")
        for tool_id, label, command, menu_path, purpose in MAYA_EDITORS:
            button = big_button(label, "Also in Maya's menus: {}".format(menu_path))
            button.clicked.connect(
                lambda *_args, t=tool_id, l=label, c=command: self._open(t, l, lambda: mel.eval(c)))
            editors.body_layout.addWidget(button)
            hint = field_label(purpose)
            hint.setWordWrap(True)
            editors.body_layout.addWidget(hint)
        layout.addWidget(editors)

        modeling = Section("Modeling", "tools_modeling", "Modeling tools, each in a window of its own.")
        buttons = []
        for tool_id, label, script, purpose in MODELING:
            if not os.path.isfile(os.path.join(_ROOT, script)):
                continue
            button = big_button(label, purpose)
            button.clicked.connect(
                lambda *_args, t=tool_id, l=label, s=script: self._open(t, l, lambda: _show_script(s)))
            buttons.append(button)
        for index in range(0, len(buttons), 2):
            pair = buttons[index:index + 2]
            if len(pair) == 2:
                modeling.body_layout.addLayout(button_pair(*pair))
            else:
                modeling.body_layout.addWidget(pair[0])
        if buttons:
            layout.addWidget(modeling)

    def _open(self, tool_id, label, open_it):
        error = None
        try:
            open_it()
        except Exception as exc:
            error = exc
            traceback.print_exc()
            self.log("{} couldn't open. The Script Editor says why.".format(label), "error")
        gs_usage.record(tool_id, label, "panel", error=error)


GROUP = Group("Tools", (Tab("Tools", ToolsTab),))
