# -*- coding: utf-8 -*-
"""GS Pipeline panel > Tools."""

from gs_panel.framework import Category

from . import launchers

CATEGORY = Category("Tools", (launchers.GROUP,))
