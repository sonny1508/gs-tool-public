# -*- coding: utf-8 -*-
"""GS Pipeline panel > Projects: a group per project, a tab per category, a "Check Step NN" button
per step. A step's button checks the open scene against that step and every step before it, with
the same checks the QC machine runs on a review round."""

import html
import os

import maya.cmds as cmds

import gs_qc
import gs_style
import gs_usage
from gs_panel.framework import Category, Group, Section, Tab, big_button, field_label
from gs_qt import QtCore, QtWidgets

TOOL_ID = "qc_check_step"
TOOL_NAME = "QC Check Step"
COLOURS = {"pass": gs_style.LOG_COLOURS["ok"], "warning": gs_style.LOG_COLOURS["warn"],
           "fail": gs_style.LOG_COLOURS["error"], "error": "#c678dd"}
LOG_LEVELS = {"pass": "ok", "warning": "warn", "fail": "error", "error": "error"}


def category():
    """The Projects category, or None when this install has no registry (the public tools)."""
    if not os.path.isfile(gs_qc.REGISTRY_PATH):
        return None
    try:
        registry = gs_qc.load_registry()
    except gs_qc.RegistryError as e:
        message = str(e)
        return Category("Projects", (Group("QC", (Tab("Registry", lambda log: _broken(log, message)),)),))
    groups = []
    for project, entry in registry["projects"].items():
        tabs = [Tab(name, _builder(registry, project, name)) for name in entry["categories"]]
        groups.append(Group(project, tabs))
    return Category("Projects", groups) if groups else None


def _broken(log, message):
    log(message, "error")
    label = field_label("The QC registry can't be read, so no checks can run: " + message)
    label.setWordWrap(True)
    return label


def _builder(registry, project, name):
    return lambda log: ProjectTab(registry, project, name, log)


def _number(step):
    return "{:02d}".format(step)


class ProjectTab(QtWidgets.QWidget):
    def __init__(self, registry, project, category_name, log, parent=None):
        super(ProjectTab, self).__init__(parent)
        self._registry = registry
        self._project = project
        self._category = category_name
        self._log = log
        self._steps = gs_qc.steps(registry, project, category_name)
        key = "qc_{}_{}".format(project, category_name)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        check = Section("Check", key + "_check")
        intro = field_label("Checks the open scene as QA will. A step also checks every step before it.")
        intro.setWordWrap(True)
        check.body_layout.addWidget(intro)
        for step in self._steps:
            n = step["step"]
            button = big_button("Check Step " + _number(n),
                                "Check the open scene against steps 01 to {} of {} {}.".format(
                                    _number(n), project, category_name))
            button.clicked.connect(lambda *_args, n=n: self._check(n))
            check.body_layout.addWidget(button)
        layout.addWidget(check)

        result = Section("Result", key + "_result")
        self._result = QtWidgets.QLabel()
        self._result.setWordWrap(True)
        self._result.setTextFormat(QtCore.Qt.RichText)
        self._result.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self._result.setText(_dim("Press a Check Step button."))
        result.body_layout.addWidget(self._result)
        layout.addWidget(result)

    def _check(self, through):
        scene = cmds.file(query=True, sceneName=True) or ""
        ctx = {"path": scene, "depotFile": None, "rev": None, "change": None,
               "project": self._project, "category": self._category}
        steps = []
        for step in self._steps[:through]:
            checks = []
            for check_id in step["checks"]:
                check = self._registry["checks"][check_id]
                if not check["runtime"].startswith("maya"):
                    checks.append((check["label"], None, {"message": "Runs on the QC machine in {}, not here.".format(
                        check["runtime"])}, []))
                    continue
                error, rules = gs_qc.run_check(check["entry"], ctx)
                outcome = "error" if error else gs_qc.worst([r["outcome"] for r in rules])
                if error:
                    print(error.get("log", ""))
                checks.append((check["label"], outcome, error, rules))
            steps.append((step["step"], gs_qc.worst([c[1] for c in checks if c[1]]), checks))
        outcome = gs_qc.worst([s[1] for s in steps])
        self._result.setText(_render(steps))
        counts = {}
        for _n, _o, checks in steps:
            for _label, check_outcome, error, rules in checks:
                for r in rules:
                    counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
                if error and check_outcome:
                    counts["error"] = counts.get("error", 0) + 1
        summary = ", ".join("{} {}".format(counts[o], o) for o in gs_qc.OUTCOMES if counts.get(o))
        self._log("{} {} step {}: {} ({})".format(self._project, self._category, _number(through),
                                                   outcome.capitalize(), summary or "nothing to check"),
                  LOG_LEVELS[outcome])
        self._log.detail("Scene: " + (scene or "(not saved)"))
        gs_usage.record(TOOL_ID, TOOL_NAME, "panel",
                        action="{}/{} step {}".format(self._project, self._category, through),
                        error=None if outcome != "error" else "a check couldn't run")


def _dim(text):
    return '<span style="color:{}">{}</span>'.format(gs_style.PANEL["text_dim"], html.escape(text))


def _tag(outcome):
    if outcome is None:
        return _dim("Not here")
    return '<b style="color:{}">{}</b>'.format(COLOURS[outcome], outcome.capitalize())


def _render(steps):
    lines = []
    for n, outcome, checks in steps:
        lines.append("<p><b>Step {}</b> &nbsp;{}</p>".format(_number(n), _tag(outcome)))
        if not checks:
            lines.append("<p style='margin-left:12px'>{}</p>".format(_dim("No checks of its own.")))
        for label, check_outcome, error, rules in checks:
            lines.append("<p style='margin-left:12px'>{} &nbsp;{}</p>".format(html.escape(label), _tag(check_outcome)))
            if error:
                lines.append("<p style='margin-left:24px'>{}</p>".format(html.escape(error["message"])))
            for rule in rules:
                text = "{} &nbsp;{}".format(_tag(rule["outcome"]), html.escape(rule["label"]))
                if rule["message"]:
                    text += "<br>{}".format(_dim(rule["message"]))
                lines.append("<p style='margin-left:24px'>{}</p>".format(text))
    return "".join(lines)
