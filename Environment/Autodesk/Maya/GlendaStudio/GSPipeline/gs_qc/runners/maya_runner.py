# -*- coding: utf-8 -*-
"""QC runner for Maya, started by the QC machine's worker:

    mayapy maya_runner.py in.json out.json

Opens each file of in.json (gs-qc-runner-in v1) without running script nodes or loading
references, runs its checks, and rewrites out.json (gs-qc-runner-out v1) after every file, so a
crash loses only the file being checked. Never saves. Contract: gs-quality-control contract/qc.md.
Before opening files it loads the studio-only plug-ins (studio/gs_plugins.py, when deployed), so
a file saved with them (Arnold's settings) opens without errors. The worker sets
MAYA_SKIP_USERSETUP_PY and MAYA_MODULE_PATH, so nothing else loads, and MAYA_DISABLE_CER, so a
crash never leaves an error-report dialog on the QC machine.
"""

import json
import os
import re
import sys
import traceback

GSPIPELINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STUDIO = os.path.join(os.path.dirname(GSPIPELINE), "studio")
for folder in (os.path.join(GSPIPELINE, "_core"), GSPIPELINE):
    if folder not in sys.path:
        sys.path.insert(0, folder)


def _version(installed):
    """'Autodesk MAYA 2026.3.2' -> '2026.3.2'."""
    match = re.search(r"\d{4}(\.\d+)*", installed)
    return match.group(0) if match else installed


def write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def main(in_path, out_path):
    with open(in_path, encoding="utf-8") as f:
        job = json.load(f)
    if job.get("format") != "gs-qc-runner-in" or job.get("version") != 1:
        raise SystemExit("{} is not gs-qc-runner-in v1".format(in_path))

    import maya.standalone
    maya.standalone.initialize(name="python")
    try:
        _check_files(job, out_path)
    finally:
        # Leaving without this (os._exit included) crashes Maya on the way out: a crash dump
        # and an error-report dialog per run (checked 2026-12-17, Maya 2026).
        maya.standalone.uninitialize()


def _load_studio_plugins(cmds):
    if not os.path.isfile(os.path.join(STUDIO, "gs_plugins.py")):
        return
    sys.path.insert(0, STUDIO)
    import gs_plugins
    for name in gs_plugins.names(cmds.about(apiVersion=True) // 10000):
        try:
            cmds.loadPlugin(name, quiet=True)
        except RuntimeError as e:
            print("Couldn't load {}: {}".format(name, e))


def _check_files(job, out_path):
    import maya.cmds as cmds
    import gs_qc

    _load_studio_plugins(cmds)

    out = {"format": "gs-qc-runner-out", "version": 1,
           "runtime": {"id": job["runtime"], "version": _version(cmds.about(installedVersion=True))},
           "files": []}
    write(out_path, out)
    for item in job["files"]:
        done = {"depotFile": item["depotFile"], "error": None, "checks": []}
        cmds.file(new=True, force=True)
        try:
            cmds.file(item["path"], open=True, force=True, executeScriptNodes=False,
                      loadReferenceDepth="none", prompt=False)
        except Exception as e:
            done["error"] = {"code": "qc_open_failed", "message": "Maya couldn't open the file: {}".format(e),
                             "log": traceback.format_exc()}
        if done["error"] is None:
            ctx = {"path": item["path"], "depotFile": item["depotFile"], "rev": item["rev"],
                   "change": item["change"], "project": job["project"], "category": job["category"]}
            for check_id in item["checks"]:
                error, rules = gs_qc.run_check(job["checks"][check_id]["entry"], ctx)
                done["checks"].append({"check": check_id, "error": error, "rules": rules})
        out["files"].append(done)
        write(out_path, out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
