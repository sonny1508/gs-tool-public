# -*- coding: utf-8 -*-
"""GSPipeline panel > Tools > Maya: one click to Maya's own editors that sit deep in its menus."""

import os
import sys
import traceback

import maya.mel as mel

_CORE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_core")
if _CORE not in sys.path:
    sys.path.append(_CORE)

import gs_usage  # noqa: E402
from gs_qt import QtWidgets  # noqa: E402

from gs_panel.framework import Group, Section, Tab, big_button, field_label  # noqa: E402

# (tool id, button label, Maya runtime command, where Maya keeps it, what it is for)
EDITORS = (
    ("file_path_editor", "File Path Editor", "FilePathEditor",
     "Windows > General Editors > File Path Editor",
     "Find missing textures, references and caches, and point them at the right folder."),
)


class MayaToolsTab(QtWidgets.QWidget):

    def __init__(self, log, parent=None):
        super(MayaToolsTab, self).__init__(parent)
        self.log = log
        log.set_hint("Opens Maya's own editors.")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        card = Section("Maya Editors", "tools_maya_editors", "Maya's own editors.")
        for tool_id, label, command, menu_path, purpose in EDITORS:
            button = big_button(label, "Also in Maya's menus: {}".format(menu_path))
            button.clicked.connect(
                lambda *_args, t=tool_id, l=label, c=command: self._open(t, l, c))
            card.body_layout.addWidget(button)
            hint = field_label(purpose)
            hint.setWordWrap(True)
            card.body_layout.addWidget(hint)
        layout.addWidget(card)

    def _open(self, tool_id, label, command):
        error = None
        try:
            mel.eval(command)
        except Exception as exc:
            error = exc
            traceback.print_exc()
            self.log("{} couldn't open. The Script Editor says why.".format(label), "error")
        gs_usage.record(tool_id, label, "panel", error=error)


GROUP = Group("Maya", (Tab("Maya", MayaToolsTab),))
