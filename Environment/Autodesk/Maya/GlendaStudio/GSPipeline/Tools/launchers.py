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

# (tool id, button label, script under GSPipeline with a show(), what it is for).
GENERAL = (
    ("puretool", "PureTool", "General/puretool.py",
     "A board for tool windows: drag a tool's window onto it by its title bar."),
)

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
    ("nitropoly", "NitroPoly", "Modeling/NitroPoly/nitropoly.py",
     "Selection, connect, topology and loop tools in one window."),
)


def _show_script(script):
    """Load `script` fresh (so a deploy needs no Maya restart) and open its window."""
    path = os.path.join(_ROOT, script)
    name = "gs_tools_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.show()


def _openers():
    """tool id -> (label, open it), for every tool this tab has a button for."""
    openers = {}
    for tool_id, label, command, _menu_path, _purpose in MAYA_EDITORS:
        openers[tool_id] = (label, lambda c=command: mel.eval(c))
    for tool_id, label, script, _purpose in GENERAL + MODELING:
        if os.path.isfile(os.path.join(_ROOT, script)):
            openers[tool_id] = (label, lambda s=script: _show_script(s))
    return openers


def open_tool(tool_id, source):
    """Open one of this tab's tools and report the use. False when the id isn't one of them."""
    opener = _openers().get(tool_id)
    if opener is None:
        return False
    label, open_it = opener
    with gs_usage.using(tool_id, label, source):
        open_it()
    return True


class ToolsTab(QtWidgets.QWidget):

    def __init__(self, log, parent=None):
        super(ToolsTab, self).__init__(parent)
        self.log = log
        log.set_hint("Opens PureTool, Maya's editors and the modeling tools.")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        openers = _openers()

        general = Section("General", "tools_general", "Tools for any kind of work.")
        for tool_id, label, _script, purpose in GENERAL:
            if tool_id not in openers:
                continue
            button = big_button(label, purpose)
            button.clicked.connect(lambda *_args, t=tool_id: self._open(t))
            general.body_layout.addWidget(button)
            hint = field_label(purpose)
            hint.setWordWrap(True)
            general.body_layout.addWidget(hint)
        layout.addWidget(general)

        editors = Section("Maya Editors", "tools_maya_editors", "Maya's own editors.")
        for tool_id, label, _command, menu_path, purpose in MAYA_EDITORS:
            button = big_button(label, "Also in Maya's menus: {}".format(menu_path))
            button.clicked.connect(lambda *_args, t=tool_id: self._open(t))
            editors.body_layout.addWidget(button)
            hint = field_label(purpose)
            hint.setWordWrap(True)
            editors.body_layout.addWidget(hint)
        layout.addWidget(editors)

        modeling = Section("Modeling", "tools_modeling", "Modeling tools, each in a window of its own.")
        buttons = []
        for tool_id, label, _script, purpose in MODELING:
            if tool_id not in openers:
                continue
            button = big_button(label, purpose)
            button.clicked.connect(lambda *_args, t=tool_id: self._open(t))
            buttons.append(button)
        for index in range(0, len(buttons), 2):
            pair = buttons[index:index + 2]
            if len(pair) == 2:
                modeling.body_layout.addLayout(button_pair(*pair))
            else:
                modeling.body_layout.addWidget(pair[0])
        if buttons:
            layout.addWidget(modeling)

    def _open(self, tool_id):
        try:
            open_tool(tool_id, "panel")
        except Exception:
            traceback.print_exc()
            self.log("{} couldn't open. The Script Editor says why.".format(_openers()[tool_id][0]),
                     "error")


GROUP = Group("Tools", (Tab("Tools", ToolsTab),))
