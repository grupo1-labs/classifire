"""Piezas de entrada: convierten archivos en una escena común. La puerta es `load`."""

from wildfire.inputs.dispatch import load
from wildfire.inputs.errors import UnsupportedInput
from wildfire.inputs.png_pair import InputFile, load_png_pair

__all__ = ["InputFile", "UnsupportedInput", "load", "load_png_pair"]
