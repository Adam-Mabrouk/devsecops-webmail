"""Résumé Markdown des rapports JUnit de pytest (Job Summary du job « Tests »).

Seuls les attributs de la balise <testsuite> sont lus, par expression régulière : pas
d'analyseur XML (entités externes, « bombes XML »), comme dans sync_defectdojo.py.
"""
import re
import sys
from pathlib import Path

print("## Tests automatisés\n")
print("| Suite | Tests | Échecs | Erreurs | Ignorés |")
print("|---|---:|---:|---:|---:|")
for f in sorted(Path(sys.argv[1]).glob("*.xml")):
    balise = re.search(r"<testsuite\b([^>]*)>", f.read_text(encoding="utf-8"))
    a = dict(re.findall(r'(\w+)="([^"]*)"', balise.group(1))) if balise else {}
    print(f"| {f.stem} | {a.get('tests', '?')} | {a.get('failures', '?')} | {a.get('errors', '?')} | {a.get('skipped', '?')} |")
print("\nAussi : promtool (alertes, Apdex/SLO, anomalies), amtool (routage), tests des règles Semgrep.")
