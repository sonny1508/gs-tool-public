# -*- coding: utf-8 -*-
"""Lets an add-on hear that a studio tool ran. Nothing listens unless one registers.

    with gs_usage.using("lod_checker", "LOD Checker", "shelf"):
        run_the_tool()

    gs_usage.record("file_transfer", "Transfer", "panel", action="send")

Tool ids are stable snake_case and the same for the same tool in every DCC.
"""

import contextlib

_listeners = []


def add_listener(listener):
    """listener(tool_id, name, source, action, error) runs after every recorded use; error is the exception or None."""
    if listener not in _listeners:
        _listeners.append(listener)


def record(tool_id, name, source, action=None, error=None):
    """Report one use of a tool. Never raises."""
    for listener in list(_listeners):
        try:
            listener(tool_id, name, source, action, error)
        except Exception:
            pass


@contextlib.contextmanager
def using(tool_id, name, source, action=None):
    """Record the with-block as one use: ok, or the error it raised (which still propagates)."""
    try:
        yield
    except Exception as exc:
        record(tool_id, name, source, action, exc)
        raise
    record(tool_id, name, source, action)
