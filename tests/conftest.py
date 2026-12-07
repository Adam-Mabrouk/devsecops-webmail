"""Configuration commune des tests pytest (phase 10 bis, job « Tests » de la pipeline).

Les scripts testés ne sont pas des paquets Python : leurs dossiers sont ajoutés au chemin
d'import. Lancement : python -m pytest (racine du dépôt).
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
for dossier in ("scripts", "deploiement", "observability/incidents-github"):
    sys.path.insert(0, str(RACINE / dossier))
