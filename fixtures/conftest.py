"""Configuration pytest pour fixtures/.

Rend importables le générateur (generer_fixtures) et le paquet de contrats
(contracts_models) quand pytest est lancé depuis fixtures/.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "packages"))
sys.path.insert(0, str(HERE))
