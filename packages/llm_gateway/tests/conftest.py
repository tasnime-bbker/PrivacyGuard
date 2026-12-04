"""Place `packages/` sur sys.path, pour importer `llm_gateway` comme les autres
paquets du monorepo. Aucun modèle ni réseau n'est chargé ici.
"""

from __future__ import annotations

import sys
from pathlib import Path

PACKAGES = Path(__file__).resolve().parents[2]
if str(PACKAGES) not in sys.path:
    sys.path.insert(0, str(PACKAGES))
