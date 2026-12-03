# -*- coding: utf-8 -*-
"""The tools' per-user folder, %LOCALAPPDATA%\\GSApplication\\GSPipeline, shared by every DCC."""

import os


def user_data_dir(*parts):
    """That folder, or a path inside it. Nothing is created here."""
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local, "GSApplication", "GSPipeline", *parts)


def tools_version():
    """The release the installer stamped (2026-12-03.cc983f4, or dev); None without a stamp."""
    try:
        with open(user_data_dir("VERSION"), encoding="utf-8-sig") as handle:
            return handle.read().strip() or None
    except (IOError, OSError, UnicodeDecodeError):
        return None
