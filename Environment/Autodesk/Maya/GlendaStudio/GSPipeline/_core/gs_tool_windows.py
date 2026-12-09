# -*- coding: utf-8 -*-
"""Which studio tool opened which window, learnt from gs_usage, so PureTool can reopen a tool.

    gs_tool_windows.start()              # at Maya's launch; safe to call again
    gs_tool_windows.tool_id(window)      # 'lod_checker', or None

A use recorded without an action claims the tool windows that appeared since the last
look, and any that appear in the next few seconds (some tools show theirs deferred).
"""

import time

import gs_usage
from gs_qt import QtCore, QtWidgets, isValid, widget_pointer

TICK_MS = 500
CLAIM_SECONDS = 3.0
WINDOW_TYPES = (QtCore.Qt.Window, QtCore.Qt.Dialog, QtCore.Qt.Tool)

_by_key = {}     # window pointer -> tool id, while the window is open
_by_name = {}    # window objectName -> tool id; survives a tool rebuilding its window
_seen = set()
_claim = None    # (tool id, deadline)
_timer = None


def start():
    """Start watching. Does nothing when already watching."""
    global _timer
    if _timer is not None and isValid(_timer):
        return
    gs_usage.add_listener(_on_use)
    _seen.update(key for key, _ in _windows())
    _timer = QtCore.QTimer(QtWidgets.QApplication.instance())
    _timer.setInterval(TICK_MS)
    _timer.timeout.connect(_scan)
    _timer.start()


def tool_id(window):
    """The id of the tool that opened `window`, or None."""
    tool = _by_key.get(widget_pointer(window))
    if tool is None and window.objectName():
        tool = _by_name.get(window.objectName())
    return tool


def _windows():
    found = []
    for window in QtWidgets.QApplication.topLevelWidgets():
        try:
            if not window.isVisible() or window.windowType() not in WINDOW_TYPES:
                continue
            if window.objectName() == "MayaWindow":
                continue
            found.append((widget_pointer(window), window))
        except RuntimeError:
            continue
    return found


def _on_use(tool, name, source, action, error):
    global _claim
    if action is not None or error is not None:
        return
    _claim = (tool, time.time() + CLAIM_SECONDS)
    _scan()


def _scan():
    global _claim
    if _claim is not None and time.time() > _claim[1]:
        _claim = None
    current = _windows()
    for key, window in current:
        if key in _seen or _claim is None:
            continue
        _by_key[key] = _claim[0]
        if window.objectName():
            _by_name[window.objectName()] = _claim[0]
    keys = set(key for key, _ in current)
    for key in list(_by_key):
        if key not in keys:
            del _by_key[key]
    _seen.clear()
    _seen.update(keys)
