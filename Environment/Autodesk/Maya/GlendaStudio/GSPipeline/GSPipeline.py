# -*- coding: utf-8 -*-
"""
GSPipeline startup script (Maya 2022+ / Python 3).

Builds the GSPipeline menu and shelf from tool_config.py, plus
Projects/project_config.py when it is deployed. Groups become (possibly nested)
submenus; tools become menu items and shelf buttons, and a tool with a "hotkey"
gets that shortcut. The menu and the shelf both open with the GSPipeline panel
(gs_panel), which PANEL_HOTKEY toggles; tools that live in the panel have no
entry of their own.

Imported at launch by GlendaStudio/startup/gs_startup.py; createMenuAndShelf()
runs automatically at import via executeDeferred().
"""

import os

import maya.cmds as cmds
import maya.utils

import gs_shelves

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECTS_DIR = os.path.join(SCRIPT_DIR, "Projects")
PROJECT_CONFIG = os.path.join(PROJECTS_DIR, "project_config.py")
ICON_DIRS = [os.path.join(SCRIPT_DIR, "Icons"), os.path.join(PROJECTS_DIR, "Icons")]
DEFAULT_ICON = "pythonFamily.png"

MENU_LABEL = "GSPipeline"
MENU_ID = "gspipelineMenu"
SHELF_NAME = "GSPipeline"

# Shared with GSTools' own hotkeys (GS_Spread's Alt+S), so studio shortcuts sit
# in one set. Maya_Default is locked, so it is cloned into this one when current.
HOTKEY_SET = "GSTools"
HOTKEY_CATEGORY = "GSPipeline"
# Every runtime command this file makes starts with this, so a key bound by an
# earlier version (Ctrl+Shift+G once opened GS File Transfer) is ours to rebind.
HOTKEY_PREFIX = "GSPipeline_"

PANEL_LABEL = "GSPipeline Panel"
# Free in Maya 2022 and 2026; the key Blender's GS Pipeline and 3ds Max use too.
PANEL_HOTKEY = "Ctrl+Shift+G"
PANEL_SHOW = "import gs_panel; gs_panel.show()"
PANEL_TOGGLE = "import gs_panel; gs_panel.toggle()"
# Drop an icon with this name in Icons/ to replace the default one on the shelf.
PANEL_ICON = "GSPipeline_Panel_Icon.ico"


def _is_group(entry):
    """A group is a (label, children) tuple; a tool is a dict."""
    return isinstance(entry, tuple)


def _resolve_icon(tool):
    icon = tool.get("icon")
    if not icon:
        return DEFAULT_ICON
    for icons_dir in ICON_DIRS:
        icon_path = os.path.join(icons_dir, icon).replace("\\", "/")
        if os.path.exists(icon_path):
            return icon_path
    print("[GSPipeline] Icon not found: {} (using default)".format(icon))
    return DEFAULT_ICON


def _build_command(tool):
    """Command string that launches a tool.

    Python scripts are run with __name__ == '__main__' so tools guarded by
    `if __name__ == "__main__":` fire, while tools that build their UI at
    module level also work. MEL files are sourced.
    """
    abs_path = os.path.join(SCRIPT_DIR, tool["script"]).replace("\\", "/")
    if abs_path.lower().endswith(".mel"):
        return "import maya.mel as mel; mel.eval('source \"{0}\";')".format(abs_path)
    return (
        "with open(r'{0}', encoding='utf-8') as _f: "
        "exec(compile(_f.read(), r'{0}', 'exec'), "
        "{{'__name__': '__main__', '__file__': r'{0}'}})"
    ).format(abs_path)


def _build_menu(entries, parent):
    """Recursively populate a menu from config entries."""
    if not entries:
        cmds.menuItem(parent=parent, label="(empty)", enable=False)
        return
    for entry in entries:
        if _is_group(entry):
            label, children = entry
            submenu = cmds.menuItem(parent=parent, label=label, subMenu=True, tearOff=True)
            _build_menu(children, submenu)
        else:
            cmds.menuItem(
                parent=parent,
                label=entry["name"],
                command=_build_command(entry),
            )


def _build_shelf(entries, shelf, first=True):
    """Recursively add shelf buttons, with a separator at every group boundary.

    `first` tracks whether the next button is the very first on the shelf, so we
    don't emit a leading separator. Returns the updated `first` flag.
    """
    for entry in entries:
        if _is_group(entry):
            children = entry[1]
            if not first:
                cmds.separator(parent=shelf, style="shelf", horizontal=False)
            first = _build_shelf(children, shelf, first)
        else:
            cmds.shelfButton(
                parent=shelf,
                label=entry["name"],
                annotation=entry["name"],
                image=_resolve_icon(entry),
                command=_build_command(entry),
                width=35,
                height=35,
            )
            first = False
    return first


def _build_panel_button(shelf):
    """The shelf's first button: the GSPipeline panel, ahead of the tools."""
    icon = os.path.join(SCRIPT_DIR, "Icons", PANEL_ICON).replace("\\", "/")
    has_icon = os.path.exists(icon)
    cmds.shelfButton(
        parent=shelf,
        label=PANEL_LABEL,
        annotation="{} ({})".format(PANEL_LABEL, PANEL_HOTKEY),
        image=icon if has_icon else DEFAULT_ICON,
        imageOverlayLabel="" if has_icon else "GSP",
        command=PANEL_TOGGLE,
        width=35,
        height=35,
    )


def _tools(entries):
    """Every tool dict in the config, depth first."""
    for entry in entries:
        if _is_group(entry):
            for tool in _tools(entry[1]):
                yield tool
        else:
            yield entry


def _parse_hotkey(text):
    """'Ctrl+Shift+G' -> (key, ctrl, alt). Shift is an upper-case key, as in Maya's own set."""
    parts = [part.strip().lower() for part in text.split("+")]
    key = parts[-1]
    modifiers = set(parts[:-1])
    unknown = modifiers - {"ctrl", "alt", "shift"}
    if not key or unknown:
        raise ValueError("can't read hotkey '{}'".format(text))
    if "shift" in modifiers:
        key = key.upper()
    return key, "ctrl" in modifiers, "alt" in modifiers


def _ensure_editable_hotkey_set():
    current = cmds.hotkeySet(query=True, current=True)
    if current and current != "Maya_Default":
        return current
    if not cmds.hotkeySet(HOTKEY_SET, exists=True):
        cmds.hotkeySet(HOTKEY_SET, source=current or "Maya_Default", current=True)
    else:
        cmds.hotkeySet(HOTKEY_SET, edit=True, current=True)
    return HOTKEY_SET


def _bind_hotkey(name, hotkey, command):
    key, ctrl, alt = _parse_hotkey(hotkey)
    ident = HOTKEY_PREFIX + "".join(c if c.isalnum() else "_" for c in name)
    name_command = ident + "NameCommand"

    # The set first: the clash check below reads the current set.
    hotkey_set = _ensure_editable_hotkey_set()

    # Leave a key the artist has bound to something else alone. `hotkey -query
    # -name` reads this exact chord in the current set. (The first version asked
    # hotkeyCheck instead, and Ctrl+Shift+G never got bound - most likely it
    # answered for Ctrl+G, Group.)
    taken = cmds.hotkey(key, query=True, name=True, ctrlModifier=ctrl, altModifier=alt)
    if taken and not taken.startswith(HOTKEY_PREFIX):
        cmds.warning("[GSPipeline] {} is already bound to '{}' in hotkey set '{}'; {} has no "
                     "shortcut.".format(hotkey, taken, hotkey_set, name))
        return

    # default=True keeps it out of the user's saved runtime commands, so it is
    # made fresh each session; on a menu rebuild within the session it already exists.
    if not cmds.runTimeCommand(ident, query=True, exists=True):
        cmds.runTimeCommand(ident, command=command, commandLanguage="python",
                            category=HOTKEY_CATEGORY, annotation=name, default=True)
    # `hotkey -name` binds a nameCommand, which wraps the runtime command. Bind
    # whatever name Maya actually gave it.
    name_command = cmds.nameCommand(name_command, annotation=name, command=ident,
                                    sourceType="mel") or name_command
    cmds.hotkey(keyShortcut=key, ctrlModifier=ctrl, altModifier=alt, name=name_command)
    print("[GSPipeline] {} bound to {} (hotkey set '{}').".format(name, hotkey, hotkey_set))


def _bind_hotkeys(config):
    bindings = [(PANEL_LABEL, PANEL_HOTKEY, PANEL_TOGGLE)]
    bindings += [(tool["name"], tool["hotkey"], _build_command(tool))
                 for tool in _tools(config) if tool.get("hotkey")]
    for name, hotkey, command in bindings:
        try:
            _bind_hotkey(name, hotkey, command)
        except Exception as e:
            cmds.warning("[GSPipeline] Could not bind {} for {}: {}".format(hotkey, name, e))


def _load_config():
    """Re-read on every call, so edits show up without restarting Maya."""
    import importlib
    import importlib.util
    import tool_config
    importlib.reload(tool_config)
    tools = list(tool_config.TOOLS)
    if os.path.exists(PROJECT_CONFIG):
        spec = importlib.util.spec_from_file_location("gs_project_config", PROJECT_CONFIG)
        project_config = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(project_config)
        tools.extend(project_config.TOOLS)
    return tools


def createMenuAndShelf():
    try:
        config = _load_config()

        # ---- Menu ----
        if cmds.menu(MENU_ID, exists=True):
            cmds.deleteUI(MENU_ID, menu=True)
        menu = cmds.menu(MENU_ID, label=MENU_LABEL, parent="MayaWindow", tearOff=True)
        cmds.menuItem(parent=menu, label=PANEL_LABEL, command=PANEL_SHOW,
                      annotation="The studio tools in one docked panel ({}).".format(PANEL_HOTKEY))
        cmds.menuItem(parent=menu, divider=True)
        _build_menu(config, menu)

        # ---- Shelf ----
        def fill_shelf(shelf):
            _build_panel_button(shelf)
            _build_shelf(config, shelf, first=False)
        gs_shelves.replace_shelf(SHELF_NAME, fill_shelf)

        print("[GSPipeline] Menu and shelf created.")

        # ---- Hotkeys ---- (each failure is warned about on its own)
        _bind_hotkeys(config)

    except Exception as e:
        cmds.warning("[GSPipeline] Failed to create menu and shelf: {}".format(e))
        import traceback
        traceback.print_exc()


maya.utils.executeDeferred(createMenuAndShelf)
