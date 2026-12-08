# -*- coding: utf-8 -*-
"""GS Pipeline panel > File I/O > Export: FBX export for artists, as one file or one file per object."""

import contextlib
import os
import sys
import traceback

import maya.cmds as cmds

_CORE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_core")
if _CORE not in sys.path:
    sys.path.append(_CORE)

import gs_fbx  # noqa: E402
import gs_usage  # noqa: E402
from gs_qt import QtCore, QtWidgets, maya_main_window  # noqa: E402

from gs_panel.framework import (Group, Section, Tab, big_button, button_pair,  # noqa: E402
                                field_label)

# gs_fbx resets the plug-in before applying it, so settings left behind by
# another tool can't leak in.
FBX_PRESET = "asset"
TOOL_ID = "file_export"
TOOL_NAME = "File Export"

# Name the surviving UV set gets when "Keep UVChannel2 only" is on.
UV2_NAME = "UVChannel2"

# optionVars that remember the artist's settings between sessions.
_OPT_PREFIX = "gs_file_export_"


def _short(path):
    return path.split("|")[-1]


def _plural(count, one, many):
    return "{} {}".format(count, one if count == 1 else many)


# ---------------------------------------------------------------------------
# Gathering
# ---------------------------------------------------------------------------
# Every function below takes `log(message, level="info")`; level is one of
# info / ok / warn / error, or detail for lines shown only in a verbose log.

def collect(export_all, log):
    """
    Return (roots, mesh_objects) for the Selection/Everything mode.

    roots are the transforms the artist picked (or every transform in the
    scene); mesh_objects are the full paths of every mesh transform in or
    under them. Returns None, after logging why, when there is nothing to do.
    """
    roots = cmds.ls(type="transform", long=True) if export_all else cmds.ls(selection=True, long=True)
    if not roots:
        log("No objects in the scene." if export_all else "Select what to export first.", "warn")
        return None

    mesh_objects = []
    for obj_path in roots:
        if cmds.objectType(obj_path, isType="transform"):
            if cmds.listRelatives(obj_path, shapes=True, fullPath=True, type="mesh"):
                mesh_objects.append(obj_path)
        children = cmds.listRelatives(obj_path, allDescendents=True, fullPath=True, type="transform") or []
        for child_path in children:
            if (cmds.listRelatives(child_path, shapes=True, fullPath=True, type="mesh")
                    and child_path not in mesh_objects):
                mesh_objects.append(child_path)

    if not mesh_objects:
        log("No meshes to export.", "warn")
        return None

    log("{} from the {}.".format(_plural(len(mesh_objects), "mesh", "meshes"),
                                 "scene" if export_all else "selection"), "detail")
    for obj_path in roots:
        if obj_path not in mesh_objects:
            children = cmds.listRelatives(obj_path, allDescendents=True, fullPath=True, type="transform") or []
            if any(child in mesh_objects for child in children):
                log("Group {}: its meshes are exported.".format(_short(obj_path)), "detail")
    return roots, mesh_objects


def _top_parents(mesh_objects):
    """The top-most ancestor of each mesh, deduplicated, in first-seen order."""
    top_parents = []
    for obj_path in mesh_objects:
        current = obj_path
        while True:
            parent = cmds.listRelatives(current, parent=True, fullPath=True)
            if not parent:
                break
            current = parent[0]
        if current not in top_parents:
            top_parents.append(current)
    return top_parents


# ---------------------------------------------------------------------------
# UVChannel2 only
# ---------------------------------------------------------------------------

def _keep_uv2_only(mesh_objects, state, log):
    """
    Reduce every mesh to a single UV set named UVChannel2, holding what was in
    the *second* UV set by position. Meshes with one UV set keep it, renamed.

    The second set is copied into the first rather than the others simply
    deleted, because Maya refuses to delete a mesh's first (default) UV set.

    Edits the meshes in place: only call it through _uv2_only(), which undoes
    the whole thing once the export is written. Sets state["changed"] before
    the first edit, so a failure part-way through still gets undone.
    """
    no_uvs = moved = single = 0
    seen = set()
    for obj_path in mesh_objects:
        shapes = cmds.listRelatives(obj_path, shapes=True, noIntermediate=True,
                                    fullPath=True, type="mesh") or []
        for shape in shapes:
            if shape in seen:
                continue
            seen.add(shape)

            uv_sets = cmds.polyUVSet(shape, query=True, allUVSets=True) or []
            if not uv_sets:
                no_uvs += 1
                continue

            state["changed"] = True
            first = uv_sets[0]
            if len(uv_sets) >= 2:
                cmds.polyUVSet(shape, copy=True, uvSet=uv_sets[1], newUVSet=first)
                moved += 1
            else:
                single += 1
            cmds.polyUVSet(shape, currentUVSet=True, uvSet=first)
            for uv_set in uv_sets[1:]:
                cmds.polyUVSet(shape, delete=True, uvSet=uv_set)
            if first != UV2_NAME:
                cmds.polyUVSet(shape, rename=True, uvSet=first, newUVSet=UV2_NAME)

    if no_uvs:
        log("{} no UVs, exported without.".format(_plural(no_uvs, "mesh has", "meshes have")), "warn")
    log("{} only: {} from UV set 2, {} with one UV set kept as it is.".format(
        UV2_NAME, _plural(moved, "mesh", "meshes"), single), "detail")


@contextlib.contextmanager
def _uv2_only(mesh_objects, enabled, log):
    """
    Strip the meshes down to UVChannel2 for the duration of the block, then
    put the original UV sets back by undoing the edit as one chunk.

    Working on the originals, not duplicates, keeps the node names in the FBX
    identical to the scene.
    """
    if not enabled:
        yield
        return

    state = {"changed": False}
    cmds.undoInfo(openChunk=True, chunkName="gs_file_export_uv2")
    try:
        _keep_uv2_only(mesh_objects, state, log)
        yield
    finally:
        cmds.undoInfo(closeChunk=True)
        # Only undo when the chunk holds our edits: undoing an empty chunk
        # would undo the artist's previous action instead.
        if state["changed"]:
            cmds.undo()


def uv2_allowed(log):
    """The UV2 option needs undo to put the scene back afterwards."""
    if cmds.undoInfo(query=True, state=True):
        return True
    log("Undo is off in this scene, so the UV sets couldn't be put back after export. "
        "Turn undo on, or untick '{} only'.".format(UV2_NAME), "error")
    return False


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def _export(file_path, log):
    try:
        gs_fbx.export_selection(file_path, preset=FBX_PRESET)
        log("Wrote {}".format(file_path), "detail")
        return True
    except Exception:
        traceback.print_exc()
        log("Couldn't write {}.".format(os.path.basename(file_path)), "error")
        return False


@contextlib.contextmanager
def _keep_selection():
    selection = cmds.ls(selection=True, long=True)
    try:
        yield
    finally:
        if selection:
            cmds.select(selection, replace=True)
        else:
            cmds.select(clear=True)


def _log_settings(log):
    log("FBX preset '{}': FBX 2020, Z up, centimeters, smoothing groups; no animation, "
        "cameras, lights, audio or embedded media.".format(FBX_PRESET), "detail")


def export_single(collected, export_all, file_path, uv2_only, log):
    """Export everything collected together into one FBX file."""
    roots, mesh_objects = collected
    _log_settings(log)

    # Selecting the roots with their hierarchy keeps the groups in the file.
    if export_all:
        roots = _top_parents(mesh_objects)

    with _keep_selection():
        with _uv2_only(mesh_objects, uv2_only, log):
            cmds.select(roots, hierarchy=True, replace=True)
            ok = _export(file_path, log)

    if ok:
        log("Exported {} to {}.".format(_plural(len(mesh_objects), "mesh", "meshes"),
                                         os.path.basename(file_path)), "ok")


def export_separate(collected, export_all, export_folder, by_parent, uv2_only, log):
    """Export one FBX file per mesh (or per top-level parent) into a folder."""
    roots, mesh_objects = collected
    _log_settings(log)

    with _keep_selection():
        with _uv2_only(mesh_objects, uv2_only, log):
            if by_parent:
                # Everything mode: one file per top-level parent. Selection
                # mode: the selected objects are the parents.
                items = _top_parents(mesh_objects) if export_all else roots
            else:
                items = mesh_objects
            done = 0
            for path in items:
                cmds.select(path, hierarchy=by_parent, replace=True)
                if _export(os.path.join(export_folder, "{}.fbx".format(_short(path))), log):
                    done += 1

    failed = len(items) - done
    if failed:
        log("{} written, {} failed. The Script Editor says why.".format(
            _plural(done, "file", "files"), failed), "error")
    else:
        log("Exported {} to {}.".format(_plural(done, "file", "files"), export_folder), "ok")


# ---------------------------------------------------------------------------
# Tab
# ---------------------------------------------------------------------------

def _opt_get(name, default):
    key = _OPT_PREFIX + name
    if cmds.optionVar(exists=key):
        return cmds.optionVar(query=key)
    return default


def _opt_set(name, value):
    key = _OPT_PREFIX + name
    if isinstance(value, str):
        cmds.optionVar(stringValue=(key, value))
    else:
        cmds.optionVar(intValue=(key, int(value)))


class ExportTab(QtWidgets.QWidget):

    def __init__(self, log):
        super(ExportTab, self).__init__()
        self.log = log
        self._build()
        self._load_settings()
        log.set_hint("Pick what to export, then One FBX or Separate FBXs.")

    # -- layout --------------------------------------------------------------
    def _build(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        settings_card = Section("Settings", "export_settings", "What gets exported, and where.")
        form = QtWidgets.QFormLayout()
        settings_card.body_layout.addLayout(form)
        form.setLabelAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(6)

        dir_row = QtWidgets.QHBoxLayout()
        dir_row.setSpacing(4)
        self.dir_edit = QtWidgets.QLineEdit()
        self.dir_edit.setPlaceholderText("Folder for separate FBXs")
        self.dir_edit.setToolTip("Where Separate FBXs go, and where One FBX starts browsing.")
        self.dir_edit.editingFinished.connect(self._save_settings)
        dir_row.addWidget(self.dir_edit, 1)
        browse_button = QtWidgets.QPushButton("Browse...")
        browse_button.clicked.connect(lambda *_args: self._on_browse())
        dir_row.addWidget(browse_button)
        form.addRow(field_label("Export To"), dir_row)

        mode_row = QtWidgets.QHBoxLayout()
        mode_row.setSpacing(16)
        self.selection_radio = QtWidgets.QRadioButton("Selection")
        self.everything_radio = QtWidgets.QRadioButton("Everything")
        self.selection_radio.setChecked(True)
        mode_group = QtWidgets.QButtonGroup(self)
        mode_group.addButton(self.selection_radio)
        mode_group.addButton(self.everything_radio)
        mode_row.addWidget(self.selection_radio)
        mode_row.addWidget(self.everything_radio)
        mode_row.addStretch(1)
        form.addRow(field_label("Export"), mode_row)

        self.uv2_check = QtWidgets.QCheckBox("Keep {} only".format(UV2_NAME))
        self.uv2_check.setToolTip(
            "Export only the 2nd UV set (by position), renamed {}.\n"
            "Your scene is left untouched.".format(UV2_NAME))
        form.addRow(field_label("UVs"), self.uv2_check)
        root.addWidget(settings_card)

        # The two exports, in two equal columns. The card title is the verb.
        export_card = Section("Export", "export_actions")
        export_layout = export_card.body_layout
        self.one_button = big_button(
            "One FBX", "All meshes into a single FBX file. Asks for a file name.")
        self.separate_button = big_button(
            "Separate FBXs", "One FBX per mesh, written to the Export To folder.")
        self.one_button.clicked.connect(
            lambda *_args: self._guarded(self._on_export_one, "export_one"))
        self.separate_button.clicked.connect(
            lambda *_args: self._guarded(self._on_export_separate, "export_separate"))
        export_layout.addLayout(button_pair(self.one_button, self.separate_button))
        self.by_parent_check = QtWidgets.QCheckBox("Group by top-level parent")
        self.by_parent_check.setToolTip(
            "Separate FBXs: one per parent, with all its children, instead of one per mesh.")
        self.by_parent_check.toggled.connect(lambda *_args: self._save_settings())
        by_parent_row = QtWidgets.QHBoxLayout()
        by_parent_row.addStretch(1)
        by_parent_row.addWidget(self.by_parent_check, 1)
        export_layout.addLayout(by_parent_row)
        root.addWidget(export_card)

    # -- settings ------------------------------------------------------------
    def _load_settings(self):
        self.dir_edit.setText(_opt_get("dir", ""))
        (self.everything_radio if _opt_get("everything", 0) else self.selection_radio).setChecked(True)
        self.uv2_check.setChecked(bool(_opt_get("uv2", 0)))
        self.by_parent_check.setChecked(bool(_opt_get("by_parent", 0)))

    def _save_settings(self):
        _opt_set("dir", self.dir_edit.text().strip())
        _opt_set("everything", self.everything_radio.isChecked())
        _opt_set("uv2", self.uv2_check.isChecked())
        _opt_set("by_parent", self.by_parent_check.isChecked())

    # -- actions -------------------------------------------------------------
    def _guarded(self, action, name):
        cmds.waitCursor(state=True)
        error = None
        try:
            action()
        except Exception as exc:
            error = exc
            traceback.print_exc()
            self.log("Export failed. The Script Editor says why.", "error")
        finally:
            cmds.waitCursor(state=False)
        gs_usage.record(TOOL_ID, TOOL_NAME, "panel", action=name, error=error)

    def _export_folder(self):
        folder = self.dir_edit.text().strip()
        return folder if folder and os.path.isdir(folder) else ""

    def _begin(self):
        """Common start of both exports; returns the collected meshes or None."""
        self.log.clear()
        self._save_settings()
        if self.uv2_check.isChecked() and not uv2_allowed(self.log):
            return None
        return collect(self.everything_radio.isChecked(), self.log)

    def _on_browse(self):
        # Parented to Maya, not the tab, so the dialog doesn't take on the panel's theme.
        folder = QtWidgets.QFileDialog.getExistingDirectory(
            maya_main_window(), "Select Export Folder", self._export_folder())
        if folder:
            self.dir_edit.setText(os.path.normpath(folder))
            self._save_settings()

    def _on_export_one(self):
        collected = self._begin()
        if not collected:
            return

        # Start the save dialog in the Export To folder, named after the scene.
        scene = cmds.file(query=True, sceneName=True, shortName=True)
        default_name = "{}.fbx".format(os.path.splitext(scene)[0] if scene else "export")
        start = os.path.join(self._export_folder(), default_name)

        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            maya_main_window(), "Export as One FBX", start, "FBX (*.fbx)")
        if not file_path:
            self.log("Export canceled.", "warn")
            return
        if not file_path.lower().endswith(".fbx"):
            file_path += ".fbx"

        export_single(collected, self.everything_radio.isChecked(),
                      os.path.normpath(file_path), self.uv2_check.isChecked(), self.log)

    def _on_export_separate(self):
        folder = self._export_folder()
        if not folder:
            self.log.clear()
            self.log("Pick an Export To folder first.", "warn")
            return

        collected = self._begin()
        if not collected:
            return

        export_separate(collected, self.everything_radio.isChecked(), folder,
                        self.by_parent_check.isChecked(), self.uv2_check.isChecked(), self.log)


GROUP = Group("Export", (Tab("Export", ExportTab),))
