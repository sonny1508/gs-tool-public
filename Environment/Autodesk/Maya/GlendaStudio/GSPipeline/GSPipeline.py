# -*- coding: utf-8 -*-
"""
GSPipeline startup script (Maya 2022+ / Python 3).

Builds the GSPipeline menu and shelf from tool_config.py, plus
Projects/project_config.py when it is deployed. Groups become (possibly nested)
submenus; tools become menu items and shelf buttons, and a tool with a "hotkey"
gets that shortcut. The menu and the shelf both open with the GS Pipeline panel
(gs_panel), which PANEL_HOTKEY toggles; tools that live in the panel have no
entry of their own.

Every menu item, shelf button and hotkey runs its tool through run_tool(), by
the tool's id, which reports each use to gs_usage.

Imported at launch by GlendaStudio/startup/gs_startup.py; createMenuAndShelf()
runs automatically at import via executeDeferred().
"""

import os

import maya.cmds as cmds
import maya.mel as mel
import maya.utils

import gs_shelves
import gs_usage

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECTS_DIR = os.path.join(SCRIPT_DIR, "Projects")
PROJECT_CONFIG = os.path.join(PROJECTS_DIR, "project_config.py")
ICON_DIRS = [os.path.join(SCRIPT_DIR, "Icons"), os.path.join(PROJECTS_DIR, "Icons")]
DEFAULT_ICON = "pythonFamily.png"

MENU_LABEL = "GS Pipeline"
MENU_ID = "gspipelineMenu"
SHELF_NAME = "GSPipeline"

# Shared with GSTools' own hotkeys (GS_Spread's Alt+S), so studio shortcuts sit
# in one set. Maya_Default is locked, so it is cloned into this one when current.
HOTKEY_SET = "GSTools"
HOTKEY_CATEGORY = "GSPipeline"
# Every runtime command this file makes starts with this, so a key bound by an
# earlier version (Ctrl+Shift+G once opened GS File Transfer) is ours to rebind.
HOTKEY_PREFIX = "GSPipeline_"

PANEL_LABEL = "GS Pipeline Panel"
# Free in Maya 2022 and 2026; the key Blender's GS Pipeline and 3ds Max use too.
PANEL_HOTKEY = "Ctrl+Shift+G"
PANEL_SHOW = "import gs_panel; gs_panel.show(source='menu')"
PANEL_TOGGLE = "import gs_panel; gs_panel.toggle(source={!r})"
# Read by gs_panel, which shows the shortcut at the top of the panel. Kept as a
# string rather than imported: gs_panel loads Qt, this file must not.
PANEL_SHORTCUT_OPTVAR = "gs_panel_shortcut"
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
    print("[GS Pipeline] Icon not found: {} (using default)".format(icon))
    return DEFAULT_ICON


# Tools by id, from the config the menu was last built from.
_tools_by_id = {}


def _index_tools(config):
    _tools_by_id.clear()
    for tool in _tools(config):
        tool_id = tool.get("id")
        if not tool_id or tool_id in _tools_by_id:
            cmds.warning('[GS Pipeline] {} needs an "id" of its own in the config; it is left out.'
                         .format(tool.get("name", tool.get("script"))))
            continue
        _tools_by_id[tool_id] = tool


def _listed(tool):
    return _tools_by_id.get(tool.get("id")) is tool


def _build_command(tool, source):
    """Command string for a tool's menu item, shelf button or hotkey."""
    return "import GSPipeline; GSPipeline.run_tool({!r}, {!r})".format(tool["id"], source)


def run_tool(tool_id, source):
    """Run a configured tool and report the use.

    Python scripts are run with __name__ == '__main__' so tools guarded by
    `if __name__ == "__main__":` fire, while tools that build their UI at
    module level also work. MEL files are sourced.
    """
    if tool_id not in _tools_by_id:
        _index_tools(_load_config())
    tool = _tools_by_id.get(tool_id)
    if tool is None:
        cmds.warning("[GS Pipeline] There is no tool '{}' any more. Rebuild the shelf from the "
                     "GS Pipeline menu.".format(tool_id))
        return
    path = os.path.join(SCRIPT_DIR, tool["script"]).replace("\\", "/")
    with gs_usage.using(tool_id, tool["name"], source):
        if path.lower().endswith(".mel"):
            mel.eval('source "{}";'.format(path))
            return
        with open(path, encoding="utf-8") as handle:
            code = compile(handle.read(), path, "exec")
        exec(code, {"__name__": "__main__", "__file__": path})


def has_tool(tool_id):
    """True when run_tool knows tool_id (a menu, shelf or project tool)."""
    if tool_id not in _tools_by_id:
        _index_tools(_load_config())
    return tool_id in _tools_by_id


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
        elif _listed(entry):
            cmds.menuItem(
                parent=parent,
                label=entry["name"],
                command=_build_command(entry, "menu"),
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
        elif _listed(entry):
            cmds.shelfButton(
                parent=shelf,
                label=entry["name"],
                annotation=entry["name"],
                image=_resolve_icon(entry),
                command=_build_command(entry, "shelf"),
                width=35,
                height=35,
            )
            first = False
    return first


def _build_panel_button(shelf):
    """The shelf's first button: the GS Pipeline panel, ahead of the tools."""
    icon = os.path.join(SCRIPT_DIR, "Icons", PANEL_ICON).replace("\\", "/")
    has_icon = os.path.exists(icon)
    cmds.shelfButton(
        parent=shelf,
        label=PANEL_LABEL,
        annotation="{} ({})".format(PANEL_LABEL, PANEL_HOTKEY),
        image=icon if has_icon else DEFAULT_ICON,
        imageOverlayLabel="" if has_icon else "GSP",
        command=PANEL_TOGGLE.format("shelf"),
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
    """Bind `hotkey` to `command`. False when the artist has the key bound to something else."""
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
        cmds.warning("[GS Pipeline] {} is already bound to '{}' in hotkey set '{}'; {} has no "
                     "shortcut.".format(hotkey, taken, hotkey_set, name))
        return False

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
    print("[GS Pipeline] {} bound to {} (hotkey set '{}').".format(name, hotkey, hotkey_set))
    return True


def _bind_hotkeys(config):
    bindings = [(PANEL_LABEL, PANEL_HOTKEY, PANEL_TOGGLE.format("hotkey"))]
    bindings += [(tool["name"], tool["hotkey"], _build_command(tool, "hotkey"))
                 for tool in _tools(config) if tool.get("hotkey") and _listed(tool)]
    for name, hotkey, command in bindings:
        try:
            bound = _bind_hotkey(name, hotkey, command)
        except Exception as e:
            bound = False
            cmds.warning("[GS Pipeline] Could not bind {} for {}: {}".format(hotkey, name, e))
        if name == PANEL_LABEL:
            if bound:
                cmds.optionVar(stringValue=(PANEL_SHORTCUT_OPTVAR, hotkey))
            else:
                cmds.optionVar(remove=PANEL_SHORTCUT_OPTVAR)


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
        _index_tools(config)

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

        print("[GS Pipeline] Menu and shelf created.")

        # ---- Hotkeys ---- (each failure is warned about on its own)
        _bind_hotkeys(config)

    except Exception as e:
        cmds.warning("[GS Pipeline] Failed to create menu and shelf: {}".format(e))
        import traceback
        traceback.print_exc()


maya.utils.executeDeferred(createMenuAndShelf)
