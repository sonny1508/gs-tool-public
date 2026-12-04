"""GS File Transfer, under File I/O > GS File Transfer.

Moves FBX files between Blender, Maya and 3ds Max, either through this machine's
temp folder (Local) or through the studio share (Server). The tab is the import /
export settings side by side, then a Local section (the shared file, Import and
Export) and a Server section (a user picker, the files in both directions, Import
and Export). Each file row shows the app that wrote it, when, and a button that
shows it in Explorer. No section asks for the other application: transfer files
are plain FBX.

    config.py            file-name contract, folders, FBX settings
    transfer.py          FBX import / export, and the runners both sections share
    source.py            the .json beside each FBX naming the app that wrote it
    smoothing_groups.py  closing open sharp edges for 3ds Max smoothing groups
    server.py            whether the share is reachable, and the user list
    file_status.py       the file rows: what is waiting where, and since when
    ui.py                the tab: properties, operators, drawing
"""
from __future__ import annotations

from ...panel import Group, Tab
from . import file_status, server, ui

GROUP = Group("GS_FILE_TRANSFER", "GS File Transfer",
              (Tab("GS File Transfer", ui.draw_file_transfer),))


def register():
    ui.register()
    server.register()       # fills the user list ui registered


def unregister():
    file_status.unregister()
    server.unregister()
    ui.unregister()
