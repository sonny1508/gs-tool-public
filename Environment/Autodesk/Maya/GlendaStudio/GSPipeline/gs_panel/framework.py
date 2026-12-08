# -*- coding: utf-8 -*-
"""The GS Pipeline panel widget: Category > Group > Tab, the same shape as Blender's GS Pipeline.

The panel carries its own dark theme (gs_style.panel_style), set once on the
panel and inherited by every tab. Tabs build from the pieces below - Section
cards, big_button, icon_button, field_label - rather than styling widgets
themselves.

The Log card sits under every tab. Each tool (Group) has its own ToolLog, and the
card shows the open tool's, so switching tools switches what the log shows.
"""

import html
import os
import traceback

import maya.cmds as cmds

import gs_style
from gs_qt import QtCore, QtGui, QtWidgets

OBJECT_NAME = "GSPipelinePanel"
CHECK_ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons", "check.svg")

# optionVar holding the last open tab, as "Category|Group|Tab".
OPTVAR_LAST_TAB = "gs_panel_last_tab"
# Prefix of the optionVars that remember which cards are collapsed.
OPTVAR_COLLAPSED = "gs_panel_collapsed_"
# Whether the Log shows details (off until the artist turns it on).
OPTVAR_VERBOSE = "gs_panel_log_verbose"


class Tab(object):
    """One screen of a tool. build(log) returns its QWidget, made the first time it is shown;
    `log` is the tool's ToolLog."""

    def __init__(self, label, build):
        self.label = label
        self.build = build


class Group(object):
    """A tool (or a project), its tabs in bar order."""

    def __init__(self, label, tabs):
        self.label = label
        self.tabs = tuple(tabs)


class Category(object):
    """A top-level category, its groups in bar order."""

    def __init__(self, label, groups):
        self.label = label
        self.groups = tuple(groups)


# ---------------------------------------------------------------------------
# Pieces tabs build from
# ---------------------------------------------------------------------------

def big_button(text, tooltip):
    """A main action: studio red, bold, full height."""
    button = QtWidgets.QPushButton(text)
    button.setToolTip(tooltip)
    button.setProperty("primary", True)
    button.setMinimumHeight(32)
    return button


def button_pair(left, right):
    """Two buttons side by side in equal columns."""
    row = QtWidgets.QHBoxLayout()
    row.setSpacing(6)
    row.addWidget(left, 1)
    row.addWidget(right, 1)
    return row


def icon_button(icon, tooltip):
    """A small flat button showing one of Maya's icons (':/refresh.png')."""
    button = QtWidgets.QToolButton()
    button.setObjectName("GSIconButton")
    button.setIcon(QtGui.QIcon(icon))
    button.setIconSize(QtCore.QSize(16, 16))
    button.setToolTip(tooltip)
    return button


def field_label(text):
    """A secondary label for a field, in the dimmer text colour."""
    label = QtWidgets.QLabel(text)
    label.setProperty("dim", True)
    return label


def subheading(text):
    """A small bold title for a group of controls inside a card (Import, Export)."""
    label = QtWidgets.QLabel(text)
    label.setProperty("subheading", True)
    return label


def coloured_html(message, level):
    """`message` as rich text in the log colour for `level` (info keeps the default colour)."""
    colour = gs_style.PANEL["text_dim"] if level == "detail" else gs_style.LOG_COLOURS.get(level)
    text = html.escape(message)
    return '<span style="color:{}">{}</span>'.format(colour, text) if colour else text


class ElidedLabel(QtWidgets.QLabel):
    """A one-line label that shortens its text with '...' rather than widening the panel."""

    def __init__(self, text="", mode=QtCore.Qt.ElideMiddle, parent=None):
        super(ElidedLabel, self).__init__(parent)
        self._full = text
        self._mode = mode
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.setMinimumWidth(20)
        self._elide()

    def set_full_text(self, text):
        self._full = text
        self._elide()

    def resizeEvent(self, event):
        super(ElidedLabel, self).resizeEvent(event)
        self._elide()

    def _elide(self):
        self.setText(self.fontMetrics().elidedText(self._full, self._mode, max(self.width(), 20)))


class _CardHeader(QtWidgets.QWidget):
    clicked = QtCore.Signal()

    def mouseReleaseEvent(self, event):
        super(_CardHeader, self).mouseReleaseEvent(event)
        if event.button() == QtCore.Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()


class Section(QtWidgets.QFrame):
    """
    A card: a title bar with an orange stripe, over a body that holds the controls.

    Clicking the title bar folds the body away; `key` remembers that between
    sessions. Fill it through body_layout; put small buttons in the title bar
    with add_header_widget.
    """

    def __init__(self, title, key, tooltip="", parent=None):
        super(Section, self).__init__(parent)
        self.setObjectName("GSCard")
        # Never taller than its content, so a folded card shrinks to its title bar.
        self.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Maximum)
        self._key = OPTVAR_COLLAPSED + key

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._header = _CardHeader()
        self._header.setObjectName("GSCardHeader")
        self._header.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self._header.setFixedHeight(28)
        self._header.setCursor(QtCore.Qt.PointingHandCursor)
        self._header.setToolTip(tooltip)
        self._header.clicked.connect(self.toggle)
        self._header_layout = QtWidgets.QHBoxLayout(self._header)
        self._header_layout.setContentsMargins(0, 0, 4, 0)
        self._header_layout.setSpacing(4)

        self._accent = QtWidgets.QFrame()
        self._accent.setObjectName("GSCardAccent")
        self._accent.setFixedWidth(3)
        self._arrow = QtWidgets.QToolButton()
        self._arrow.setObjectName("GSCardToggle")
        self._arrow.setFixedSize(16, 16)
        self._arrow.clicked.connect(lambda *_args: self.toggle())
        title_label = QtWidgets.QLabel(title)
        title_label.setObjectName("GSCardTitle")
        self._header_layout.addWidget(self._accent)
        self._header_layout.addSpacing(2)
        self._header_layout.addWidget(self._arrow)
        self._header_layout.addWidget(title_label)
        self._header_layout.addStretch(1)
        layout.addWidget(self._header)

        self.body = QtWidgets.QWidget()
        self.body_layout = QtWidgets.QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(10, 8, 10, 10)
        self.body_layout.setSpacing(6)
        layout.addWidget(self.body)

        collapsed = bool(cmds.optionVar(query=self._key)) if cmds.optionVar(exists=self._key) else False
        self.set_collapsed(collapsed)

    def add_header_widget(self, widget):
        """A small button at the right of the title bar. It doesn't fold the card."""
        self._header_layout.addWidget(widget)

    def toggle(self):
        self.set_collapsed(self.body.isVisible())

    def set_collapsed(self, collapsed):
        self.body.setVisible(not collapsed)
        self._arrow.setArrowType(QtCore.Qt.RightArrow if collapsed else QtCore.Qt.DownArrow)
        bar, stripe = gs_style.card_header_styles(collapsed)
        self._header.setStyleSheet(bar)
        self._accent.setStyleSheet(stripe)
        cmds.optionVar(intValue=(self._key, int(collapsed)))


# ---------------------------------------------------------------------------
# Log
# ---------------------------------------------------------------------------

class ToolLog(object):
    """
    One tool's lines in the panel's Log card.

    Call it like a function, log(message, level="info"), with level one of
    info / ok / warn / error; warn and error also reach Maya's command line.
    log.detail(message) is for the how - paths, settings, counts, one line per
    file - shown only while the Log's Verbose switch is on.
    The lines are kept while another tool is open, and shown again on return.
    """

    MAX_LINES = 500

    def __init__(self, name, hint=""):
        self.name = name
        self.hint = hint
        self.lines = []        # (level, rich text)
        self.view = None       # the LogView, while this tool is the open one

    def __call__(self, message, level="info"):
        line = (level, coloured_html(message, level))
        self.lines.append(line)
        del self.lines[:-self.MAX_LINES]
        if level in ("warn", "error"):
            cmds.warning("[GS Pipeline] {}: {}".format(self.name, message))
        if self.view is not None:
            self.view.append_line(line)

    def detail(self, message):
        self(message, "detail")

    def clear(self):
        self.lines = []
        if self.view is not None:
            self.view.show_log(self)

    def set_hint(self, hint):
        """What the empty log says, such as how to start."""
        self.hint = hint
        if self.view is not None:
            self.view.show_log(self)


class LogView(QtWidgets.QPlainTextEdit):
    """The read-only text in the Log card, showing one ToolLog at a time."""

    LINES = 12

    def __init__(self, parent=None):
        super(LogView, self).__init__(parent)
        self.setReadOnly(True)
        self.setFixedHeight(self.fontMetrics().lineSpacing() * self.LINES + 12)
        self._log = None
        self._verbose = False

    def set_verbose(self, verbose):
        self._verbose = verbose
        if self._log is not None:
            self.show_log(self._log)

    def _shows(self, level):
        return self._verbose or level != "detail"

    def show_log(self, log):
        if self._log is not None and self._log is not log:
            self._log.view = None
        self._log = log
        log.view = self
        self.clear()
        self.setPlaceholderText(log.hint)
        for level, text in log.lines:
            if self._shows(level):
                self.appendHtml(text)

    def append_line(self, line):
        level, text = line
        if not self._shows(level):
            return
        self.appendHtml(text)
        # Paint now, so a long action shows progress rather than a frozen log.
        self.repaint()

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        menu.addSeparator()
        clear = menu.addAction("Clear Log")
        clear.setEnabled(self._log is not None and bool(self._log.lines))
        clear.triggered.connect(lambda *_args: self._log.clear())
        # PySide6 names it exec(), PySide2 exec_().
        (getattr(menu, "exec", None) or menu.exec_)(event.globalPos())


# ---------------------------------------------------------------------------
# Tab bars
# ---------------------------------------------------------------------------

class NavBar(QtWidgets.QWidget):
    """A row of exclusive tab buttons that fill the panel's width."""

    changed = QtCore.Signal(int)

    def __init__(self, height, top=False, parent=None):
        super(NavBar, self).__init__(parent)
        self._height = height
        self._top = top
        self._buttons = []
        self._current = -1
        if top:
            self.setObjectName("GSNavBarTop")
            self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self._group = QtWidgets.QButtonGroup(self)
        self._group.setExclusive(True)
        self._layout = QtWidgets.QHBoxLayout(self)
        self._layout.setContentsMargins(4, 0, 4, 0)
        self._layout.setSpacing(0)

    def set_items(self, labels, current):
        self._current = current
        if labels == [button.text() for button in self._buttons]:
            self._buttons[current].setChecked(True)
            return
        for button in self._buttons:
            self._group.removeButton(button)
            self._layout.removeWidget(button)
            button.hide()
            button.deleteLater()
        self._buttons = []
        for index, label in enumerate(labels):
            button = QtWidgets.QToolButton()
            button.setText(label)
            button.setProperty("nav", True)
            button.setCheckable(True)
            button.setChecked(index == current)
            button.setFixedHeight(self._height)
            button.setCursor(QtCore.Qt.PointingHandCursor)
            button.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            # *_args: PySide2 passes `checked` to clicked, PySide6 doesn't.
            button.clicked.connect(lambda *_args, i=index: self._on_clicked(i))
            self._group.addButton(button, index)
            self._layout.addWidget(button)
            self._buttons.append(button)
        # A bar with one entry says nothing, except the top one, which names where you are.
        self.setVisible(self._top or len(labels) > 1)

    def _on_clicked(self, index):
        if index != self._current:
            self.changed.emit(index)


def _window_icon(floating):
    """The Pop Out / Dock button's icon, drawn in the panel's text colour.

    Pop out: a window with an arrow leaving it. Dock: a window with a panel at its left.
    """
    pixmap = QtGui.QPixmap(32, 32)
    pixmap.fill(QtCore.Qt.transparent)
    pixmap.setDevicePixelRatio(2.0)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.Antialiasing)
    colour = QtGui.QColor(gs_style.PANEL["text"])
    pen = QtGui.QPen(colour, 1.5)
    pen.setCapStyle(QtCore.Qt.RoundCap)
    pen.setJoinStyle(QtCore.Qt.RoundJoin)
    painter.setPen(pen)
    if floating:
        painter.drawRect(QtCore.QRectF(2.5, 3.5, 11, 10))
        painter.fillRect(QtCore.QRectF(2.5, 3.5, 4.5, 10), colour)
    else:
        box = QtGui.QPainterPath(QtCore.QPointF(8, 3.5))
        for x, y in ((2.5, 3.5), (2.5, 13.5), (12.5, 13.5), (12.5, 9)):
            box.lineTo(x, y)
        painter.drawPath(box)
        painter.drawLine(QtCore.QPointF(7.5, 8.5), QtCore.QPointF(13.5, 2.5))
        head = QtGui.QPainterPath(QtCore.QPointF(9.5, 2.5))
        head.lineTo(13.5, 2.5)
        head.lineTo(13.5, 6.5)
        painter.drawPath(head)
    painter.end()
    return QtGui.QIcon(pixmap)


class WindowButton(QtWidgets.QToolButton):
    """Pop Out / Dock, a full-width strip at the top of the panel: moves the panel
    into a window of its own, or docks it back.

    The panel can also be dragged out, so the button reads where the panel really
    is whenever it is shown or the mouse comes to it.
    """

    def __init__(self, is_floating, toggle, parent=None):
        super(WindowButton, self).__init__(parent)
        self.setObjectName("GSWindowButton")
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        self.setIconSize(QtCore.QSize(16, 16))
        self.setFixedHeight(24)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self._is_floating = is_floating
        self._floating = None
        self.clicked.connect(lambda *_args: toggle())
        self.refresh()

    def refresh(self):
        try:
            floating = bool(self._is_floating())
        except Exception:
            traceback.print_exc()
            floating = False
        if floating == self._floating:
            return
        self._floating = floating
        self.setIcon(_window_icon(floating))
        self.setText("Dock" if floating else "Pop Out")
        self.setToolTip("Dock the panel back at the left of Maya." if floating
                        else "Open the panel in a window of its own.")

    def enterEvent(self, event):
        super(WindowButton, self).enterEvent(event)
        self.refresh()


# ---------------------------------------------------------------------------
# The panel
# ---------------------------------------------------------------------------

class PipelinePanel(QtWidgets.QWidget):
    """`is_floating` and `toggle_floating`, when given, put a Pop Out / Dock strip above the tabs."""

    def __init__(self, categories, is_floating=None, toggle_floating=None, parent=None):
        super(PipelinePanel, self).__init__(parent)
        self.setObjectName(OBJECT_NAME)
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self.setStyleSheet(gs_style.panel_style(CHECK_ICON))
        self._categories = categories
        self._pages = {}       # (category, group, tab) indices -> built widget
        self._logs = {}        # (category, group) indices -> that tool's ToolLog
        self._current = None   # indices of the tab on screen

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._window_button = None
        if is_floating and toggle_floating:
            self._window_button = WindowButton(is_floating, toggle_floating)
            root.addWidget(self._window_button)
        self._category_bar = NavBar(32, top=True)
        self._group_bar = NavBar(26)
        self._tab_bar = NavBar(24)
        for bar in (self._category_bar, self._group_bar, self._tab_bar):
            root.addWidget(bar)
        self._category_bar.changed.connect(lambda index: self.select_indices(index, 0, 0))
        self._group_bar.changed.connect(lambda index: self.select_indices(self._current[0], index, 0))
        self._tab_bar.changed.connect(
            lambda index: self.select_indices(self._current[0], self._current[1], index))

        # The tab scrolls when the dock is shorter than it; it never scrolls sideways.
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        host = QtWidgets.QWidget()
        host.setObjectName("GSPanelHost")
        host.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self._host_layout = QtWidgets.QVBoxLayout(host)
        self._host_layout.setContentsMargins(6, 6, 6, 6)
        self._host_layout.setSpacing(0)
        self._host_layout.addStretch(1)
        scroll.setWidget(host)
        root.addWidget(scroll, 1)

        # The Log stays put under whichever tab is open.
        log_holder = QtWidgets.QWidget()
        log_holder.setObjectName("GSPanelHost")
        log_holder.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        log_layout = QtWidgets.QVBoxLayout(log_holder)
        log_layout.setContentsMargins(6, 0, 6, 6)
        log_card = Section("Log", "panel_log", "What the open tool did. Right-click to clear it.")
        self._log_view = LogView()
        log_card.body_layout.addWidget(self._log_view)
        verbose = QtWidgets.QToolButton()
        verbose.setObjectName("GSHeaderToggle")
        verbose.setText("Verbose")
        verbose.setCheckable(True)
        verbose.setToolTip("Also show the details: files, settings, one line per object.")
        verbose.setChecked(bool(cmds.optionVar(query=OPTVAR_VERBOSE))
                           if cmds.optionVar(exists=OPTVAR_VERBOSE) else False)
        self._log_view.set_verbose(verbose.isChecked())
        verbose.toggled.connect(lambda *_args: self._on_verbose(verbose.isChecked()))
        log_card.add_header_widget(verbose)
        log_layout.addWidget(log_card)
        root.addWidget(log_holder)

        self.select(*self._saved_labels())

    # -- picking a tab --------------------------------------------------------
    def select(self, category=None, group=None, tab=None):
        """Show a tab by its labels. A label left out (or unknown) means the first one."""
        c = _index_of(self._categories, category)
        g = _index_of(self._categories[c].groups, group)
        t = _index_of(self._categories[c].groups[g].tabs, tab)
        self.select_indices(c, g, t)

    def select_indices(self, c, g, t):
        category = self._categories[c]
        group = category.groups[g]
        self._category_bar.set_items([item.label for item in self._categories], c)
        self._group_bar.set_items([item.label for item in category.groups], g)
        self._tab_bar.set_items([item.label for item in group.tabs], t)

        if self._current in self._pages:
            self._pages[self._current].hide()
        self._current = (c, g, t)
        log = self._logs.get((c, g))
        if log is None:
            log = self._logs[(c, g)] = ToolLog(group.label)
        self._log_view.show_log(log)
        page = self._pages.get(self._current)
        if page is None:
            page = self._build_page(group.tabs[t], log)
            # Spare height goes to the stretch below the tab, not into its cards.
            page.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Maximum)
            self._pages[self._current] = page
            self._host_layout.insertWidget(self._host_layout.count() - 1, page)
        page.show()
        cmds.optionVar(stringValue=(OPTVAR_LAST_TAB, "|".join(
            (category.label, group.label, group.tabs[t].label))))

    def refresh_window_button(self):
        if self._window_button is not None:
            self._window_button.refresh()

    def showEvent(self, event):
        super(PipelinePanel, self).showEvent(event)
        self.refresh_window_button()

    def _on_verbose(self, verbose):
        cmds.optionVar(intValue=(OPTVAR_VERBOSE, int(verbose)))
        self._log_view.set_verbose(verbose)

    @staticmethod
    def _build_page(tab, log):
        # Built with no parent, and only put in the panel once it is whole: a tab
        # that fails half-way is then simply dropped, never shown half-built.
        try:
            return tab.build(log)
        except Exception:
            traceback.print_exc()
            log("This tab couldn't open. The Script Editor says why.", "error")
            return field_label("Couldn't open {}.".format(tab.label))

    @staticmethod
    def _saved_labels():
        if not cmds.optionVar(exists=OPTVAR_LAST_TAB):
            return ()
        return tuple(cmds.optionVar(query=OPTVAR_LAST_TAB).split("|"))[:3]


def _index_of(items, label):
    for index, item in enumerate(items):
        if item.label == label:
            return index
    return 0
