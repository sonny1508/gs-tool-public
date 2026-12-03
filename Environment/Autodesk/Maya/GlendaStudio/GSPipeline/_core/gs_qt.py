# -*- coding: utf-8 -*-
"""Qt for Maya 2022 (PySide2) and 2026 (PySide6), and helpers Qt tools share."""

import threading
import traceback

import maya.OpenMayaUI as omui

try:                                    # Maya 2025+
    from PySide6 import QtCore, QtGui, QtWidgets
    from shiboken6 import getCppPointer, isValid, wrapInstance
    QT_BINDING = "PySide6"
except ImportError:                     # Maya 2022-2024
    from PySide2 import QtCore, QtGui, QtWidgets
    from shiboken2 import getCppPointer, isValid, wrapInstance
    QT_BINDING = "PySide2"


def maya_main_window():
    return wrapInstance(int(omui.MQtUtil.mainWindow()), QtWidgets.QWidget)


def widget_pointer(widget):
    return int(getCppPointer(widget)[0])


class _Relay(QtCore.QObject):
    """Carries a worker thread's result back to the main thread."""

    done = QtCore.Signal(object, object)

    def __init__(self, owner, on_done):
        super(_Relay, self).__init__(owner)
        self._on_done = on_done
        self.done.connect(self._deliver)

    @QtCore.Slot(object, object)
    def _deliver(self, result, error):
        self.deleteLater()
        self._on_done(result, error)


def run_in_thread(owner, work, on_done):
    """Run work() on a worker thread, then on_done(result, error) on the main thread.

    For anything that can block, such as reading the studio share. work() must not
    touch maya.cmds or any widget. on_done is dropped if `owner` (a QObject) is
    deleted first; error is the exception work() raised, or None.
    """
    relay = _Relay(owner, on_done)

    def run():
        result = error = None
        try:
            result = work()
        except Exception as exc:
            traceback.print_exc()
            error = exc
        try:
            relay.done.emit(result, error)
        except RuntimeError:
            pass  # owner closed while the worker ran

    threading.Thread(target=run, daemon=True).start()
