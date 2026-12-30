"""Launch Blender with the development version of Blenda 4D from this checkout.

Usage:
    blender --factory-startup --python dev-launch.py

The script's own directory is put on sys.path, so the add-on is loaded from
this checkout regardless of where the repository was cloned, and any
installed copy of the extension is not involved.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import addon_utils

addon_utils.enable("blenda4d", default_set=True, persistent=True)
