"""
The gauges of the data disks, for the console (ADR-0032, slice D2): the drawing is shared with the health cockpit (D2b)
in `aistack.renderers.disks`, because renderers do not import each other.
"""

from __future__ import annotations

from aistack.renderers.disks import SHOW_HOURS_UNDER, render_disk_gauges

__all__ = ["SHOW_HOURS_UNDER", "render_disk_gauges"]
