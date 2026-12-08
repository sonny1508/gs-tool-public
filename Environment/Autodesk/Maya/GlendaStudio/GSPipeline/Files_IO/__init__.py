# -*- coding: utf-8 -*-
"""GS Pipeline panel > File I/O."""

from gs_panel.framework import Category

from . import gs_file_export, gs_file_transfer

CATEGORY = Category("File I/O", (gs_file_transfer.GROUP, gs_file_export.GROUP))
