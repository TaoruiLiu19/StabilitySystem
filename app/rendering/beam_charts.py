"""PNG rendering of the editable longitudinal beam sheets."""
from pathlib import Path
from tempfile import TemporaryDirectory

from .beam_cad import build_beam_dxf
from .cad import preview_dxf


def render_beam_chart(beam, kind, params=None):
    drawing = build_beam_dxf(params or {},beam,kind)
    with TemporaryDirectory() as folder:
        path = Path(folder)/f'{kind}.png'
        preview_dxf(drawing,path)
        return path.read_bytes()
