# -*- coding: utf-8 -*-
"""GSPipeline panel > Tools."""

from gs_panel.framework import Category

from . import maya_tools

CATEGORY = Category("Tools", (maya_tools.GROUP,))
