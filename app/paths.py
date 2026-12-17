"""Resolve the resource root both from source and from a frozen (PyInstaller) bundle.

When running from source the root is the project directory (parent of ``app/``).
When frozen with PyInstaller onedir the bundle keeps the runtime sources and
static assets under ``<exe_dir>/resources`` so that every relative lookup
(frontend, examples, docs images and the algorithm sources hashed by the
review archive) keeps working without code changes at the call sites.
"""
import sys
from pathlib import Path


def is_frozen():
    """True when running inside a PyInstaller-frozen executable."""
    return bool(getattr(sys, 'frozen', False))


def executable_dir():
    """Directory that contains the running executable (or this file's project root)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_root():
    """Root that holds frontend/, examples/, docs/, app/, backend/, config.py.

    Source mode: the repository root.
    Frozen mode: ``<exe_dir>/resources`` (see tools/build_green.py).
    """
    if is_frozen():
        base = Path(sys.executable).resolve().parent / 'resources'
        if base.is_dir():
            return base
        # Fallback: PyInstaller onefile extracts data to _MEIPASS.
        meipass = getattr(sys, '_MEIPASS', None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent
