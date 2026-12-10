# -*- coding: utf-8 -*-
"""PureTool: a board that holds tool windows, the way PureRef holds references.

Drag a tool window by its title bar onto the board and it goes inside as a card. Drag a
card by its strip to move it, past the board's edge to tear it off as a window again.
The board is a window onto an endless canvas:

    left or middle drag on empty space   pan
    wheel / Shift+wheel                  pan up-down / sideways
    right drag on empty space            move the board
    right click on empty space           board menu
    drag the board's edges               resize
    double-click the header              fold into a box; click the box to open it

Save writes the board and its tools to one file; Load, in any Maya session, puts the
board back and reopens its tools there, by the id gs_tool_windows learnt when each tool
opened. One board per Maya. Its header is studio red while its Maya is the application
in front, so with several Mayas open the board that acts on the one in front stands out.

Opened from GS Pipeline panel > Tools > General (launchers.py).
"""

import json
import os
import sys
import traceback

_CORE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_core")
if _CORE not in sys.path:
    sys.path.append(_CORE)

import maya.cmds as cmds  # noqa: E402

import gs_paths  # noqa: E402
import gs_style  # noqa: E402
import gs_tool_windows  # noqa: E402
import gs_usage  # noqa: E402
from gs_qt import (QtCore, QtGui, QtWidgets, isValid, maya_main_window,  # noqa: E402
                   widget_pointer)

TOOL_ID = "puretool"
NAME = "PureTool"
OBJECT_NAME = "GSPureTool"
# How the tools Load reopens report their use.
SOURCE = "puretool"
BOARD_FILE = gs_paths.user_data_dir("PureTool.json")
FILE_VERSION = 1

HEADER = 30
STRIP = 22
EDGE = 5
PAD = 12
GAP = 8
GRID = 8
DOT = 24
DRAG_THRESHOLD = 4
MIN_W, MIN_H = 260, 120
FOLD_W, FOLD_H = 168, 126
DEFAULT_W, DEFAULT_H = 720, 460
MAX_SIZE = 16777215  # QWIDGETSIZE_MAX
TICK_MS = 80
LAUNCH_WAIT_TICKS = 40
STATUS_MS = 6000
WINDOW_TYPES = (QtCore.Qt.Window, QtCore.Qt.Dialog, QtCore.Qt.Tool)

if sys.platform == "win32":
    import ctypes

    # Its own DLL handle, so this argtype never leaks into other tools' ctypes calls.
    _user32 = ctypes.WinDLL("user32")
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32.GetAsyncKeyState.restype = ctypes.c_short

    def _left_button_down():
        # Title-bar drags are native, so Qt never sees the button: ask Windows.
        return bool(_user32.GetAsyncKeyState(0x01) & 0x8000)
else:
    def _left_button_down():
        return bool(QtWidgets.QApplication.mouseButtons() & QtCore.Qt.LeftButton)


def _colour(name):
    return QtGui.QColor(gs_style.PANEL[name])


def _snap(value):
    return int(round(float(value) / GRID)) * GRID


def _snap_point(point):
    return QtCore.QPoint(_snap(point.x()), _snap(point.y()))


def _plural(count, one, many):
    return "{} {}".format(count, one if count == 1 else many)


def _exec_menu(menu, pos):
    # PySide6 names it exec(), PySide2 exec_().
    (getattr(menu, "exec", None) or menu.exec_)(pos)


def _is_maya_panel(window):
    """Floating Maya panels (workspace controls) belong in Maya's own layout, not here."""
    names = [window.objectName()] + [c.objectName() for c in window.findChildren(QtWidgets.QWidget)]
    return any(name.endswith("WorkspaceControl") for name in names)


def _is_maya_dock(window):
    """A dockControl that floats. Its controls' paths start at MayaWindow, so on the board
    they stop resolving and the tool silently reads its defaults (or errors)."""
    return window.inherits("QDockWidget") or window.metaObject().className() == "QmayaDockWidget"


def _launch(tool_id):
    """Open a studio tool by its id, wherever it is listed. False when no list has it."""
    from Tools import launchers
    if launchers.open_tool(tool_id, SOURCE):
        return True
    import GSPipeline
    if GSPipeline.has_tool(tool_id):
        GSPipeline.run_tool(tool_id, SOURCE)
        return True
    try:
        from gstools import menu_config
    except ImportError:
        return False
    if menu_config.get_tool(tool_id) is None:
        return False
    import gstools
    gstools.launch(tool_id, source=SOURCE)
    return True


def _icon(kind):
    pixmap = QtGui.QPixmap(32, 32)
    pixmap.fill(QtCore.Qt.transparent)
    pixmap.setDevicePixelRatio(2.0)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.Antialiasing)
    pen = QtGui.QPen(_colour("text"), 1.6)
    pen.setCapStyle(QtCore.Qt.RoundCap)
    pen.setJoinStyle(QtCore.Qt.RoundJoin)
    painter.setPen(pen)

    def line(*points):
        painter.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in points]))

    if kind == "save":
        line((8, 2.5), (8, 10))
        line((5, 7), (8, 10), (11, 7))
        line((3, 10), (3, 13), (13, 13), (13, 10))
    elif kind == "load":
        line((8, 10), (8, 2.5))
        line((5, 5.5), (8, 2.5), (11, 5.5))
        line((3, 10), (3, 13), (13, 13), (13, 10))
    elif kind == "arrange":
        for x, y in ((3, 3), (9, 3), (3, 9), (9, 9)):
            painter.drawRect(QtCore.QRectF(x, y, 4, 4))
    elif kind == "frame":
        line((3, 6), (3, 3), (6, 3))
        line((10, 3), (13, 3), (13, 6))
        line((13, 10), (13, 13), (10, 13))
        line((6, 13), (3, 13), (3, 10))
    elif kind == "fold":
        line((2.5, 5), (2.5, 3), (6.5, 3), (8, 4.5), (13.5, 4.5), (13.5, 13), (2.5, 13), (2.5, 5))
    elif kind == "close":
        line((4, 4), (12, 12))
        line((12, 4), (4, 12))
    elif kind == "popout":
        line((9, 3), (13, 3), (13, 7))
        line((13, 3), (7, 9))
        line((11, 10), (11, 13), (3, 13), (3, 5), (6, 5))
    painter.end()
    return QtGui.QIcon(pixmap)


def _tool_button(parent, icon, tip, size=16):
    button = QtWidgets.QToolButton(parent)
    button.setIcon(_icon(icon))
    button.setIconSize(QtCore.QSize(size, size))
    button.setToolTip(tip)
    button.setAutoRaise(True)
    button.setFocusPolicy(QtCore.Qt.NoFocus)
    return button


# ------------------------------------------------------------------------------ header


class _Header(QtWidgets.QWidget):
    """The board's title bar: studio red while this Maya is in front."""

    def __init__(self, board):
        super(_Header, self).__init__(board)
        self._board = board
        self.setMouseTracking(True)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(10, 0, 4, 0)
        row.setSpacing(1)
        row.addStretch(1)
        self.save_button = _tool_button(self, "save", "Save the board and its tools")
        self.load_button = _tool_button(self, "load", "Load the saved board and reopen its tools")
        self.arrange_button = _tool_button(self, "arrange", "Arrange the tools in rows")
        self.frame_button = _tool_button(self, "frame", "Show every tool")
        self.fold_button = _tool_button(self, "fold", "Fold the board into a box (or double-click here)")
        self.close_button = _tool_button(self, "close", "Close the board and the tools on it")
        for button in (self.save_button, self.load_button):
            row.addWidget(button)
        row.addSpacing(8)
        for button in (self.arrange_button, self.frame_button, self.fold_button, self.close_button):
            row.addWidget(button)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        active = self._board.active
        painter.fillRect(self.rect(), QtGui.QColor(gs_style.STUDIO_RED) if active else _colour("card"))
        if active:
            painter.fillRect(0, 0, 3, self.height(), QtGui.QColor(gs_style.STUDIO_ORANGE))
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(_colour("title") if active else _colour("text"))
        text_rect = QtCore.QRect(12, 0, self.save_button.x() - 16, self.height())
        text = painter.fontMetrics().elidedText(self._board.title_text(), QtCore.Qt.ElideRight,
                                                text_rect.width())
        painter.drawText(text_rect, QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, text)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            edges = self._board.edges_at_cursor()
            self._board.begin("resize" if edges else "move", edges)
        event.accept()

    def mouseMoveEvent(self, event):
        self._board.cursor_moved()
        event.accept()

    def mouseReleaseEvent(self, event):
        self._board.finish()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self._board.set_folded(True)
        event.accept()


# ------------------------------------------------------------------------------ cards


class _Strip(QtWidgets.QWidget):
    """A card's title strip: drag it to move the card, past the board's edge to tear it off."""

    def __init__(self, card):
        super(_Strip, self).__init__(card)
        self._card = card
        self.setFixedHeight(STRIP)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(8, 0, 2, 0)
        row.setSpacing(0)
        row.addStretch(1)
        self.popout_button = _tool_button(self, "popout", "Take it off the board", 12)
        self.close_button = _tool_button(self, "close", "Close the tool", 12)
        row.addWidget(self.popout_button)
        row.addWidget(self.close_button)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        if self._card.is_current():
            # Like the title bar of the window in front: lighter, with the studio accent.
            painter.fillRect(self.rect(), QtGui.QColor(
                gs_style.mix(gs_style.PANEL["card_header"], "#ffffff", 0.2)))
            painter.fillRect(0, 0, 3, self.height(), QtGui.QColor(gs_style.STUDIO_ORANGE))
            font = painter.font()
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(_colour("title"))
        else:
            painter.fillRect(self.rect(), _colour("card_header"))
            painter.setPen(_colour("text_dim"))
        text_rect = QtCore.QRect(8, 0, self.popout_button.x() - 12, self.height())
        text = painter.fontMetrics().elidedText(self._card.title(), QtCore.Qt.ElideRight,
                                                text_rect.width())
        painter.drawText(text_rect, QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, text)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._card.begin_drag()
        event.accept()

    def mouseMoveEvent(self, event):
        self._card.drag()
        event.accept()

    def mouseReleaseEvent(self, event):
        self._card.end_drag()
        event.accept()


class _Corner(QtWidgets.QWidget):
    """Resize handle in a card's bottom-right corner."""

    def __init__(self, card):
        super(_Corner, self).__init__(card)
        self._card = card
        self._start = None
        self.setFixedSize(12, 12)
        self.setCursor(QtCore.Qt.SizeFDiagCursor)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setPen(QtGui.QPen(_colour("text_dim"), 1))
        for i in (3, 6, 9):
            painter.drawLine(11, 11 - i, 11 - i, 11)

    def mousePressEvent(self, event):
        self._start = (QtGui.QCursor.pos(), self._card.size())
        self._card.board.set_current(self._card)
        event.accept()

    def mouseMoveEvent(self, event):
        if self._start is not None:
            delta = QtGui.QCursor.pos() - self._start[0]
            size = self._start[1]
            self._card.resize(size.width() + delta.x(), size.height() + delta.y())
        event.accept()

    def mouseReleaseEvent(self, event):
        self._start = None
        event.accept()


class _Card(QtWidgets.QWidget):
    """A tool window living inside the board: a title strip over the tool itself."""

    def __init__(self, board, tool, tool_id):
        super(_Card, self).__init__(board.canvas)
        self.board = board
        self.tool = tool
        self.tool_id = tool_id
        self.name = tool.objectName()
        self.orig_parent = tool.parentWidget()
        self.orig_flags = tool.windowFlags()
        self.canvas_pos = QtCore.QPoint()
        self.detaching = False
        self._grab = None
        self.setAutoFillBackground(True)
        self.setCursor(QtCore.Qt.ArrowCursor)
        # Made before the tool moves in: taking the tool resizes the card at once.
        self.corner = _Corner(self)

        size = tool.size()
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        layout.setSizeConstraint(QtWidgets.QLayout.SetMinAndMaxSize)
        self.strip = _Strip(self)
        layout.addWidget(self.strip)
        tool.setParent(self, QtCore.Qt.Widget)
        layout.addWidget(tool, 1)
        tool.show()
        tool.installEventFilter(self)
        tool.destroyed.connect(self._tool_destroyed)
        self.strip.popout_button.clicked.connect(lambda *_args: board.pop_out(self))
        self.strip.close_button.clicked.connect(lambda *_args: self._close_tool())
        self.resize(size.width() + 2, size.height() + STRIP + 2)
        self.show()

    def title(self):
        if isValid(self.tool):
            return self.tool.windowTitle() or self.tool.objectName()
        return ""

    def is_current(self):
        return self.board.current is self

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setPen(QtGui.QColor(gs_style.STUDIO_ORANGE) if self.is_current() else _colour("border"))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def resizeEvent(self, event):
        super(_Card, self).resizeEvent(event)
        self.corner.move(self.width() - 13, self.height() - 13)
        self.corner.setVisible(self.minimumSize() != self.maximumSize())
        self.corner.raise_()

    def eventFilter(self, obj, event):
        if not self.detaching:
            kind = event.type()
            if kind == QtCore.QEvent.Hide and self.tool.isHidden():
                # The tool hid itself (its own close button, Esc): not the board folding.
                QtCore.QTimer.singleShot(0, lambda: self.board.tool_closed(self))
            elif kind == QtCore.QEvent.WindowTitleChange:
                self.strip.update()
            elif kind == QtCore.QEvent.MouseButtonPress:
                # A click in the tool that no control inside it took.
                self.board.set_current(self)
        return False

    def _tool_destroyed(self, *_args):
        if not self.detaching:
            self.board.tool_destroyed(self)

    def _close_tool(self):
        if isValid(self.tool):
            self.tool.close()

    def begin_drag(self):
        self._grab = QtGui.QCursor.pos() - self.mapToGlobal(QtCore.QPoint(0, 0))
        self.board.set_current(self)
        self.board.begin("card")

    def drag(self):
        if self._grab is None:
            return
        cursor = QtGui.QCursor.pos()
        if not self.board.geometry().contains(cursor):
            grab, self._grab = self._grab, None
            self.board.tear_off(self, cursor, grab)
            return
        local = self.board.canvas.mapFromGlobal(cursor - self._grab)
        self.canvas_pos = local + self.board.pan
        self.move(local)

    def end_drag(self):
        if self._grab is None:
            return
        self._grab = None
        self.canvas_pos = _snap_point(self.canvas_pos)
        self.move(self.canvas_pos - self.board.pan)
        self.board.finish()


# ------------------------------------------------------------------------------ canvas


class _Status(QtWidgets.QWidget):
    """The result of Save and Load, for a few seconds at the bottom left of the canvas."""

    def __init__(self, canvas):
        super(_Status, self).__init__(canvas)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self._text = ""
        self._level = "info"
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(STATUS_MS)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text, level):
        self._text, self._level = text, level
        self.place()
        self.show()
        self.raise_()
        self._timer.start()

    def place(self):
        canvas = self.parentWidget()
        metrics = self.fontMetrics()
        width = min(metrics.horizontalAdvance(self._text) + 16, canvas.width() - 2 * PAD)
        height = metrics.height() + 8
        self.setGeometry(PAD, canvas.height() - PAD - height, max(width, 0), height)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(_colour("bar"))
        painter.drawRoundedRect(QtCore.QRectF(self.rect()), 3, 3)
        colour = gs_style.LOG_COLOURS.get(self._level)
        painter.setPen(QtGui.QColor(colour) if colour else _colour("text"))
        text_rect = self.rect().adjusted(8, 0, -8, 0)
        text = self.fontMetrics().elidedText(self._text, QtCore.Qt.ElideRight, text_rect.width())
        painter.drawText(text_rect, QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, text)


class _Canvas(QtWidgets.QWidget):
    """The board's body: an endless canvas seen through the board."""

    HINT = ("Drag a tool window here by its title bar\n\n"
            "Left drag: pan    Right drag: move the board    Right click: menu")

    def __init__(self, board):
        super(_Canvas, self).__init__(board)
        self._board = board
        self._right = False
        self.setMouseTracking(True)
        self.setContextMenuPolicy(QtCore.Qt.PreventContextMenu)

    def paintEvent(self, event):
        board = self._board
        painter = QtGui.QPainter(self)
        painter.fillRect(self.rect(), _colour("bg"))
        dot = _colour("text")
        dot.setAlpha(22)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(dot)
        ox = (-board.pan.x()) % DOT
        oy = (-board.pan.y()) % DOT
        for y in range(oy, self.height(), DOT):
            for x in range(ox, self.width(), DOT):
                painter.drawEllipse(QtCore.QPointF(x, y), 1.0, 1.0)
        w, h = self.width(), self.height()
        painter.setPen(QtGui.QPen(_colour("text_dim"), 1))
        for i in (4, 8, 12):
            painter.drawLine(w - 2, h - 2 - i, w - 2 - i, h - 2)
        if not board.has_cards():
            painter.setPen(_colour("text_dim"))
            painter.drawText(self.rect(), QtCore.Qt.AlignCenter, self.HINT)
        if board.hover:
            painter.setPen(QtGui.QPen(QtGui.QColor(gs_style.STUDIO_ORANGE), 2))
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawRect(self.rect().adjusted(1, 1, -1, -1))
            painter.setPen(_colour("title"))
            painter.drawText(self.rect().adjusted(0, 0, 0, -PAD),
                             QtCore.Qt.AlignHCenter | QtCore.Qt.AlignBottom,
                             "Release to put it on the board")

    def mousePressEvent(self, event):
        button = event.button()
        self._right = button == QtCore.Qt.RightButton
        edges = self._board.edges_at_cursor()
        if button == QtCore.Qt.LeftButton and edges:
            self._board.begin("resize", edges)
        elif button in (QtCore.Qt.LeftButton, QtCore.Qt.MiddleButton):
            self._board.begin("pan")
        elif self._right:
            self._board.begin("move")
        event.accept()

    def mouseMoveEvent(self, event):
        self._board.cursor_moved()
        event.accept()

    def mouseReleaseEvent(self, event):
        moved = self._board.finish()
        if self._right and not moved:
            self._board.show_menu(QtGui.QCursor.pos())
        self._right = False
        event.accept()

    def wheelEvent(self, event):
        self._board.wheel(event)


# ------------------------------------------------------------------------------ board


class PureTool(QtWidgets.QWidget):

    def __init__(self, parent):
        super(PureTool, self).__init__(parent)
        self.setObjectName(OBJECT_NAME)
        self.setWindowTitle(NAME)
        self.setWindowFlags(QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.setMouseTracking(True)
        gs_tool_windows.start()

        app = QtWidgets.QApplication.instance()
        self.active = app.applicationState() == QtCore.Qt.ApplicationActive
        self.pan = QtCore.QPoint(0, 0)
        self.hover = False
        self.current = None        # the card last clicked or typed in: drawn like a window in front
        self._self_key = widget_pointer(self)
        self._main_key = widget_pointer(parent)
        self._cards = []
        self._folded = False
        self._expanded_size = QtCore.QSize(DEFAULT_W, DEFAULT_H)
        self._mode = None          # "move" | "resize" | "pan" | "card" while the mouse is held
        self._moved = False
        self._edges = None
        self._press_cursor = None
        self._press_geometry = None
        self._press_pan = None
        self._snapshot = None      # window key -> (window, pos) when the button went down
        self._drag = None          # (key, window) being dragged by its title bar
        self._ids = {}             # window key -> tool id, for tools that left the board
        self._lost = []            # tools that closed on the board: back on it if they reopen
        self._load_queue = []      # saved tools Load still has to reopen, one at a time
        self._waiting = None       # the one being reopened: its saved entry, ticks, window seen
        self._load_missed = 0
        self._tick_failed = False

        self.header = _Header(self)
        self.canvas = _Canvas(self)
        self.status = _Status(self.canvas)

        self.header.save_button.clicked.connect(lambda *_args: self.save())
        self.header.load_button.clicked.connect(lambda *_args: self.load())
        self.header.arrange_button.clicked.connect(lambda *_args: self.arrange())
        self.header.frame_button.clicked.connect(lambda *_args: self.frame_all())
        self.header.fold_button.clicked.connect(lambda *_args: self.set_folded(True))
        self.header.close_button.clicked.connect(lambda *_args: self.close())
        app.applicationStateChanged.connect(self._on_app_state)
        app.focusChanged.connect(self._on_focus)

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self.setMinimumSize(MIN_W, MIN_H)

    # ---------------------------------------------------------------- look

    def title_text(self):
        return NAME + ("  ({})".format(len(self._cards)) if self._cards else "")

    def has_cards(self):
        return bool(self._cards)

    def _on_app_state(self, state):
        active = state == QtCore.Qt.ApplicationActive
        if active != self.active:
            self.active = active
            self.header.update()
            self.update()

    def _on_focus(self, _old, new):
        widget = new
        while widget is not None and not isinstance(widget, _Card):
            widget = widget.parentWidget()
        if widget is not None and widget in self._cards:
            self.set_current(widget)

    def set_current(self, card):
        """Bring a card to the front and mark it as the one in use."""
        if card is not None:
            card.raise_()
            self.status.raise_()
        if card is self.current:
            return
        old, self.current = self.current, card
        for each in (old, card):
            if each is not None and isValid(each):
                each.strip.update()
                each.update()

    def set_status(self, text, level="info"):
        self.status.show_message(text, level)
        if level in ("warn", "error"):
            cmds.warning("[GS Pipeline] {}: {}".format(NAME, text))

    def _refresh(self):
        self.header.update()
        self.canvas.update()
        self.status.raise_()
        if self._folded:
            self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        if self._folded:
            self._paint_box(painter)
            return
        painter.fillRect(self.rect(), _colour("card"))
        painter.setPen(_colour("border"))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def _paint_box(self, painter):
        """The folded board: a folder with the tools in it."""
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.fillRect(self.rect(), _colour("bg"))
        w, h = self.width(), self.height()
        tab = QtCore.QRectF(9, 9, 63, 21)
        body = QtCore.QRectF(9, 21, w - 18, h - 30)
        shape = QtGui.QPainterPath()
        shape.addRoundedRect(tab, 3, 3)
        shape.addRoundedRect(body, 4, 4)
        shape = shape.simplified()
        fill = QtGui.QColor(gs_style.STUDIO_RED) if self.active else _colour("card_header")
        painter.fillPath(shape, fill)
        if self.hover:
            painter.strokePath(shape, QtGui.QPen(QtGui.QColor(gs_style.STUDIO_ORANGE), 2))
        font = painter.font()
        if font.pointSizeF() > 0:
            font.setPointSizeF(font.pointSizeF() * 1.3)
        else:
            font.setPixelSize(int(font.pixelSize() * 1.3))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(_colour("title") if self.active else _colour("text"))
        painter.drawText(body.adjusted(0, 0, 0, -body.height() / 2 + 2),
                         QtCore.Qt.AlignHCenter | QtCore.Qt.AlignBottom, NAME)
        font.setBold(False)
        painter.setFont(font)
        count = _plural(len(self._cards), "tool", "tools") if self._cards else "Empty"
        painter.drawText(body.adjusted(0, body.height() / 2 + 2, 0, 0),
                         QtCore.Qt.AlignHCenter | QtCore.Qt.AlignTop, count)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, False)
        painter.setPen(_colour("border"))
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def resizeEvent(self, event):
        super(PureTool, self).resizeEvent(event)
        self.header.setGeometry(0, 0, self.width(), HEADER)
        self.canvas.setGeometry(EDGE, HEADER, self.width() - 2 * EDGE,
                                max(0, self.height() - HEADER - EDGE))
        if self.status.isVisible():
            self.status.place()

    def closeEvent(self, event):
        self._timer.stop()
        app = QtWidgets.QApplication.instance()
        for signal, slot in ((app.applicationStateChanged, self._on_app_state),
                             (app.focusChanged, self._on_focus)):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        # The tools leave now but close only once the board is deleted: closing them in here,
        # while the board and its cards were being deleted, crashed Maya 2026.
        windows = [self._release(card, visible=False, keep_card=True) for card in list(self._cards)]
        windows = [window for window in windows if window is not None]
        if windows:
            self.destroyed.connect(
                lambda *_args: QtCore.QTimer.singleShot(0, lambda: _close_windows(windows)))
        super(PureTool, self).closeEvent(event)

    def bring_up(self):
        """Show the board in front, opened up if it was folded."""
        self.set_folded(False)
        self.show()
        self.raise_()
        self.activateWindow()

    # ---------------------------------------------------------------- menu

    def show_menu(self, pos):
        menu = QtWidgets.QMenu(self)

        def add(label, run, enabled=True):
            action = menu.addAction(label)
            action.setEnabled(enabled)
            action.triggered.connect(lambda *_args: run())

        if self._folded:
            add("Open the Board", lambda: self.set_folded(False))
        else:
            add("Arrange", self.arrange)
            add("Show Every Tool", self.frame_all, bool(self._cards))
            add("Fold", lambda: self.set_folded(True))
            menu.addSeparator()
            add("Save", self.save)
            add("Load", self.load)
            menu.addSeparator()
            add("Take Every Tool Off", self._release_all, bool(self._cards))
        add("Close", self.close)
        _exec_menu(menu, pos)

    # ---------------------------------------------------------------- mouse

    def edges_at_cursor(self):
        if self._folded:
            return None
        p = self.mapFromGlobal(QtGui.QCursor.pos())
        w, h = self.width(), self.height()
        left, right = p.x() < EDGE, p.x() >= w - EDGE
        top, bottom = p.y() < EDGE, p.y() >= h - EDGE
        if p.x() >= w - 16 and p.y() >= h - 16:
            right = bottom = True
        if left or right or top or bottom:
            return (left, top, right, bottom)
        return None

    def _cursor_for(self, edges):
        if not edges:
            return QtCore.Qt.ArrowCursor
        left, top, right, bottom = edges
        if (left and top) or (right and bottom):
            return QtCore.Qt.SizeFDiagCursor
        if (right and top) or (left and bottom):
            return QtCore.Qt.SizeBDiagCursor
        if left or right:
            return QtCore.Qt.SizeHorCursor
        return QtCore.Qt.SizeVerCursor

    def begin(self, mode, edges=None):
        self._mode = mode
        self._moved = False
        self._edges = edges
        self._press_cursor = QtGui.QCursor.pos()
        self._press_geometry = QtCore.QRect(self.geometry())
        self._press_pan = QtCore.QPoint(self.pan)
        self._snapshot = None
        self._drag = None

    def cursor_moved(self):
        if self._mode is None:
            self.setCursor(self._cursor_for(self.edges_at_cursor()))
            return
        if self._mode == "card":
            return
        delta = QtGui.QCursor.pos() - self._press_cursor
        if not self._moved:
            if delta.manhattanLength() < DRAG_THRESHOLD:
                return
            self._moved = True
            if self._mode == "pan":
                self.setCursor(QtCore.Qt.ClosedHandCursor)
            elif self._mode == "move":
                self.setCursor(QtCore.Qt.SizeAllCursor)
        if self._mode == "move":
            self.move(self._press_geometry.topLeft() + delta)
        elif self._mode == "pan":
            self.pan = self._press_pan - delta
            self.layout_cards()
        elif self._mode == "resize":
            g = QtCore.QRect(self._press_geometry)
            left, top, right, bottom = self._edges
            if left:
                g.setLeft(min(g.left() + delta.x(), g.right() - MIN_W + 1))
            if right:
                g.setRight(max(g.right() + delta.x(), g.left() + MIN_W - 1))
            if top:
                g.setTop(min(g.top() + delta.y(), g.bottom() - MIN_H + 1))
            if bottom:
                g.setBottom(max(g.bottom() + delta.y(), g.top() + MIN_H - 1))
            # Keep the tools where they are on screen while the left or top edge moves.
            self.pan = self._press_pan + (g.topLeft() - self._press_geometry.topLeft())
            self.setGeometry(g)
            self.layout_cards()

    def finish(self):
        """End a mouse drag on the board; True when the mouse really moved."""
        moved = self._moved
        if self._mode is not None:
            self._mode = None
            self.setCursor(self._cursor_for(self.edges_at_cursor()))
        self._moved = False
        return moved

    def mousePressEvent(self, event):
        button = event.button()
        if self._folded:
            if button in (QtCore.Qt.LeftButton, QtCore.Qt.RightButton):
                self.begin("move")
        elif button == QtCore.Qt.LeftButton:
            edges = self.edges_at_cursor()
            if edges:
                self.begin("resize", edges)
        event.accept()

    def mouseMoveEvent(self, event):
        self.cursor_moved()
        event.accept()

    def mouseReleaseEvent(self, event):
        moved = self.finish()
        if self._folded and not moved:
            if event.button() == QtCore.Qt.LeftButton:
                self.set_folded(False)
            elif event.button() == QtCore.Qt.RightButton:
                self.show_menu(QtGui.QCursor.pos())
        event.accept()

    def wheel(self, event):
        delta = event.angleDelta()
        dx, dy = delta.x(), delta.y()
        if event.modifiers() & QtCore.Qt.ShiftModifier:
            dx, dy = dy, dx
        self.pan = self.pan - QtCore.QPoint(int(dx * 0.5), int(dy * 0.5))
        self.layout_cards()
        event.accept()

    # ---------------------------------------------------------------- canvas

    def layout_cards(self):
        for card in self._cards:
            card.move(card.canvas_pos - self.pan)
        self.canvas.update()

    def _card_rects(self):
        return [QtCore.QRect(c.canvas_pos, c.size()) for c in self._cards]

    def _free_spot(self, size):
        """A canvas point in the visible part of the board where size fits without overlap."""
        taken = [r.adjusted(-GAP, -GAP, GAP, GAP) for r in self._card_rects()]
        left, top = self.pan.x() + PAD, self.pan.y() + PAD
        right = self.pan.x() + self.canvas.width() - PAD - size.width()
        bottom = self.pan.y() + self.canvas.height() - PAD - size.height()
        for y in range(top, bottom + 1, GRID * 2):
            for x in range(left, right + 1, GRID * 2):
                spot = QtCore.QRect(QtCore.QPoint(x, y), size)
                if not any(spot.intersects(t) for t in taken):
                    return _snap_point(spot.topLeft())
        lowest = max([r.bottom() for r in self._card_rects()] + [top - GAP])
        return _snap_point(QtCore.QPoint(left, lowest + GAP + 1))

    def arrange(self):
        """Pack the cards in rows as wide as the board, tallest first, from the top left."""
        self.set_folded(False)
        cards = sorted(self._cards, key=lambda c: -c.height())
        row_width = self.canvas.width() - 2 * PAD
        x = y = row_h = 0
        for card in cards:
            if x and x + card.width() > row_width:
                x, y, row_h = 0, y + row_h + GAP, 0
            card.canvas_pos = QtCore.QPoint(PAD + x, PAD + y)
            x += card.width() + GAP
            row_h = max(row_h, card.height())
        self.pan = QtCore.QPoint(0, 0)
        self.layout_cards()

    def frame_all(self):
        rects = self._card_rects()
        if not rects:
            return
        self.set_folded(False)
        self.pan = QtCore.QPoint(min(r.left() for r in rects) - PAD,
                                 min(r.top() for r in rects) - PAD)
        self.layout_cards()

    def set_folded(self, folded):
        if folded == self._folded:
            return
        if folded:
            self._expanded_size = self.size()
            self._folded = True
            self.header.hide()
            self.canvas.hide()
            self.setFixedSize(FOLD_W, FOLD_H)
        else:
            self._folded = False
            self.setMinimumSize(MIN_W, MIN_H)
            self.setMaximumSize(MAX_SIZE, MAX_SIZE)
            self.resize(self._expanded_size)
            self.header.show()
            self.canvas.show()
            self.layout_cards()
        self._refresh()

    # ---------------------------------------------------------------- cards

    def _candidates(self):
        found = []
        for window in QtWidgets.QApplication.topLevelWidgets():
            try:
                if not window.isVisible() or window.isMinimized():
                    continue
                if window.windowType() not in WINDOW_TYPES:
                    continue
                key = widget_pointer(window)
                if key in (self._self_key, self._main_key):
                    continue
                frame = window.frameGeometry()
                if frame.width() < 60 or frame.height() < 40:
                    continue
            except RuntimeError:
                continue
            found.append((key, window))
        return found

    def embed(self, window, tool_id=None, canvas_pos=None):
        """Move window inside the board as a card, at canvas_pos or where it is on screen."""
        if window.isModal():
            self.set_status("A dialog that blocks Maya can't go on the board.", "warn")
            return None
        if _is_maya_panel(window):
            self.set_status("Maya's own panels dock into Maya, not the board.", "warn")
            return None
        if _is_maya_dock(window):
            self.set_status("A tool that docks into Maya can't go on the board: it would stop "
                            "reading its settings.", "warn")
            return None
        if self._folded:
            self.set_folded(False)
            if canvas_pos is None:
                canvas_pos = self._free_spot(window.size() + QtCore.QSize(2, STRIP + 2))
        key = widget_pointer(window)
        tool_id = tool_id or gs_tool_windows.tool_id(window) or self._ids.pop(key, None)
        if canvas_pos is None:
            canvas_pos = self.canvas.mapFromGlobal(window.pos()) + self.pan
        card = _Card(self, window, tool_id)
        card.canvas_pos = _snap_point(canvas_pos)
        card.move(card.canvas_pos - self.pan)
        self._cards.append(card)
        self.set_current(card)
        self._lost = [lost for lost in self._lost if lost["key"] != key and
                      not (lost["name"] and lost["name"] == card.name)]
        self._refresh()
        return card

    def _release(self, card, global_pos=None, visible=True, keep_card=False):
        """Give the tool back its own window; the card goes away (keep_card: with the board)."""
        if card in self._cards:
            self._cards.remove(card)
        if self.current is card:
            self.current = None
        tool = card.tool
        card.detaching = True
        if global_pos is None:
            global_pos = card.mapToGlobal(QtCore.QPoint(0, 0))
        result = None
        if isValid(tool):
            tool.removeEventFilter(card)
            try:
                tool.destroyed.disconnect(card._tool_destroyed)
            except (RuntimeError, TypeError):
                pass
            size = tool.size()
            parent = card.orig_parent if card.orig_parent is not None and isValid(card.orig_parent) else None
            tool.setParent(parent, card.orig_flags)
            tool.resize(size)
            tool.move(global_pos)
            if visible:
                tool.show()
                tool.raise_()
            if card.tool_id:
                self._ids[widget_pointer(tool)] = card.tool_id
            result = tool
        if not keep_card:
            card.hide()
            card.deleteLater()
            self._refresh()
        return result

    def pop_out(self, card):
        self._release(card, card.mapToGlobal(QtCore.QPoint(24, 24)))

    def tear_off(self, card, cursor, grab):
        """The card was dragged out of the board: carry on dragging it as a window."""
        self._mode = None
        window = self._release(card, cursor - grab)
        if window is None:
            return
        self._drag = (widget_pointer(window), window)
        self._snapshot = {}
        handle = window.windowHandle()
        if handle is not None and hasattr(handle, "startSystemMove"):
            try:
                handle.startSystemMove()
            except Exception:
                pass

    def tool_closed(self, card):
        if card not in self._cards or not isValid(card.tool) or not card.tool.isHidden():
            return
        self._remember_lost(card)
        self._release(card, visible=False)

    def tool_destroyed(self, card):
        if card not in self._cards:
            return
        self._remember_lost(card)
        self._cards.remove(card)
        if self.current is card:
            self.current = None
        card.detaching = True
        card.hide()
        card.deleteLater()
        self._refresh()

    def _remember_lost(self, card):
        self._lost.append({"key": widget_pointer(card.tool) if isValid(card.tool) else None,
                           "name": card.name, "id": card.tool_id,
                           "canvas": QtCore.QPoint(card.canvas_pos)})

    def _release_all(self):
        for i, card in enumerate(list(self._cards)):
            pos = card.mapToGlobal(QtCore.QPoint(0, 0))
            visible = self.canvas.isVisible() and self.canvas.rect().intersects(
                QtCore.QRect(card.pos(), card.size()))
            if not visible or QtGui.QGuiApplication.screenAt(pos) is None:
                pos = self.pos() + QtCore.QPoint(PAD + 24 * i, HEADER + PAD + 24 * i)
            self._release(card, pos)

    # ---------------------------------------------------------------- save and load

    def save(self):
        size = self._expanded_size if self._folded else self.size()
        tools = []
        for card in self._cards:
            tools.append({"id": card.tool_id, "name": card.name,
                          "canvas": [card.canvas_pos.x(), card.canvas_pos.y()],
                          "size": [card.width(), card.height()]})
        data = {"version": FILE_VERSION,
                "board": [self.x(), self.y(), size.width(), size.height()],
                "pan": [self.pan.x(), self.pan.y()], "tools": tools}
        try:
            folder = os.path.dirname(BOARD_FILE)
            if not os.path.isdir(folder):
                os.makedirs(folder)
            with open(BOARD_FILE, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except (IOError, OSError):
            traceback.print_exc()
            self.set_status("Couldn't save the board. The Script Editor says why.", "error")
            return
        gs_usage.record(TOOL_ID, NAME, "board", action="save")
        unsure = sum(1 for card in self._cards if not card.tool_id)
        if unsure == 1:
            self.set_status("Saved. One tool wasn't opened from a studio menu, so Load only puts it "
                            "back while it is open.", "warn")
        elif unsure:
            self.set_status("Saved. {} tools weren't opened from a studio menu, so Load only puts "
                            "them back while they are open.".format(unsure), "warn")
        else:
            self.set_status("Saved the board.", "ok")

    @staticmethod
    def _read_file():
        """The saved board, {} when nothing is saved, None when the file can't be read."""
        if not os.path.isfile(BOARD_FILE):
            return {}
        try:
            with open(BOARD_FILE, encoding="utf-8") as handle:
                data = json.load(handle)
        except (IOError, OSError, ValueError):
            traceback.print_exc()
            return None
        return data if isinstance(data, dict) else None

    def place_saved(self, data):
        """Put the board where the saved one was, if that is on a screen."""
        board = data.get("board")
        rect = QtCore.QRect(*board) if isinstance(board, list) and len(board) == 4 else None
        if rect is None or QtGui.QGuiApplication.screenAt(rect.center()) is None:
            return False
        if self._folded:
            self._expanded_size = rect.size()
            self.move(rect.topLeft())
        else:
            self.setGeometry(rect)
        return True

    def load(self):
        data = self._read_file()
        if data is None:
            self.set_status("Couldn't read the saved board. The Script Editor says why.", "error")
            return
        if not data:
            self.set_status("Nothing saved yet. Set up the board, then Save.", "warn")
            return
        self.set_folded(False)
        self.place_saved(data)
        pan = data.get("pan")
        if isinstance(pan, list) and len(pan) == 2:
            self.pan = QtCore.QPoint(*pan)
        self._load_queue = []
        self._waiting = None
        self._load_missed = 0
        for entry in data.get("tools", []):
            if not isinstance(entry, dict):
                continue
            card = self._card_for(entry)
            if card is None:
                window = self._open_window_for(entry)
                if window is not None:
                    card = self.embed(window, entry.get("id"), _saved_point(entry))
            if card is not None:
                self._place(card, entry)
            elif entry.get("id"):
                self._load_queue.append(entry)
            else:
                self._load_missed += 1
        self.layout_cards()
        gs_usage.record(TOOL_ID, NAME, "board", action="load")
        self._next_load()

    def _card_for(self, entry):
        for card in self._cards:
            if (entry.get("id") and card.tool_id == entry["id"]) or \
                    (entry.get("name") and card.name == entry["name"]):
                return card
        return None

    def _open_window_for(self, entry):
        for _key, window in self._candidates():
            if (entry.get("id") and gs_tool_windows.tool_id(window) == entry["id"]) or \
                    (entry.get("name") and window.objectName() == entry["name"]):
                return window
        return None

    def _place(self, card, entry):
        point = _saved_point(entry)
        if point is not None:
            card.canvas_pos = _snap_point(point)
        size = entry.get("size")
        if isinstance(size, list) and len(size) == 2:
            card.resize(*size)
        card.move(card.canvas_pos - self.pan)

    def _next_load(self):
        """Reopen the next saved tool that isn't open; report once none is left."""
        while self._load_queue:
            entry = self._load_queue.pop(0)
            try:
                launched = _launch(entry["id"])
            except Exception:
                traceback.print_exc()
                launched = False
            if launched:
                self._waiting = {"entry": entry, "ticks": 0, "seen": None}
                return
            self._load_missed += 1
        self._waiting = None
        missed = self._load_missed
        if missed == 1:
            self.set_status("Loaded. One tool couldn't reopen: open it and drag it onto the board.",
                            "warn")
        elif missed:
            self.set_status("Loaded. {} tools couldn't reopen: open them and drag them onto the "
                            "board.".format(missed), "warn")
        else:
            self.set_status("Loaded the board.", "ok")

    def _tick_waiting(self):
        waiting = self._waiting
        waiting["ticks"] += 1
        entry = waiting["entry"]
        seen = waiting["seen"]
        if seen is not None:
            # Seen last tick: the tool has had a tick to settle its size.
            card = None
            if isValid(seen) and seen.isVisible():
                card = self.embed(seen, entry["id"], _saved_point(entry))
            if card is not None:
                self._place(card, entry)
            else:
                self._load_missed += 1
            self._next_load()
            return
        window = self._open_window_for(entry)
        if window is not None:
            waiting["seen"] = window
        elif waiting["ticks"] >= LAUNCH_WAIT_TICKS:
            self._load_missed += 1
            self._next_load()

    # ---------------------------------------------------------------- polling

    def _tick(self):
        try:
            self._tick_inner()
        except Exception:
            if not self._tick_failed:
                self._tick_failed = True
                traceback.print_exc()
                cmds.warning("[GS Pipeline] {}: something went wrong. The Script Editor says "
                             "what.".format(NAME))

    def _tick_inner(self):
        for card in list(self._cards):
            if not isValid(card.tool):
                self.tool_destroyed(card)
        if self._waiting is not None:
            self._tick_waiting()
        if self._mode is not None:
            self._snapshot = None
            return
        if _left_button_down():
            if self._snapshot is None:
                self._snapshot = dict((k, (w, w.pos())) for k, w in self._candidates())
            elif self._drag is None:
                for key, (window, pos) in self._snapshot.items():
                    if isValid(window) and window.isVisible() and window.pos() != pos:
                        self._drag = (key, window)
                        break
            if self._drag is not None:
                self._set_hover(self.geometry().contains(QtGui.QCursor.pos()))
            return
        if self._drag is not None:
            key, window = self._drag
            if isValid(window) and window.isVisible() and self.geometry().contains(QtGui.QCursor.pos()):
                self.embed(window)
        self._drag = None
        self._snapshot = None
        self._set_hover(False)
        if self._lost:
            self._recapture()

    def _recapture(self):
        """A tool that closed on the board and opens again goes back where it was."""
        used = set()
        candidates = self._candidates()
        for lost in list(self._lost):
            for key, window in candidates:
                if key in used:
                    continue
                if lost["name"]:
                    match = lost["name"] == window.objectName()
                else:
                    match = lost["key"] == key
                if match:
                    used.add(key)
                    if lost in self._lost:
                        self._lost.remove(lost)
                    self.embed(window, lost["id"], lost["canvas"])
                    break

    def _set_hover(self, hover):
        if hover != self.hover:
            self.hover = hover
            self.canvas.update()
            if self._folded:
                self.update()


def _close_windows(windows):
    """Close tools the board gave back, each as the window it was, so its own close runs."""
    for window in windows:
        if isValid(window):
            try:
                window.close()
            except RuntimeError:
                traceback.print_exc()


def _saved_point(entry):
    canvas = entry.get("canvas")
    if isinstance(canvas, list) and len(canvas) == 2:
        return QtCore.QPoint(*canvas)
    return None


def _board():
    """This Maya's board, or None."""
    for widget in QtWidgets.QApplication.topLevelWidgets():
        try:
            if widget.objectName() == OBJECT_NAME and widget.isVisible():
                return widget
        except RuntimeError:
            continue
    return None


def show():
    """Open the board, or bring up the one already open."""
    board = _board()
    if board is not None and hasattr(board, "bring_up"):
        board.bring_up()
        return board
    if board is not None:
        board.close()
    board = PureTool(maya_main_window())
    board.resize(DEFAULT_W, DEFAULT_H)
    data = PureTool._read_file() or {}
    if not board.place_saved(data):
        main = board.parentWidget().frameGeometry()
        board.move(main.center() - board.rect().center())
    board.show()
    return board
