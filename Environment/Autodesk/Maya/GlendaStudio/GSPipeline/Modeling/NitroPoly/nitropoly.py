# -*- coding: utf-8 -*-
"""NitroPoly: selection, mesh, pivot, topology, connect and loop tools for modeling, in one window.

Opened from GS Pipeline panel > Tools > Modeling (Tools/launchers.py). A plain window, so it
can go on PureTool's board.
"""

import html
import importlib
import os
import sys
import traceback

import maya.cmds as cmds

_GSPIPELINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _folder in (_GSPIPELINE, os.path.join(_GSPIPELINE, "_core")):
    if _folder not in sys.path:
        sys.path.append(_folder)

import gs_style  # noqa: E402
from gs_qt import QtCore, QtWidgets, isValid, maya_main_window  # noqa: E402
from Modeling.NitroPoly import actions, core  # noqa: E402

OBJECT_NAME = "GSNitroPoly"
HINT = "Select components, then pick a tool. Each click is one undo."

# Box title -> rows. A row is four columns of cells: an action id, "@setting", "#slot",
# or (cell, columns) for one that spans more than one column.
LAYOUT = (
    ("Selection", (
        ("grow_loop", "shrink_loop", "grow_ring", "shrink_ring"),
        (("@skip", 2), "dot_loop", "dot_ring"),
        ("hard_edges", "uv_edges", "point_to_point", "face_fill"),
    )),
    ("Mesh", (
        ("clean_combine", "clean_detach", "uni_connect", "uni_remove"),
    )),
    ("Pivot && Transform", (
        ("base_pivot", "world_pivot", "unfreeze_translate", "move_to_origin"),
    )),
    ("Topology", (
        (("corner_plus", 2), ("corner_minus", 2)),
        (("@weld", 2), ("edge_extend", 2)),
        (("@bevel", 2), "bevel_plus", "bevel_minus"),
    )),
    ("Connect", (
        ("corner_connect", "end_connect", "distance_connect", "flow_connect"),
        ("vertex_to_edge", "#vertex", "load_vertex", "connect_to_vertex"),
    )),
    ("Stitch", (
        (("#edges", 2), ("load_edges", 2)),
        (("@reach", 2), ("cut_and_stitch", 2)),
    )),
    ("Loops", (
        ("space", "straight", "circle", "geo_poly"),
        ("view_planar", "average_planar", "center", "relax"),
    )),
)

# setting -> (label, minimum, maximum, step, decimals, suffix, tooltip)
SETTING_FIELDS = {
    "skip": ("Skip:", 1, 100, 1, 0, "",
             "Edges (or faces) Dot Loop and Dot Ring leave out between the ones they select."),
    "weld": ("Weld:", 0.01, 1.0, 0.05, 2, " cm",
             "F2 Extend on a corner vertex welds the new corner to a vertex this close."),
    "bevel": ("Amount:", 1, 100, 5, 0, " %",
              "How far each Bevel + or Bevel - click moves the edges."),
    "reach": ("Reach:", 0.1, 100.0, 1.0, 1, " cm",
              "Vertices of the loaded loop this close to an edge cut it."),
}

SLOT_HINTS = {"vertex": "No vertex loaded", "edges": "No edges loaded"}


class NitroPolyWindow(QtWidgets.QDialog):

    def __init__(self, parent=None):
        super(NitroPolyWindow, self).__init__(parent or maya_main_window())
        self.setObjectName(OBJECT_NAME)
        self.setWindowTitle(actions.NAME)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.Tool)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.setSizeGripEnabled(False)
        self._slots = {}
        self._build()
        self._refresh_slots()
        self.ensurePolished()
        self.layout().activate()
        self.setFixedWidth(self.sizeHint().width())
        self._lock_height()

    def _lock_height(self):
        """Fit the height to the content; again whenever the status line wraps differently."""
        self.layout().activate()
        self.setFixedHeight(self.sizeHint().height())

    # ---------------------------------------------------------------- layout

    def _build(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        for title, rows in LAYOUT:
            box = QtWidgets.QGroupBox(title)
            grid = QtWidgets.QGridLayout(box)
            grid.setHorizontalSpacing(6)
            grid.setVerticalSpacing(6)
            for column in range(4):
                grid.setColumnStretch(column, 1)
            for row, cells in enumerate(rows):
                column = 0
                for cell in cells:
                    key, span = cell if isinstance(cell, tuple) else (cell, 1)
                    grid.addWidget(self._cell(key), row, column, 1, span)
                    column += span
            layout.addWidget(box)

        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        self._report("", "info")
        layout.addWidget(self.status)

    def _cell(self, key):
        if key.startswith("@"):
            return self._setting_field(key[1:])
        if key.startswith("#"):
            slot = QtWidgets.QLineEdit()
            slot.setReadOnly(True)
            slot.setFocusPolicy(QtCore.Qt.NoFocus)
            slot.setPlaceholderText(SLOT_HINTS[key[1:]])
            self._slots[key[1:]] = slot
            return slot
        action = actions.get(key)
        button = QtWidgets.QPushButton(action.label)
        button.setToolTip(action.tip)
        if action.primary:
            gs_style.style_button(button, gs_style.STUDIO_RED)
        button.clicked.connect(lambda *_args, i=key: self._run(i))
        return button

    def _setting_field(self, name):
        label, low, high, step, decimals, suffix, tip = SETTING_FIELDS[name]
        if decimals:
            field = QtWidgets.QDoubleSpinBox()
            field.setDecimals(decimals)
        else:
            field = QtWidgets.QSpinBox()
        field.setRange(low, high)
        field.setSingleStep(step)
        field.setSuffix(suffix)
        field.setValue(actions.setting(name))
        field.setToolTip(tip)
        field.valueChanged.connect(lambda value, n=name: actions.set_setting(n, value))
        caption = QtWidgets.QLabel(label)
        caption.setToolTip(tip)
        holder = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(caption)
        row.addWidget(field, 1)
        return holder

    # ---------------------------------------------------------------- running

    def _run(self, action_id):
        action = actions.get(action_id)
        try:
            message = actions.run(action_id, "window")
        except core.UserError as exc:
            self._report(str(exc), "warn")
            return
        except Exception:
            traceback.print_exc()
            self._report("{} failed. The Script Editor says why.".format(action.label), "error")
            return
        self._refresh_slots()
        self._report(message or "", "ok")

    def _refresh_slots(self):
        vertex = actions.loaded_vertex()
        self._slots["vertex"].setText(vertex.split(".")[-1] if vertex else "")
        self._slots["vertex"].setToolTip(vertex or "")
        edges = actions.loaded_edges()
        if edges:
            self._slots["edges"].setText("{} edge{} on {}".format(
                len(edges), "" if len(edges) == 1 else "s", edges[0].split(".")[0].split("|")[-1]))
        else:
            self._slots["edges"].setText("")

    def _report(self, message, level):
        """Show the last result under the boxes; nothing to say puts the hint back."""
        colour = gs_style.LOG_COLOURS.get(level) if message else None
        text = html.escape(message or HINT)
        self.status.setText('<span style="color:{}">{}</span>'.format(colour, text) if colour else text)
        if message and level in ("warn", "error"):
            cmds.warning("[GS Pipeline] {}: {}".format(actions.NAME, message))
        self._lock_height()


def _open_window():
    for widget in maya_main_window().findChildren(QtWidgets.QDialog, OBJECT_NAME):
        if isValid(widget) and widget.isVisible():
            return widget
    return None


def show():
    """Bring up the open NitroPoly, wherever it is (the board included), or open one."""
    window = _open_window()
    if window is not None:
        window.raise_()
        window.activateWindow()
        return window
    importlib.reload(core)
    importlib.reload(actions)
    actions.register_hotkeys()
    window = NitroPolyWindow()
    window.show()
    return window


if __name__ == "__main__":
    show()
