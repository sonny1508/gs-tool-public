"""Operators of no one category, run by shortcut rather than from a tab.

GS Pipeline Settings lists them under Operators, each with a button and its
shortcut. A new one: a module with OPERATOR (a panel.QuickOperator), its
operator and shortcut, and register() / unregister(); add it to MODULES in
list order.
"""
from __future__ import annotations

from .. import common
from . import unhide_last

MODULES = (unhide_last,)
OPERATORS = tuple(module.OPERATOR for module in MODULES)


def register():
    common.register_modules(MODULES)


def unregister():
    common.unregister_modules(MODULES)
