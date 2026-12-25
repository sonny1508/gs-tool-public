# -*- coding: utf-8 -*-
"""Art QC checks: the registry of projects, categories and steps, and running a check on the open scene.

The GS Pipeline panel's Projects buttons and the QC machine's runners both go through here, so an
artist and the QC machine get the same answer. The interface with the QC machine is
gs-quality-control's contract/qc.md. Nothing here imports Maya.
"""

import importlib
import json
import os
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTRY_PATH = os.path.join(HERE, "registry.json")

OUTCOMES = ("pass", "warning", "fail", "error")
RULE_OUTCOMES = ("pass", "warning", "fail")
LAYOUTS = ("sheet", "scene")        # variants side by side, or the scene as it stands


class RegistryError(Exception):
    pass


def worst(outcomes):
    """The worst of `outcomes` (error > fail > warning > pass); pass for none."""
    return max(outcomes, key=OUTCOMES.index) if outcomes else "pass"


def load_registry(path=REGISTRY_PATH):
    """The registry, checked. Raises RegistryError when it can't be read or breaks a rule."""
    try:
        with open(path, encoding="utf-8") as f:
            registry = json.load(f)
    except (OSError, ValueError) as e:
        raise RegistryError("Can't read {}: {}".format(path, e))
    problems = registry_problems(registry)
    if problems:
        raise RegistryError("{}: {}".format(path, "; ".join(problems)))
    return registry


def registry_problems(registry):
    if registry.get("format") != "gs-qc-registry" or registry.get("version") != 1:
        return ["not a gs-qc-registry v1"]
    problems = []
    runtimes, checks = registry.get("runtimes", {}), registry.get("checks", {})
    for check_id, check in checks.items():
        if not runtimes.get(check.get("runtime"), {}).get("runner"):
            problems.append("check {} has a runtime that runs no checks".format(check_id))
    for project, entry in registry.get("projects", {}).items():
        for category, cat in entry.get("categories", {}).items():
            thumbnail = cat.get("thumbnail")
            drawn_by = [runtimes.get(r, {}).get("thumbnail") for r in thumbnail.get("runtimes", [])] if thumbnail else [True]
            if not drawn_by or not all(drawn_by) or (thumbnail and thumbnail.get("layout") not in LAYOUTS):
                problems.append("{}/{}: bad thumbnail".format(project, category))
            numbers = [step.get("step") for step in cat.get("steps", [])]
            if numbers != list(range(1, len(numbers) + 1)):
                problems.append("{}/{}: steps must be 1, 2, 3, ... in order".format(project, category))
            seen = set()
            for step in cat.get("steps", []):
                for check_id in step.get("checks", []):
                    if check_id not in checks:
                        problems.append("{}/{} step {}: unknown check {}".format(project, category, step.get("step"), check_id))
                    if check_id in seen:
                        problems.append("{}/{}: {} is in two steps".format(project, category, check_id))
                    seen.add(check_id)
    return problems


def steps(registry, project, category):
    """The category's steps, as [{"step": 1, "checks": [...]}, ...], or None when the registry doesn't have it."""
    cat = registry["projects"].get(project, {}).get("categories", {}).get(category)
    return cat["steps"] if cat else None


def validate_rules(rules):
    """Why `rules` isn't a valid list of rules, or None."""
    if not isinstance(rules, list):
        return "returned {}, not a list of rules".format(type(rules).__name__)
    for i, rule in enumerate(rules):
        if not isinstance(rule, dict):
            return "rule {} is not a dict".format(i)
        for key in ("id", "label", "outcome", "message"):
            if not isinstance(rule.get(key), str):
                return "rule {} has no {}".format(i, key)
        if rule["outcome"] not in RULE_OUTCOMES:
            return "rule {} has outcome {!r}".format(rule["id"], rule["outcome"])
    return None


def run_check(entry, ctx):
    """Run one check on the open scene. Returns (error, rules): error is None or
    {"code", "message", "log"}, and rules is [] when there is an error."""
    module_name, _, function_name = entry.partition(":")
    try:
        function = getattr(importlib.import_module(module_name), function_name)
    except Exception:
        return ({"code": "qc_check_missing", "message": "Can't import {}.".format(entry),
                 "log": traceback.format_exc()}, [])
    try:
        rules = function(ctx)
    except Exception as e:
        return ({"code": "qc_check_crashed", "message": "{} failed: {}".format(entry, e),
                 "log": traceback.format_exc()}, [])
    problem = validate_rules(rules)
    if problem:
        return ({"code": "qc_check_crashed", "message": "{} {}.".format(entry, problem), "log": ""}, [])
    return None, rules
