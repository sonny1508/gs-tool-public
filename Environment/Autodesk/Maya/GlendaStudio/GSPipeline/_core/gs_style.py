# -*- coding: utf-8 -*-
"""
gs_style - the Glenda Studio colour scheme for tool windows.

The one place the studio colours are defined. Tools import this instead of
copying hex codes, so a change here reaches every window. It has no Qt import -
it only builds style sheet strings and colour values - so it works the same
under PySide2 and PySide6, and in maya.cmds windows through rgb().

    import gs_style
    gs_style.style_button(check_button, gs_style.STUDIO_RED)

Which colour goes where is in Docs/Maya_UI_Guidelines.md, section 4.
"""

# Every primary action button is studio red. Orange is loud: it is kept for
# small accents and for a toggle that is on, never for an action button.
STUDIO_RED = "#6b0914"
STUDIO_ORANGE = "#f6921e"
BUTTON_TEXT = "#ffffff"

# Log and status text, by level. Plain information keeps the default colour.
LOG_COLOURS = {"ok": "#7ec87e", "warn": "#e0b64c", "error": "#e06c6c"}

# Maya's own button grey, which a disabled studio button fades towards.
_DISABLED_BASE = "#444444"
_DISABLED_TEXT = "#8a8a8a"

# A scroll bar that reads against Maya's greys, whose own is easy to miss.
SCROLL_TRACK = "#2b2b2b"
SCROLL_HANDLE = "#a0a0a0"

# A section's header: darker than Maya's window grey (#444444), where its buttons
# are lighter (#5d5d5d), so that a header never reads as one more button.
SECTION_HEADER = "#383838"


def _channels(colour):
    return [int(colour[i:i + 2], 16) for i in (1, 3, 5)]


def mix(colour, other, amount):
    """`colour` moved `amount` (0-1) of the way to `other`, both '#rrggbb'."""
    return "#" + "".join("{:02x}".format(int(round(a + (b - a) * amount)))
                         for a, b in zip(_channels(colour), _channels(other)))


def rgb(colour):
    """`colour` as an (r, g, b) tuple in 0-1, for maya.cmds backgroundColor=."""
    return tuple(channel / 255.0 for channel in _channels(colour))


def button_style(colour):
    """Style sheet for a QPushButton filled with `colour`, with hover, pressed and disabled looks."""
    return (
        "QPushButton {{ background-color: {base}; color: {text}; font-weight: bold; }}"
        "QPushButton:hover {{ background-color: {hover}; }}"
        "QPushButton:pressed {{ background-color: {pressed}; }}"
        "QPushButton:disabled {{ background-color: {disabled}; color: {disabled_text}; }}"
    ).format(base=colour, text=BUTTON_TEXT,
             hover=mix(colour, "#ffffff", 0.15),
             pressed=mix(colour, "#000000", 0.2),
             disabled=mix(colour, _DISABLED_BASE, 0.75),
             disabled_text=_DISABLED_TEXT)


def style_button(button, colour):
    """Fill a QPushButton with a studio colour. Returns the button."""
    button.setStyleSheet(button_style(colour))
    return button


def toggle_style(colour=STUDIO_ORANGE):
    """Style sheet for a checkable QPushButton that switches something on, like a
    viewport view: Maya's grey while off, filled with `colour` while on, so that
    nobody forgets it is on.

    The border is what makes Qt paint the fill: given a background colour alone,
    a style may draw its own pressed-in button over it."""
    return (
        "QPushButton:checked {{ background-color: {base}; color: {text}; font-weight: bold;"
        " border: 1px solid {pressed}; border-radius: 2px; }}"
        "QPushButton:checked:hover {{ background-color: {hover}; }}"
        "QPushButton:checked:pressed {{ background-color: {pressed}; }}"
    ).format(base=colour, text=BUTTON_TEXT,
             hover=mix(colour, "#ffffff", 0.15),
             pressed=mix(colour, "#000000", 0.2))


def style_toggle(button, colour=STUDIO_ORANGE):
    """Make a checkable QPushButton fill with a studio colour while on. Returns the button."""
    button.setStyleSheet(toggle_style(colour))
    return button


def section_header_style():
    """Style sheet for a section's header, a QPushButton and any QToolButton beside it.

    It reads as a title. The hover and pressed looks are there for a header that
    can also be clicked; one that can't should ignore the mouse.
    """
    return (
        "QPushButton, QToolButton {{ background-color: {base}; border: none; }}"
        "QPushButton {{ text-align: left; padding: 3px 8px; }}"
        "QPushButton:hover, QToolButton:hover {{ background-color: {hover}; }}"
        "QPushButton:pressed, QToolButton:pressed {{ background-color: {pressed}; }}"
    ).format(base=SECTION_HEADER,
             hover=mix(SECTION_HEADER, "#ffffff", 0.15),
             pressed=mix(SECTION_HEADER, "#000000", 0.2))


def style_section_header(widget):
    """Make a button into part of a section's header. Returns the widget."""
    widget.setStyleSheet(section_header_style())
    return widget


# The GS Pipeline panel's own dark theme, darker than Maya's window grey so its
# cards and text stand out. Every main button is studio red; orange is kept for
# small accents (card stripes, the open tab, a focused field) because it is loud.
PANEL = {
    "bg": "#2a2a2a",
    "bar": "#222222",        # the top tab bar
    "card": "#333333",
    "card_header": "#3c3c3c",
    "input": "#1f1f1f",
    "border": "#474747",
    "button": "#444444",
    "text": "#dddddd",
    "text_dim": "#999999",
    "title": "#ffffff",
}


def panel_style(check_icon):
    """Style sheet for the whole GS Pipeline panel, set once on the panel itself.

    check_icon is the path of the tick drawn in a ticked checkbox.

    Widgets opt into the special looks by objectName or property:
    GSCard / GSCardTitle (a section card; its title bar and stripe are styled
    by card_header_styles),
    nav="true" (a tab button), primary="true" (a main action), dim="true"
    (a secondary label), subheading="true" (a group inside a card),
    GSIconButton, GSHeaderToggle (an on/off switch in a card's title bar),
    GSWindowButton (the Pop Out / Dock strip above the tabs).
    """
    p = dict(PANEL)
    p.update(
        red=STUDIO_RED,
        red_hover=mix(STUDIO_RED, "#ffffff", 0.15),
        red_pressed=mix(STUDIO_RED, "#000000", 0.25),
        red_disabled=mix(STUDIO_RED, PANEL["button"], 0.7),
        orange=STUDIO_ORANGE,
        button_hover=mix(PANEL["button"], "#ffffff", 0.1),
        button_pressed=mix(PANEL["button"], "#000000", 0.2),
        selection=mix(STUDIO_RED, "#ffffff", 0.2),
        handle="#5a5a5a",
        handle_hover="#787878",
        indicator_border="#5c5c5c",
        check_icon=check_icon.replace("\\", "/"),
    )
    return """
#GSPipelinePanel, #GSPanelHost {{ background-color: {bg}; }}
QScrollArea {{ background: transparent; border: none; }}
QLabel, QCheckBox, QRadioButton {{ color: {text}; background: transparent; }}
QLabel:disabled, QCheckBox:disabled, QRadioButton:disabled, QLabel[dim="true"] {{ color: {text_dim}; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 12px; height: 12px;
    background-color: {input}; border: 1px solid {indicator_border}; }}
QCheckBox::indicator {{ border-radius: 2px; }}
QRadioButton::indicator {{ border-radius: 7px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {orange}; }}
QCheckBox::indicator:checked {{ background-color: {orange}; border-color: {orange};
    image: url({check_icon}); }}
QRadioButton::indicator:checked {{ border-color: {orange};
    background-color: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
        stop:0 {orange}, stop:0.5 {orange}, stop:0.6 {input}, stop:1 {input}); }}

#GSNavBarTop {{ background-color: {bar}; }}
QToolButton#GSWindowButton {{ background-color: {bar}; color: {text_dim}; border: none;
    border-bottom: 1px solid {border}; padding: 2px 8px; }}
QToolButton#GSWindowButton:hover {{ background-color: {button}; color: {text}; }}
QToolButton#GSWindowButton:pressed {{ background-color: {button_pressed}; }}
QToolButton[nav="true"] {{ background: transparent; color: {text_dim}; border: none;
    border-bottom: 2px solid transparent; padding: 4px 10px; }}
QToolButton[nav="true"]:hover {{ color: {text}; }}
QToolButton[nav="true"]:checked {{ color: {title}; font-weight: bold; border-bottom: 2px solid {orange}; }}

#GSCard {{ background-color: {card}; border-radius: 4px; }}
QLabel#GSCardTitle {{ color: {title}; font-weight: bold; }}
QToolButton#GSCardToggle {{ background: transparent; border: none; color: {text_dim}; }}

QLineEdit, QComboBox, QPlainTextEdit {{ background-color: {input}; color: {text};
    border: 1px solid {border}; border-radius: 3px; padding: 3px 6px;
    selection-background-color: {selection}; selection-color: {title}; }}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {orange}; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {text_dim}; }}
QComboBox QLineEdit {{ border: none; background: transparent; padding: 0; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QAbstractItemView {{ background-color: {input}; color: {text}; border: 1px solid {border};
    selection-background-color: {selection}; selection-color: {title}; outline: 0; }}

QPushButton {{ background-color: {button}; color: {text}; border: none; border-radius: 3px;
    padding: 4px 10px; }}
QPushButton:hover {{ background-color: {button_hover}; }}
QPushButton:pressed {{ background-color: {button_pressed}; }}
QPushButton:disabled {{ color: {text_dim}; }}
QPushButton[primary="true"] {{ background-color: {red}; color: {title}; font-weight: bold; }}
QPushButton[primary="true"]:hover {{ background-color: {red_hover}; }}
QPushButton[primary="true"]:pressed {{ background-color: {red_pressed}; }}
QPushButton[primary="true"]:disabled {{ background-color: {red_disabled}; color: {text_dim}; }}

QToolButton#GSIconButton {{ background: transparent; border: none; border-radius: 3px; padding: 2px; }}
QToolButton#GSIconButton:hover {{ background-color: {button_hover}; }}
QToolButton#GSHeaderToggle {{ background: transparent; color: {text_dim}; border: 1px solid {border};
    border-radius: 3px; padding: 1px 6px; }}
QToolButton#GSHeaderToggle:hover {{ color: {text}; border-color: {text_dim}; }}
QToolButton#GSHeaderToggle:checked {{ background-color: {orange}; border-color: {orange};
    color: {input}; font-weight: bold; }}
QLabel[subheading="true"] {{ color: {text_dim}; font-weight: bold; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {handle}; min-height: 30px; margin: 2px; border-radius: 3px; }}
QScrollBar::handle:vertical:hover {{ background: {handle_hover}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; border: none; background: none; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
""".format(**p)


def card_header_styles(collapsed):
    """(title bar, orange stripe) style sheets for a panel card, open or folded.

    Set on the two widgets themselves, so a fold re-styles them at once. A
    property selector in panel_style would need style().polish(), and Maya swaps
    its QStyle while it starts, which left the panel blank at launch."""
    if collapsed:
        bar_radius = "border-radius: 4px;"
        stripe_radius = "border-top-left-radius: 4px; border-bottom-left-radius: 4px;"
    else:
        bar_radius = "border-top-left-radius: 4px; border-top-right-radius: 4px;"
        stripe_radius = "border-top-left-radius: 4px;"
    bar = "#GSCardHeader {{ background-color: {}; {} }}".format(PANEL["card_header"], bar_radius)
    stripe = "#GSCardAccent {{ background-color: {}; {} }}".format(STUDIO_ORANGE, stripe_radius)
    return bar, stripe


def scrollbar_style():
    """Style sheet for a vertical QScrollBar that artists can't miss."""
    return (
        "QScrollBar:vertical {{ background: {track}; width: 16px; margin: 0; }}"
        "QScrollBar::handle:vertical {{ background: {handle}; min-height: 40px;"
        " margin: 2px; border-radius: 3px; }}"
        "QScrollBar::handle:vertical:hover {{ background: {hover}; }}"
        "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical"
        " {{ height: 0; border: none; background: none; }}"
        "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}"
    ).format(track=SCROLL_TRACK, handle=SCROLL_HANDLE,
             hover=mix(SCROLL_HANDLE, "#ffffff", 0.3))


def style_scrollbar(scroll_bar):
    """Make a vertical QScrollBar stand out. Returns the scroll bar."""
    scroll_bar.setStyleSheet(scrollbar_style())
    return scroll_bar
