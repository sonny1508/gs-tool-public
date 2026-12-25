# -*- coding: utf-8 -*-
"""GS Pipeline panel > Projects: a tab per project, a card per category, a "Check Step NN" button
per step, and a Thumbnail button. A project that only has thumbnails is just that button. A step checks the open scene against itself and every step before
it, with the same checks the QC machine runs; the result goes to the Log."""

import os

import maya.cmds as cmds

import gs_qc
import gs_usage
from gs_panel.framework import Category, Group, Section, Tab, big_button, field_label
from gs_qt import QtWidgets

TOOL_ID = "qc_check_step"
TOOL_NAME = "QC Check Step"
LOG_LEVELS = {"pass": "ok", "warning": "warn", "fail": "error", "error": "error"}


def category():
    """The Projects category, or None when this install has no registry (the public tools)."""
    if not os.path.isfile(gs_qc.REGISTRY_PATH):
        return None
    try:
        registry = gs_qc.load_registry()
    except gs_qc.RegistryError as e:
        message = str(e)
        return Category("Projects", (Group("QC", (Tab("QC", lambda log: _broken(log, message)),)),), True)
    groups = [Group(project, (Tab(project, _builder(registry, project)),))
              for project in registry["projects"]]
    return Category("Projects", groups, show_groups=True) if groups else None


def _broken(log, message):
    log(message, "error")
    return field_label("QC registry unreadable.")


def _builder(registry, project):
    return lambda log: ProjectTab(registry, project, log)


def _drawn_here(category):
    return any(r.startswith("maya") for r in category.get("thumbnail", {}).get("runtimes", ()))


def _thumbnail_button(log, as_sheet):
    from gs_thumbnail.button import ThumbnailButton     # studio-only, like the registry
    return ThumbnailButton(log, as_sheet)


def _number(step):
    return "{:02d}".format(step)


class ProjectTab(QtWidgets.QWidget):
    def __init__(self, registry, project, log, parent=None):
        super(ProjectTab, self).__init__(parent)
        self._registry = registry
        self._project = project
        self._log = log
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        categories = registry["projects"][project]["categories"]
        # Its categories are told apart by QC alone; the pictures are the same.
        for as_sheet in sorted({e["thumbnail"]["layout"] == "sheet" for e in categories.values() if not e["steps"] and _drawn_here(e)}):
            layout.addWidget(_thumbnail_button(log, as_sheet))
        for name, entry in categories.items():
            if not entry["steps"]:
                continue
            card = Section(name, "qc_{}_{}".format(project, name))
            for step in entry["steps"]:
                n = step["step"]
                button = big_button("Check Step " + _number(n), "Step 01" if n == 1 else "Steps 01-" + _number(n))
                button.clicked.connect(lambda *_args, c=name, n=n: self._check(c, n))
                card.body_layout.addWidget(button)
            if _drawn_here(entry):
                card.body_layout.addWidget(_thumbnail_button(log, entry["thumbnail"]["layout"] == "sheet"))
            layout.addWidget(card)

    def _check(self, category_name, through):
        scene = cmds.file(query=True, sceneName=True) or ""
        ctx = {"path": scene, "depotFile": None, "rev": None, "change": None,
               "project": self._project, "category": category_name}
        lines, outcomes = [], []
        for step in gs_qc.steps(self._registry, self._project, category_name)[:through]:
            for check_id in step["checks"]:
                check = self._registry["checks"][check_id]
                if not check["runtime"].startswith("maya"):
                    lines.append(("detail", "{}: QC machine only".format(check["label"])))
                    continue
                error, rules = gs_qc.run_check(check["entry"], ctx)
                if error:
                    print(error.get("log", ""))
                    outcomes.append("error")
                    lines.append(("error", "{}: couldn't run (Script Editor)".format(check["label"])))
                    continue
                for rule in rules:
                    outcomes.append(rule["outcome"])
                    if rule["outcome"] == "pass":
                        lines.append(("detail", "{}: ok".format(rule["label"])))
                    else:
                        lines.append((LOG_LEVELS[rule["outcome"]], "{}: {}".format(rule["label"], rule["message"])))
        outcome = gs_qc.worst(outcomes)
        self._log("{} Step {}: {}".format(category_name, _number(through), outcome.capitalize()), LOG_LEVELS[outcome])
        for level, text in lines:
            if level == "detail":
                self._log.detail(text)
            else:
                self._log(text, level)
        gs_usage.record(TOOL_ID, TOOL_NAME, "panel",
                        action="{}/{} step {}".format(self._project, category_name, through),
                        error="a check couldn't run" if outcome == "error" else None)
