"""Résumé Markdown des rapports JUnit de pytest (Job Summary du job « Tests »)."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

print("## Tests automatisés\n")
print("| Suite | Tests | Échecs | Erreurs | Ignorés |")
print("|---|---:|---:|---:|---:|")
for f in sorted(Path(sys.argv[1]).glob("*.xml")):
    racine = ET.parse(f).getroot()
    s = racine if racine.tag == "testsuite" else racine.find("testsuite")
    print(f"| {f.stem} | {s.get('tests')} | {s.get('failures')} | {s.get('errors')} | {s.get('skipped')} |")
print("\nAussi : promtool (alertes, Apdex/SLO, anomalies), amtool (routage), tests des règles Semgrep.")
