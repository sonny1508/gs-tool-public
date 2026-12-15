# -*- coding: utf-8 -*-
"""
GS Pipeline panel > File I/O > Transfer: move an FBX between DCCs, either through
this user's tools folder (Local) or through the studio share (Server).

Local is one shared file per user,
%LOCALAPPDATA%\\GSApplication\\GSPipeline\\FileTransferFbx\\transfer.fbx, whichever DCC
wrote it or reads it - the same path the Blender and 3ds Max tools use. Server files
name only the two artists: [sender]_to_[receiver].fbx, in the sender's folder.
Beside each FBX, a .json of the same name says which app and version wrote it,
and that scene's linear unit.
The tab shows those files with that app and when they were written, so a stale
one is obvious before it is imported. A file from a Z-up app has the FBX's axis
turn moved into its geometry on import (AXES).

All FBX settings live in _core/gs_fbx.py (the 'transfer' preset), shared with
File Export, so the two can't leak sticky plug-in state into each other.
"""

import csv
import datetime
import getpass
import json
import os
import subprocess
import sys
import time
import traceback

import maya.api.OpenMaya as om
import maya.cmds as cmds

_CORE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_core")
if _CORE not in sys.path:
    sys.path.append(_CORE)

import gs_fbx  # noqa: E402
import gs_paths  # noqa: E402
import gs_usage  # noqa: E402
from gs_qt import QtCore, QtWidgets, run_in_thread  # noqa: E402

from gs_panel.framework import (ElidedLabel, Group, Section, Tab, big_button,  # noqa: E402
                                button_pair, field_label, icon_button, subheading)

# ============================================================================
# CONFIGURATION
# ============================================================================

FBX_PRESET = "transfer"
TOOL_ID = "file_transfer"
TOOL_NAME = "File Transfer"
FILE_EXTENSION = ".fbx"

SERVER_PATH = r"\\192.168.1.210\Temp\GSPipeline\FileTransferFbx"
USER_CSV = r"\\192.168.1.210\Pipeline\Library\Data\Data_Computer_Update.csv"
CSV_USER_COLUMN = "User"

# Local hand-off, shared with the Blender and 3ds Max tools.
LOCAL_FOLDER = "FileTransferFbx"
LOCAL_FILENAME = "transfer"

# The .json beside an FBX is written just after it. One older than its FBX by more
# than this belongs to an earlier export: the FBX was rewritten by a tool that
# doesn't write one, so its app is unknown.
SOURCE_SLACK = 2.0

FOLDER_ICON = ":/fileOpen.png"

# Import options: (optionVar, label, default, tooltip). Remembered between sessions.
IMPORT_OPTIONS = (
    ("gs_file_transfer_smoothing", "Smoothing Groups", True,
     "Rebuild soft/hard edges from the FBX smoothing groups.\n"
     "Maya and 3ds Max exports carry them; Blender exports don't."),
    ("gs_file_transfer_unlock_normals", "Unlock Normals", False,
     "Unlock the imported normals so Maya recomputes them."),
    ("gs_file_transfer_add_new", "Add As New Objects", False,
     "On: bring the FBX in as new nodes.\n"
     "Off: merge it into existing nodes with the same name."),
)

# The other artist picked last session.
OPTVAR_USER = "GS_FileTransfer_LastUser"

# Mouse back over the tab re-reads the file rows, at most this often (seconds).
REFRESH_ON_HOVER_AFTER = 5.0


class TransferError(Exception):
    """A problem the artist can fix. The message says how."""


# ============================================================================
# USER LIST
# ============================================================================

def normalize_username(raw):
    """
    'GLENDASTUDIO01\\son.ha.01 (locked)' -> 'son.ha.01'.

    The PDQ-deployed CSV stores the domain and a lock marker; what's left must
    match getpass.getuser(), since it names the server files.
    """
    if not raw:
        return ""
    name = raw.strip()
    paren = name.find("(")
    if paren != -1:
        name = name[:paren]
    name = name.strip()
    for sep in ("\\", "/"):
        if sep in name:
            name = name.rsplit(sep, 1)[-1]
    return name.strip()


def _find_user_column(fieldnames):
    """Which CSV column holds usernames, tolerating header variations."""
    if not fieldnames:
        return None
    candidates = [CSV_USER_COLUMN.lower(), "user", "username", "name", "users", "user_name"]
    for candidate in candidates:
        for field in fieldnames:
            if field and field.strip().lower() == candidate:
                return field
    return None


def load_users():
    """
    The artists in the PDQ computer/user CSV on the share, sorted.

    Returns (users, problem): problem is None, or why the list is empty. Never
    touches Maya, so it can run on a worker thread: an unreachable share can
    block for tens of seconds.
    """
    if not os.path.isfile(USER_CSV):
        return [], "User list not found at {}".format(USER_CSV)

    users = set()
    try:
        # utf-8-sig strips the BOM PDQ writes; without it the first header reads
        # as '\ufeffUser' and the column lookup fails.
        with open(USER_CSV, "r", encoding="utf-8-sig", newline="") as csv_file:
            sample = csv_file.read(1024)
            csv_file.seek(0)
            try:
                reader = csv.DictReader(csv_file, dialect=csv.Sniffer().sniff(sample, delimiters=",;\t|"))
            except csv.Error:
                reader = csv.DictReader(csv_file, delimiter=",")
            column = _find_user_column(reader.fieldnames)
            if not column:
                return [], "No user column in {}".format(USER_CSV)
            for row in reader:
                name = normalize_username(row.get(column, ""))
                if name:
                    users.add(name)
    except (IOError, OSError, csv.Error, UnicodeDecodeError) as exc:
        return [], "Couldn't read the user list: {}".format(exc)

    return sorted(users, key=lambda name: name.lower()), None


# ============================================================================
# FILES
# ============================================================================

def current_user():
    return getpass.getuser()


def local_file():
    return gs_paths.user_data_dir(LOCAL_FOLDER, LOCAL_FILENAME + FILE_EXTENSION)


def server_file(sender, receiver):
    """[sender]_to_[receiver].fbx, in the sender's folder. No application in the name."""
    return os.path.join(SERVER_PATH, sender, "{}_to_{}{}".format(sender, receiver, FILE_EXTENSION))


def describe_time(mtime):
    """'Today 14:32', 'Yesterday 09:10' or '12 Nov 09:10'."""
    when = datetime.datetime.fromtimestamp(mtime)
    today = datetime.date.today()
    if when.date() == today:
        day = "Today"
    elif when.date() == today - datetime.timedelta(days=1):
        day = "Yesterday"
    else:
        day = "{} {}".format(when.day, when.strftime("%b"))
    return "{} {}".format(day, when.strftime("%H:%M"))


def source_file(fbx_path):
    """The .json beside an FBX that names the app that wrote it."""
    return os.path.splitext(fbx_path)[0] + ".json"


# cmds.currentUnit's linear units by name.
_UNIT_NAMES = {"mm": "millimeter", "cm": "centimeter", "m": "meter", "km": "kilometer",
               "in": "inch", "ft": "foot", "yd": "yard", "mi": "mile"}


def scene_unit():
    unit = cmds.currentUnit(query=True, linear=True)
    return _UNIT_NAMES.get(unit, unit)


def write_source(fbx_path):
    with open(source_file(fbx_path), "w", encoding="utf-8") as handle:
        json.dump({"app": "Maya", "version": cmds.about(version=True),
                   "unit": scene_unit()}, handle)


def read_source_data(fbx_path, fbx_mtime):
    """The .json's contents, or None when it is missing, unreadable or older than its FBX.
    File system only."""
    path = source_file(fbx_path)
    try:
        if os.path.getmtime(path) + SOURCE_SLACK < fbx_mtime:
            return None
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def read_source(fbx_path, fbx_mtime):
    """'Maya 2026 \u00b7 centimeter', 'Blender 4.5.3 \u00b7 meter'..., or None when unknown. File system only."""
    data = read_source_data(fbx_path, fbx_mtime) or {}
    name = " ".join(str(data[key]) for key in ("app", "version") if data.get(key))
    if name and data.get("unit"):
        name += u" \u00b7 " + str(data["unit"])
    return name or None


def source_app(fbx_path):
    """'Maya', 'Blender', '3ds Max', or None when unknown."""
    try:
        data = read_source_data(fbx_path, os.path.getmtime(fbx_path))
    except OSError:
        return None
    return str(data["app"]) if data and data.get("app") else None


def file_info(path):
    """(when written, app that wrote it) for the file at `path`; (None, None) if there is none."""
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None, None
    return describe_time(mtime), read_source(path, mtime)


def show_in_explorer(path):
    """Open the file's folder in Explorer, with the file selected."""
    subprocess.Popen('explorer /select,"{}"'.format(os.path.normpath(path)))


# ============================================================================
# AXES
# ============================================================================
# Blender's exporter and Autodesk's FBX plug-ins turn between up axes by rotating
# the root objects, so a file from a Z-up app lands in Maya with a 90 deg X on its
# roots and the source app's rotations re-read in the wrong axes. After import that
# turn is moved into the geometry: nothing moves, and every object reads the
# rotation, scale and pivot it had in the source app, in Maya's axes.

# The up axis of each app that writes transfer files (its .json's "app"). Same table
# in the Blender and 3ds Max tools.
APP_UP_AXIS = {"Maya": "y", "Blender": "z", "3ds Max": "z"}

# Carries Z-up geometry into Y-up: +Z becomes +Y, +Y becomes -Z (rotate X -90).
_Z_UP_TO_Y_UP = om.MMatrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))

# Every channel the step rewrites; a node with one locked or driven is left alone.
_CHANNELS = ("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz",
             "shxy", "shxz", "shyz", "rax", "ray", "raz")


def axis_turn(app):
    """The matrix carrying the source app's geometry into this scene's axes, or None
    when the import leaves no turn to move."""
    if APP_UP_AXIS.get(app) == "z" and cmds.upAxis(query=True, axis=True) == "y":
        return _Z_UP_TO_Y_UP
    return None


def _transforms():
    return [node for node in cmds.ls(type="transform", long=True) or []
            if cmds.nodeType(node) != "joint"]


def local_matrices():
    """{transform: local matrix}, to find afterwards what an import added or changed."""
    return {node: cmds.getAttr(node + ".matrix") for node in _transforms()}


def imported_transforms(before):
    """Transforms added or changed since `before` (local_matrices()) and everything under
    them, which would otherwise move with their parent's turn. Parents first."""
    changed = {node for node in _transforms() if before.get(node) != cmds.getAttr(node + ".matrix")}
    if changed:
        below = cmds.listRelatives(list(changed), allDescendents=True, type="transform",
                                   fullPath=True) or []
        changed.update(node for node in below if cmds.nodeType(node) != "joint")
    return sorted(changed, key=lambda node: node.count("|"))


def _why_not_turned(node):
    """Why the turn stays on this node, or None."""
    if len(cmds.listRelatives(node, allParents=True, fullPath=True) or []) > 1:
        return "instanced"
    for channel in _CHANNELS:
        if not cmds.getAttr("{}.{}".format(node, channel), settable=True):
            return "{} is locked or driven".format(channel)
    for shape in cmds.listRelatives(node, shapes=True, fullPath=True) or []:
        kind = cmds.nodeType(shape)
        if kind == "locator":
            continue
        if kind != "mesh":
            return "has a {}".format(kind)
        if cmds.getAttr(shape + ".intermediateObject"):
            return "has construction history"
        if len(cmds.listRelatives(shape, allParents=True, fullPath=True) or []) > 1:
            return "its mesh is instanced"
        if cmds.ls(cmds.listHistory(shape, pruneDagObjects=True) or [], type="geometryFilter"):
            return "has a deformer"
    return None


def _ui_degrees(radians):
    return om.MAngle(radians).asUnits(om.MAngle.uiUnit())


def _turn_mesh(node, shape, turn):
    """Rotate a mesh by `turn` in its object space, locked normals with it, through
    Freeze Transformations on a temporary parent: undoable, unlike om2 edits."""
    holder = node + "|" + cmds.createNode("transform", name="gs_transfer_turn#", parent=node,
                                          skipSelect=True).split("|")[-1]
    name = shape.split("|")[-1]
    cmds.parent(shape, holder, shape=True, relative=True)
    rotation = om.MTransformationMatrix(turn).rotation()
    cmds.setAttr(holder + ".rotate", *[_ui_degrees(a) for a in (rotation.x, rotation.y, rotation.z)])
    cmds.makeIdentity(holder, apply=True, rotate=True, normal=0)
    cmds.parent(holder + "|" + name, node, shape=True, relative=True)
    cmds.delete(holder)


def _set_local(node, matrix):
    """Set the node's channels to `matrix`, with zero pivots and rotate axis."""
    xform = om.MTransformationMatrix(matrix)
    rotation = xform.rotation()
    rotation.reorderIt(cmds.getAttr(node + ".rotateOrder"))
    ui_length = om.MDistance(1.0, om.MDistance.kCentimeters).asUnits(om.MDistance.uiUnit())
    cmds.setAttr(node + ".translate", *[v * ui_length for v in xform.translation(om.MSpace.kTransform)])
    cmds.setAttr(node + ".rotate", *[_ui_degrees(a) for a in (rotation.x, rotation.y, rotation.z)])
    cmds.setAttr(node + ".scale", *xform.scale(om.MSpace.kTransform))
    cmds.setAttr(node + ".shear", *xform.shear(om.MSpace.kTransform))
    cmds.setAttr(node + ".rotateAxis", 0, 0, 0)


def _pivots(node):
    """(rotate pivot, scale pivot) in object space, or None when there are none to keep."""
    rotate_pivot = cmds.xform(node, query=True, objectSpace=True, rotatePivot=True)
    scale_pivot = cmds.xform(node, query=True, objectSpace=True, scalePivot=True)
    offsets = (list(cmds.getAttr(node + ".rotatePivotTranslate")[0])
               + list(cmds.getAttr(node + ".scalePivotTranslate")[0]))
    if any(abs(v) > 1e-9 for v in rotate_pivot + scale_pivot + offsets):
        return rotate_pivot, scale_pivot
    return None


def turn_into_geometry(nodes, turn):
    """
    Move the import's axis turn off `nodes` (parents first) and into their meshes.

    Each node's world matrix W becomes K*W, K = turn inverted, and its meshes and
    pivots are turned by `turn` in object space: nothing moves in the scene, and
    every node reads its source app's rotation in this scene's axes.
    Returns (node, why) for each node left as it was.
    """
    inverse = turn.inverse()
    worlds = {node: om.MMatrix(cmds.getAttr(node + ".worldMatrix[0]")) for node in nodes}
    skipped = []
    for node in nodes:
        why = _why_not_turned(node)
        if why:
            skipped.append((node, why))
            continue
        pivots = _pivots(node)
        if pivots:
            cmds.xform(node, zeroTransformPivots=True)
        for shape in cmds.listRelatives(node, shapes=True, fullPath=True, type="mesh") or []:
            _turn_mesh(node, shape, turn)
        parent_inverse = om.MMatrix(cmds.getAttr(node + ".parentInverseMatrix[0]"))
        _set_local(node, inverse * worlds[node] * parent_inverse)
        if pivots:
            rotate_pivot, scale_pivot = (list(om.MPoint(p) * turn)[:3] for p in pivots)
            cmds.xform(node, objectSpace=True, preserve=True,
                       rotatePivot=rotate_pivot, scalePivot=scale_pivot)
    return skipped


def import_transfer(file_path, smoothing_groups, unlock_normals, add_as_new):
    """
    Import a transfer file into the scene, as one undo step.

    Returns (app, turned, skipped): the app that wrote it (None if unknown), how
    many nodes had the axis turn moved into their geometry, and (node, why) for
    those that kept it.
    """
    if not os.path.isfile(file_path):
        raise TransferError("Nothing to import yet.")
    app = source_app(file_path)
    turn = axis_turn(app)
    cmds.undoInfo(openChunk=True, chunkName="gs_file_transfer_import")
    try:
        before = local_matrices() if turn is not None else None
        gs_fbx.import_file(file_path, preset=FBX_PRESET, smoothing_groups=smoothing_groups,
                           unlock_normals=unlock_normals, add_as_new=add_as_new)
        if turn is None:
            return app, 0, []
        nodes = imported_transforms(before)
        skipped = turn_into_geometry(nodes, turn)
        return app, len(nodes) - len(skipped), skipped
    finally:
        cmds.undoInfo(closeChunk=True)


def export_transfer(file_path):
    """Export the selection to a transfer file, and the .json naming this Maya beside it."""
    if not cmds.ls(selection=True):
        raise TransferError("Select the objects to export first.")
    folder = os.path.dirname(file_path)
    if not os.path.isdir(folder):
        try:
            os.makedirs(folder)
        except OSError:
            raise TransferError("Couldn't create {}. Check you can reach it.".format(folder))
    gs_fbx.export_selection(file_path, preset=FBX_PRESET)
    try:
        write_source(file_path)
    except (IOError, OSError):
        traceback.print_exc()
        cmds.warning("[GS Pipeline] {}: couldn't write {}; the receiver won't see which app "
                     "this came from.".format(TOOL_NAME, source_file(file_path)))


# ============================================================================
# TAB
# ============================================================================

class FileRow(QtWidgets.QWidget):
    """One file on two lines: its name and a folder button, then the app that wrote it
    and when."""

    show_requested = QtCore.Signal(str)

    def __init__(self, label, tooltip, parent=None):
        super(FileRow, self).__init__(parent)
        self.setToolTip(tooltip)
        self._path = None
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(0)
        self._label = field_label(label)
        self._name = ElidedLabel()
        self._folder = icon_button(FOLDER_ICON, "Show the file in Explorer.")
        self._folder.clicked.connect(lambda *_args: self.show_requested.emit(self._path or ""))
        self._source = QtWidgets.QLabel()
        self._time = QtWidgets.QLabel()
        self._time.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        details = QtWidgets.QHBoxLayout()
        details.setContentsMargins(0, 0, 0, 0)
        details.setSpacing(6)
        details.addWidget(self._source, 1)
        details.addWidget(self._time)
        grid.addWidget(self._label, 0, 0)
        grid.addWidget(self._name, 0, 1)
        grid.addWidget(self._folder, 0, 2)
        grid.addLayout(details, 1, 1, 1, 2)
        grid.setColumnStretch(1, 1)
        # Only once it has a parent: showing a parentless widget opens it as a window.
        self._label.setVisible(bool(label))
        self._folder.setEnabled(False)

    def label_widget(self):
        return self._label

    def show_file(self, path, when, source):
        """`when`, `source` are file_info(path): None when nothing has been written there yet."""
        self._path = path
        self._name.set_full_text(os.path.basename(path))
        self._name.setToolTip(path)
        self._folder.setEnabled(bool(when))
        self._source.setText(source or ("App unknown" if when else ""))
        self._source.setEnabled(bool(source))
        self._time.setText(when or "none yet")
        self._time.setEnabled(bool(when))
        font = self._time.font()
        font.setBold(bool(when))
        self._time.setFont(font)

    def show_message(self, text):
        self._path = None
        self._name.set_full_text(text)
        self._name.setToolTip("")
        self._folder.setEnabled(False)
        self._source.setText("")
        self._time.setText("")


class TransferTab(QtWidgets.QWidget):

    def __init__(self, log):
        super(TransferTab, self).__init__()
        self._log = log
        self._ready = False            # show / hover events before the end of __init__ are ignored
        self._users = []
        self._users_loaded = False
        self._picked = None            # the other artist, once a valid one is picked
        self._server_request = 0       # drops server row results that arrive out of date
        self._last_refresh = 0.0
        self._build()
        log.set_hint("Import or Export through Local (this machine) or Server (another artist).")
        self._ready = True
        self._refresh_local()
        self._load_users()

    # -- layout --------------------------------------------------------------
    def _build(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        root.addWidget(self._build_settings())
        root.addWidget(self._build_local())
        root.addWidget(self._build_server())

        me = field_label("Signed in as {}".format(current_user()))
        me.setAlignment(QtCore.Qt.AlignRight)
        root.addWidget(me)

    def _build_settings(self):
        card = Section("Settings", "transfer_settings", "How transfers run, Local and Server alike.")
        # One group per direction, so export settings can sit under their own heading.
        card.body_layout.addWidget(subheading("Import"))
        grid = QtWidgets.QGridLayout()
        grid.setContentsMargins(4, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        card.body_layout.addLayout(grid)
        self._options = {}
        for index, (key, label, default, tooltip) in enumerate(IMPORT_OPTIONS):
            check = QtWidgets.QCheckBox(label)
            check.setToolTip(tooltip)
            check.setChecked(bool(cmds.optionVar(query=key)) if cmds.optionVar(exists=key) else default)
            check.toggled.connect(
                lambda *_args, k=key, c=check: cmds.optionVar(intValue=(k, int(c.isChecked()))))
            grid.addWidget(check, index, 0)
            self._options[key] = check
        return card

    def _build_local(self):
        card = Section("Local", "transfer_local",
                       "Hand off through this machine's temp folder, to or from any DCC.")
        self._local_row = FileRow("", "The shared local file: the app that exported it, and when.")
        self._local_row.show_requested.connect(self._show_in_explorer)
        card.body_layout.addWidget(self._local_row)
        import_button = big_button("Import", "Import the last local export, from any DCC.")
        export_button = big_button("Export", "Export the selection for any DCC on this machine.")
        import_button.clicked.connect(lambda *_args: self._run(self._local_import, "local_import"))
        export_button.clicked.connect(lambda *_args: self._run(self._local_export, "local_export"))
        card.body_layout.addLayout(button_pair(import_button, export_button))
        return card

    def _build_server(self):
        card = Section("Server", "transfer_server", "Hand off through the studio share.")
        refresh = icon_button(":/refresh.png", "Check the files again (and the user list, if it didn't load).")
        refresh.clicked.connect(lambda *_args: self.refresh(force_users=True))
        card.add_header_widget(refresh)
        layout = card.body_layout

        # One searchable picker: type any part of a name, then pick from the list.
        user_row = QtWidgets.QHBoxLayout()
        user_row.setSpacing(6)
        user_label = field_label("User")
        self._user_combo = QtWidgets.QComboBox()
        self._user_combo.setEditable(True)
        self._user_combo.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        self._user_combo.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self._user_combo.setMinimumContentsLength(8)
        self._user_combo.setToolTip("Who you send to and receive from. Type to search.")
        self._user_combo.lineEdit().setPlaceholderText("Loading users...")
        self._user_model = QtCore.QStringListModel(self)
        completer = QtWidgets.QCompleter(self._user_model, self)
        completer.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
        completer.setFilterMode(QtCore.Qt.MatchContains)
        completer.setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
        self._user_combo.setCompleter(completer)
        self._user_combo.currentTextChanged.connect(self._on_user_text)
        self._user_combo.lineEdit().editingFinished.connect(self._on_user_edited)
        user_row.addWidget(user_label)
        user_row.addWidget(self._user_combo, 1)
        layout.addLayout(user_row)

        self._received_row = FileRow("Received", "What the picked user sent you, from which app, and when.")
        self._sent_row = FileRow("Sent", "What you last sent the picked user, from which app, and when.")
        self._received_row.show_requested.connect(self._show_in_explorer)
        self._sent_row.show_requested.connect(self._show_in_explorer)
        # Line the file names up under each other.
        width = max(user_label.sizeHint().width(),
                    self._received_row.label_widget().sizeHint().width(),
                    self._sent_row.label_widget().sizeHint().width())
        for label in (user_label, self._received_row.label_widget(), self._sent_row.label_widget()):
            label.setFixedWidth(width)
        layout.addWidget(self._received_row)
        layout.addWidget(self._sent_row)

        self._server_import = big_button("Import", "Import what the picked user sent you.")
        self._server_export = big_button("Export", "Send the selection to the picked user.")
        self._server_import.clicked.connect(
            lambda *_args: self._run(self._server_import_action, "receive"))
        self._server_export.clicked.connect(
            lambda *_args: self._run(self._server_export_action, "send"))
        layout.addLayout(button_pair(self._server_import, self._server_export))
        self._update_server_enabled()
        return card

    # -- users ---------------------------------------------------------------
    def _load_users(self):
        self._user_combo.setEnabled(False)
        self._received_row.show_message("Loading users...")
        self._sent_row.show_message("")
        run_in_thread(self, load_users, self._on_users_loaded)

    def _on_users_loaded(self, result, error):
        users, problem = result if result else ([], "Couldn't read the user list, see the Script Editor.")
        self._users = users
        self._users_loaded = True
        self._user_model.setStringList(users)
        self._user_combo.blockSignals(True)
        self._user_combo.clear()
        self._user_combo.addItems(users)
        self._user_combo.blockSignals(False)
        self._user_combo.setEnabled(bool(users))
        self._user_combo.lineEdit().setPlaceholderText("Search users..." if users else "User list unavailable")

        if problem:
            self._log("User list unavailable. Check the share, then press refresh.", "warn")
            self._log.detail(problem)
            self._user_combo.setEditText("")
            self._pick(None)
            return
        self._log.detail("{} users from {}".format(len(users), USER_CSV))

        saved = cmds.optionVar(query=OPTVAR_USER) if cmds.optionVar(exists=OPTVAR_USER) else None
        if saved in users:
            self._user_combo.setCurrentIndex(users.index(saved))
            self._pick(saved)
        else:
            self._user_combo.setEditText("")
            self._pick(None)

    def _on_user_text(self, text):
        if text in self._users:
            self._pick(text)

    def _on_user_edited(self):
        """Leaving the field with a partial name puts the picked user back."""
        if self._user_combo.currentText() not in self._users:
            self._user_combo.setEditText(self._picked or "")

    def _pick(self, user):
        if user and user != self._picked:
            cmds.optionVar(stringValue=(OPTVAR_USER, user))
        self._picked = user
        self._update_server_enabled()
        self._refresh_server()

    def _update_server_enabled(self):
        ready = bool(self._picked)
        self._server_import.setEnabled(ready)
        self._server_export.setEnabled(ready)

    # -- file rows -----------------------------------------------------------
    def refresh(self, force_users=False):
        self._last_refresh = time.time()
        self._refresh_local()
        if force_users and self._users_loaded and not self._users:
            self._load_users()
        else:
            self._refresh_server()

    def _refresh_local(self):
        path = local_file()
        self._local_row.show_file(path, *file_info(path))

    def _refresh_server(self):
        if not self._users_loaded:
            return
        if not self._users:
            self._received_row.show_message("Server unavailable")
            self._sent_row.show_message("")
            return
        if not self._picked:
            self._received_row.show_message("Pick a user")
            self._sent_row.show_message("")
            return
        me, other = current_user(), self._picked
        received, sent = server_file(other, me), server_file(me, other)
        self._server_request += 1
        request = self._server_request

        def done(result, _error):
            if request != self._server_request:
                return
            received_info, sent_info = result if result else ((None, None), (None, None))
            self._received_row.show_file(received, *received_info)
            self._sent_row.show_file(sent, *sent_info)

        run_in_thread(self, lambda: (file_info(received), file_info(sent)), done)

    def showEvent(self, event):
        super(TransferTab, self).showEvent(event)
        if self._ready:
            self.refresh()

    def enterEvent(self, event):
        # Another DCC may have written a file since: re-read on the way back in.
        super(TransferTab, self).enterEvent(event)
        if self._ready and time.time() - self._last_refresh > REFRESH_ON_HOVER_AFTER:
            self.refresh()

    # -- actions -------------------------------------------------------------
    def _option(self, index):
        return self._options[IMPORT_OPTIONS[index][0]].isChecked()

    def _show_in_explorer(self, path):
        if path and os.path.isfile(path):
            show_in_explorer(path)
        else:
            self._log("That file isn't there any more.", "warn")
            self.refresh()

    def _import(self, path):
        when, source = file_info(path)
        self._log.detail("File: {} (written {}, from {})".format(
            path, when or "never", source or "an unknown app"))
        self._log.detail("FBX preset '{}': {}".format(FBX_PRESET, ", ".join(
            "{} {}".format(label, "on" if self._option(index) else "off")
            for index, (_key, label, _default, _tip) in enumerate(IMPORT_OPTIONS))))
        app, turned, skipped = import_transfer(path, self._option(0), self._option(1), self._option(2))
        if turned:
            self._log.detail("Axis turn from {} moved into the geometry of {} node(s)".format(app, turned))
        if skipped:
            for node, why in skipped:
                print("[GS Pipeline] {}: {} kept its axis turn ({})".format(TOOL_NAME, node, why))
            self._log("Some objects kept a 90° turn (locked, instanced or deformed). "
                      "The Script Editor lists them.", "warn")

    def _export(self, path):
        self._log.detail("File: {}".format(path))
        self._log.detail("FBX preset '{}', {} selected".format(
            FBX_PRESET, len(cmds.ls(selection=True) or [])))
        export_transfer(path)

    def _local_import(self):
        self._import(local_file())
        return "Imported the local file."

    def _local_export(self):
        self._export(local_file())
        return "Exported for any DCC on this machine."

    def _server_import_action(self):
        self._import(server_file(self._picked, current_user()))
        return "Imported from {}.".format(self._picked)

    def _server_export_action(self):
        self._export(server_file(current_user(), self._picked))
        return "Sent to {}.".format(self._picked)

    def _run(self, action, name):
        """Run one button's action, reporting the result in the log."""
        cmds.waitCursor(state=True)
        error = None
        try:
            self._log(action(), "ok")
        except TransferError as exc:
            self._log(str(exc), "warn")
        except Exception as exc:
            error = exc
            traceback.print_exc()
            self._log("Transfer failed. The Script Editor says why.", "error")
        finally:
            cmds.waitCursor(state=False)
        gs_usage.record(TOOL_ID, TOOL_NAME, "panel", action=name, error=error)
        self.refresh()


GROUP = Group("Transfer", (Tab("Transfer", TransferTab),))
