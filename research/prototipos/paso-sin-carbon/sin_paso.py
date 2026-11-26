"""Sonda del paso sin carbón: la CLI de `wildfire` con el paso nuevo apagado (la cadena de antes)."""
import sys
import numpy as np
import wildfire.core.detectors.burned_area as ba

ba._charred_or_seeded = lambda closed, *args, **kwargs: closed
ba._charred = lambda label, bai, sizes: np.ones(sizes.size, np.bool_)
from wildfire.cli import main  # noqa: E402

sys.exit(main(sys.argv[1:]))
