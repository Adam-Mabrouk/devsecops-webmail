"""Rapport de projet : contrôles, sommaire, index des captures, versions Word et PDF (phase 12).

docs/rapport.md reste la seule source. Ce script :

  1. met à jour, entre leurs marqueurs, le sommaire et l'index des captures (annexe A) ;
  2. contrôle le document : chaque image citée existe, chaque capture de docs/captures/ est
     citée, numérotation des captures continue et cohérente avec les légendes, numéros de
     section qui se suivent, liens internes (#ancre) valides, y compris depuis les autres
     fichiers de docs/ et le README ;
  3. rend les schémas Mermaid en PNG (minlag/mermaid-cli en conteneur, avec un cache) ;
  4. produit docs/rapport.docx (pandoc) et docs/rapport.pdf (pandoc -> HTML autonome ->
     impression A4 par Chromium, via Playwright) ;
  5. vérifie le nombre d'images intégrées dans chacun des deux fichiers.

Prérequis : pandoc 3.x (winget install JohnMacFarlane.Pandoc), Docker, et l'environnement
des captures (.venv : scripts/requirements-captures.txt, puis playwright install chromium).

Utilisation :
  python scripts/generer_rapport.py               # tout : index, contrôles, .docx, .pdf
  python scripts/generer_rapport.py --verifier    # contrôles seulement (aucune écriture)
  python scripts/generer_rapport.py --captures    # en plus : captures 78 (page du PDF) et
                                                  # 79 (page du .docx mise en page par Word ;
                                                  # Windows + Microsoft Word)
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOCS = RACINE / "docs"
RAPPORT = DOCS / "rapport.md"
CAPTURES = DOCS / "captures"
TRAVAIL = RACINE / "reports" / "rapport"          # reports/ est ignoré par Git
SORTIE_DOCX = DOCS / "rapport.docx"
SORTIE_PDF = DOCS / "rapport.pdf"

# Image épinglée par version et empreinte (règle du projet : jamais « latest »).
IMAGE_MERMAID = (
    "minlag/mermaid-cli:12.0.1"
    "@sha256:18938e53497376d524e04b1fc0bf7b6d61a491ce9ff7032bb2855d57155acb10"
)

TITRE = "Plateforme intégrée DevSecOps et observabilité pour un webmail"
SOUS_TITRE = "Sécuriser la chaîne CI/CD et superviser en production le webmail Roundcube"
AUTEUR = "Adam Mabrouk — Polytechnicien"
DATE = "Décembre 2026 — soutenance du mercredi 9 décembre 2026"

# Capture utilisée pour vérifier visuellement les deux formats (captures 78 et 79).
CAPTURE_TEMOIN = 33
# Captures produites par ce script : tolérées absentes au premier passage de --captures.
PRODUITES = {"78-rapport-pdf.png", "79-rapport-docx-word.png"}

RE_TITRE = re.compile(r"^(#{1,6}) (.+?)\s*$")
RE_IMAGE = re.compile(r"!\[[^\]]*\]\((captures/[^)\s]+)\)")
RE_LIEN_INTERNE = re.compile(r"\]\(#([^)\s]+)\)")
RE_FICHIER_CAPTURE = re.compile(r"^(\d{2})-[a-z0-9-]+\.png$")


# --------------------------------------------------------------------------- titres


def texte_brut(titre: str) -> str:
    """Texte affiché d'un titre Markdown (sans code, liens ni emphase)."""
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", titre)
    return t.replace("`", "").replace("**", "").replace("*", "")


def ancre_github(titre: str, deja_vues: dict[str, int]) -> str:
    """Ancre calculée comme GitHub (et pandoc avec gfm_auto_identifiers)."""
    a = texte_brut(titre).strip().lower()
    a = "".join(c for c in a if c.isalnum() or c in " -_")
    a = a.replace(" ", "-")
    n = deja_vues.get(a, 0)
    deja_vues[a] = n + 1
    return a if n == 0 else f"{a}-{n}"


def lignes_hors_code(md: str):
    """(numéro, ligne) de chaque ligne en dehors des blocs de code."""
    dans_code = False
    for i, ligne in enumerate(md.split("\n"), 1):
        if ligne.startswith("```"):
            dans_code = not dans_code
            continue
        if not dans_code:
            yield i, ligne


def titres(md: str) -> list[dict]:
    vues: dict[str, int] = {}
    res = []
    for i, ligne in lignes_hors_code(md):
        m = RE_TITRE.match(ligne)
        if m:
            texte = m.group(2)
            res.append({"ligne": i, "niveau": len(m.group(1)), "texte": texte,
                        "ancre": ancre_github(texte, vues)})
    return res


def ancres_de(fichier: Path) -> set[str]:
    return {t["ancre"] for t in titres(fichier.read_text(encoding="utf-8"))}


# --------------------------------------------------------------- sommaire et index


def remplacer_entre(md: str, marqueur: str, contenu: str) -> str:
    debut, fin = f"<!-- {marqueur} -->", f"<!-- /{marqueur} -->"
    if md.count(debut) != 1 or md.count(fin) != 1:
        raise SystemExit(f"Marqueurs {debut} … {fin} absents ou en double dans rapport.md")
    avant, reste = md.split(debut)
    _, apres = reste.split(fin)
    return f"{avant}{debut}\n{contenu}{fin}{apres}"


def construire_sommaire(md: str) -> str:
    lignes = []
    vus_sommaire = False
    for t in titres(md):
        if t["texte"] == "Sommaire":
            vus_sommaire = True
            continue
        if not vus_sommaire or t["niveau"] not in (2, 3):
            continue
        retrait = "" if t["niveau"] == 2 else "  "
        lignes.append(f"{retrait}- [{texte_brut(t['texte'])}](#{t['ancre']})")
    return "\n".join(lignes) + "\n"


def construire_index(md: str) -> str:
    """Tableau : numéro, fichier, section(s) où la capture est montrée."""
    section = None
    ou: dict[str, list[dict]] = {}
    tous = titres(md)
    par_ligne = {t["ligne"]: t for t in tous}
    for i, ligne in lignes_hors_code(md):
        t = par_ligne.get(i)
        if t and t["niveau"] in (2, 3):
            section = t
        for chemin in RE_IMAGE.findall(ligne):
            liste = ou.setdefault(chemin, [])
            if section and section not in liste:
                liste.append(section)
    lignes = ["| N° | Fichier | Montrée dans |", "|---:|---|---|"]
    for chemin in sorted(ou, key=lambda c: Path(c).name):
        nom = Path(chemin).name
        sections = " ; ".join(f"[{texte_brut(s['texte'])}](#{s['ancre']})" for s in ou[chemin])
        lignes.append(f"| {int(nom[:2])} | [`{nom}`]({chemin}) | {sections} |")
    return "\n".join(lignes) + "\n"


def mettre_a_jour(md: str) -> str:
    md = remplacer_entre(md, "sommaire", construire_sommaire(md))
    # Le sommaire contient des liens, pas d'images : l'index se calcule après.
    return remplacer_entre(md, "index-captures", construire_index(md))


# ------------------------------------------------------------------------ contrôles


def verifier(md: str, tolerer: frozenset[str] = frozenset()) -> list[str]:
    erreurs: list[str] = []

    # 1. Images citées / fichiers présents / numérotation des captures.
    citees = set()
    for i, ligne in lignes_hors_code(md):
        for chemin in RE_IMAGE.findall(ligne):
            citees.add(chemin)
            if not (DOCS / chemin).is_file() and Path(chemin).name not in tolerer:
                erreurs.append(f"ligne {i} : image absente : {chemin}")
    fichiers = sorted(p.name for p in CAPTURES.glob("*.png") if p.name != "erreur.png")
    numeros = []
    for nom in fichiers:
        m = RE_FICHIER_CAPTURE.match(nom)
        if not m:
            erreurs.append(f"nom de capture hors convention NN-sujet.png : {nom}")
            continue
        numeros.append(int(m.group(1)))
        if f"captures/{nom}" not in citees:
            erreurs.append(f"capture jamais citée dans rapport.md : {nom}")
    if numeros and sorted(numeros) != list(range(1, max(numeros) + 1)):
        manquants = sorted(set(range(1, max(numeros) + 1)) - set(numeros))
        doublons = sorted({n for n in numeros if numeros.count(n) > 1})
        erreurs.append(f"numérotation des captures : manquants {manquants}, doublons {doublons}")

    # 2. Chaque image de capture est suivie de sa légende « *Capture N — … » au bon numéro.
    lignes = md.split("\n")
    for i, ligne in enumerate(lignes):
        m = re.match(r"!\[[^\]]*\]\(captures/(\d{2})-[^)]+\)\s*$", ligne)
        if m:
            suivante = lignes[i + 1] if i + 1 < len(lignes) else ""
            attendu = f"*Capture {int(m.group(1))} —"
            if not suivante.startswith(attendu):
                erreurs.append(f"ligne {i + 1} : légende attendue « {attendu} … »")

    # 3. Numéros de section continus (après le sommaire ; annexes non numérotées).
    pile: list[int] = []
    vus_sommaire = False
    for t in titres(md):
        if t["texte"] == "Sommaire":
            vus_sommaire = True
            continue
        if not vus_sommaire:
            continue
        m = re.match(r"^(\d+(?:\.\d+)*)\.? ", t["texte"])
        if not m:
            if t["niveau"] == 2 and t["texte"].startswith("Annexe"):
                pile = [10**6]          # plus rien de numéroté n'est attendu après
                continue
            erreurs.append(f"ligne {t['ligne']} : titre non numéroté : {t['texte']}")
            continue
        num = [int(x) for x in m.group(1).split(".")]
        profondeur = t["niveau"] - 1          # ## = 1 composante, ### = 2, etc.
        if len(num) != profondeur:
            erreurs.append(f"ligne {t['ligne']} : {m.group(1)} au niveau {t['niveau']}")
            continue
        attendu = pile[: profondeur - 1] + [(pile[profondeur - 1] + 1) if len(pile) >= profondeur else 1]
        if num != attendu:
            erreurs.append(f"ligne {t['ligne']} : section {m.group(1)}, attendu "
                           + ".".join(map(str, attendu)))
        pile = num

    # 4. Liens internes de rapport.md, et liens vers rapport.md#… depuis les autres documents.
    ancres = {t["ancre"] for t in titres(md)}
    for i, ligne in lignes_hors_code(md):
        for a in RE_LIEN_INTERNE.findall(ligne):
            if a not in ancres:
                erreurs.append(f"ligne {i} : lien interne cassé #{a}")
    autres = [RACINE / "README.md", *DOCS.glob("*.md"), *(DOCS / "runbooks").glob("*.md")]
    cache: dict[Path, set[str]] = {}
    for doc in autres:
        for i, ligne in lignes_hors_code(doc.read_text(encoding="utf-8")):
            for cible, a in re.findall(r"\]\(([\w./-]*\.md)#([^)\s]+)\)", ligne):
                fichier = (doc.parent / cible).resolve()
                if not fichier.is_file():
                    erreurs.append(f"{doc.name}:{i} : fichier cible absent {cible}")
                    continue
                cache.setdefault(fichier, ancres_de(fichier))
                if a not in cache[fichier]:
                    erreurs.append(f"{doc.name}:{i} : ancre absente {cible}#{a}")

    # 5. Sommaire et index à jour.
    if mettre_a_jour(md) != md:
        erreurs.append("sommaire ou index des captures pas à jour (lancer sans --verifier)")
    return erreurs


# ------------------------------------------------------------------------- Mermaid


def rendre_mermaid(md: str) -> str:
    """Remplace chaque bloc ```mermaid par l'image PNG correspondante."""
    dossier = TRAVAIL / "mermaid"
    dossier.mkdir(parents=True, exist_ok=True)
    compteur = 0

    def remplacer(m: re.Match) -> str:
        nonlocal compteur
        compteur += 1
        source = m.group(1)
        empreinte = hashlib.sha256(source.encode()).hexdigest()[:16]
        png = dossier / f"{empreinte}.png"
        if not png.is_file():
            (dossier / f"{empreinte}.mmd").write_text(source, encoding="utf-8")
            print(f"  schéma {compteur} : rendu Mermaid ({empreinte})")
            subprocess.run(
                ["docker", "run", "--rm", "-v", f"{dossier}:/data", IMAGE_MERMAID,
                 "-i", f"/data/{empreinte}.mmd", "-o", f"/data/{empreinte}.png",
                 "-b", "white", "-s", "2", "-q"],
                check=True, stdout=subprocess.DEVNULL)
        return f"![Schéma {compteur}]({png.as_posix()})\n*Schéma {compteur}*"

    return re.sub(r"```mermaid\n(.*?)```", remplacer, md, flags=re.S)


# ------------------------------------------------------------------------- pandoc

FILTRE_LUA = r"""
-- Sauts de page, légendes séparées des images, alignement.
local function saut()
  if FORMAT:match("docx") then
    return pandoc.RawBlock("openxml", '<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
  end
  return pandoc.RawBlock("html", '<div class="saut-de-page"></div>')
end

function RawBlock(el)
  if el.format == "html" and el.text:match("saut%-de%-page") then return saut() end
  if el.format == "html" and el.text:match("^<!%-%-") then return {} end
end

-- « ![…](image)\n*Capture N — …* » : image seule (centrée) puis légende (style dédié).
function Para(el)
  local c = el.content
  if #c >= 3 and c[1].t == "Image" and (c[2].t == "SoftBreak" or c[2].t == "LineBreak") then
    local legende = {}
    for i = 3, #c do legende[#legende + 1] = c[i] end
    local img = pandoc.Div({pandoc.Para({c[1]})}, {class = "figure", ["custom-style"] = "Figure"})
    local leg = pandoc.Div({pandoc.Para(legende)}, {class = "legende", ["custom-style"] = "Image Caption"})
    return {pandoc.Div({img, leg}, {class = "bloc-figure"})}
  end
end
"""

CSS = """
@page { size: A4; margin: 18mm 16mm 20mm 16mm; }
html { font-family: "Segoe UI", Arial, sans-serif; font-size: 10pt; line-height: 1.45; color: #1d2733; }
body { max-width: none; margin: 0; padding: 0; }
header#title-block-header { height: 250mm; display: flex; flex-direction: column;
  justify-content: center; text-align: center; break-after: page; }
header h1.title { font-size: 26pt; color: #12355b; margin-bottom: 8mm; }
header p.subtitle { font-size: 15pt; color: #3c5a78; }
header p.author { font-size: 14pt; font-weight: 600; margin-top: 18mm; }
header p.date { font-size: 12pt; color: #555; }
h2 { break-before: page; font-size: 17pt; color: #12355b; border-bottom: 2px solid #12355b; padding-bottom: 2mm; }
h3 { font-size: 13.5pt; color: #1f4e79; margin-top: 7mm; }
h4 { font-size: 11.5pt; color: #2e6496; }
h5 { font-size: 10.5pt; color: #2e6496; }
h2, h3, h4, h5 { break-after: avoid; }
.saut-de-page { break-after: page; }
.saut-de-page + h2 { break-before: auto; }
table { border-collapse: collapse; width: 100%; margin: 3mm 0; font-size: 8.3pt; break-inside: auto; }
tr { break-inside: avoid; }
th, td { border: 1px solid #b8c4d0; padding: 1.2mm 1.6mm; vertical-align: top; }
th { background: #e8eef5; }
code { font-family: Consolas, monospace; font-size: 0.9em; background: #f2f4f7; padding: 0 1px; overflow-wrap: anywhere; }
pre { background: #f2f4f7; padding: 2mm; white-space: pre-wrap; font-size: 8pt; break-inside: avoid; }
pre code { background: none; }
blockquote { border-left: 3px solid #1f4e79; margin-left: 0; padding-left: 4mm; color: #333; }
.bloc-figure { break-inside: avoid; margin: 4mm 0; }
.figure p { text-align: center; margin: 0; }
.figure img { max-width: 100%; max-height: 205mm; border: 1px solid #d0d7de; }
.legende p { text-align: center; font-size: 8.8pt; color: #444; margin-top: 1.5mm; }
a { color: #1f5fa8; text-decoration: none; }
"""


def preparer_source(md: str) -> str:
    """Retire la page de titre GitHub (remplacée par les métadonnées pandoc)."""
    debut = md.index("<!-- saut-de-page -->")
    md = md[debut:]
    # Premier passage de --captures : les captures 78 et 79 n'existent pas encore.
    md = re.sub(r"!\[[^\]]*\]\((captures/[^)\s]+)\)",
                lambda m: m.group(0) if (DOCS / m.group(1)).is_file() else "(capture en cours de production)",
                md)
    # Les images de captures sont relatives à docs/ : chemins absolus pour pandoc.
    md = re.sub(r"\]\((captures/[^)\s]+)\)", lambda m: f"]({(DOCS / m.group(1)).as_posix()})", md)
    return rendre_mermaid(md)


def modele_docx() -> Path:
    """Modèle de styles pandoc : texte 10,5 pt en français, code 9 pt, tableaux bordés,
    images et légendes centrées."""
    modele = TRAVAIL / "modele.docx"
    brut = TRAVAIL / "modele-defaut.docx"
    subprocess.run(["pandoc", "-o", str(brut), "--print-default-data-file", "reference.docx"],
                   check=True)
    bordures = ('<w:tblBorders>' + "".join(
        f'<w:{c} w:val="single" w:sz="4" w:space="0" w:color="B8C4D0"/>'
        for c in ("top", "left", "bottom", "right", "insideH", "insideV")) + '</w:tblBorders>')

    def style(xml: str, ident: str, avant: str, apres: str) -> str:
        """Remplace « avant » par « apres » dans la définition du style « ident »."""
        motif = re.compile(rf'<w:style [^>]*w:styleId="{ident}".*?</w:style>', re.S)
        bloc = motif.search(xml)
        if not bloc or avant not in bloc.group(0):
            raise SystemExit(f"Modèle pandoc inattendu : style {ident}")
        return xml[:bloc.start()] + bloc.group(0).replace(avant, apres, 1) + xml[bloc.end():]

    with zipfile.ZipFile(brut) as zin, zipfile.ZipFile(modele, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/styles.xml":
                xml = data.decode("utf-8")
                defauts = re.search(r"<w:docDefaults>.*?</w:docDefaults>", xml, re.S).group(0)
                xml = xml.replace(defauts, defauts
                                  .replace('<w:sz w:val="24" />', '<w:sz w:val="21" />')
                                  .replace('<w:szCs w:val="24" />', '<w:szCs w:val="21" />')
                                  .replace('w:val="en-US"', 'w:val="fr-FR"'))
                xml = style(xml, "VerbatimChar", '<w:sz w:val="22" />', '<w:sz w:val="18" />')
                xml = style(xml, "Table", "<w:tblPr>", "<w:tblPr>" + bordures)
                centre = '<w:pPr><w:jc w:val="center" /><w:keepNext /></w:pPr></w:style>'
                xml = style(xml, "Figure", "</w:style>", centre)
                xml = style(xml, "ImageCaption", "</w:style>", centre.replace("<w:keepNext />", ""))
                data = xml.encode("utf-8")
            zout.writestr(item, data)
    return modele


def pandoc(source: Path, sortie: Path, *options: str) -> None:
    filtre = TRAVAIL / "rapport.lua"
    filtre.write_text(FILTRE_LUA, encoding="utf-8")
    subprocess.run(
        ["pandoc", str(source), "-f", "gfm", "-o", str(sortie),
         "--lua-filter", str(filtre), f"--resource-path={DOCS}",
         "--metadata", f"title={TITRE}", "--metadata", f"subtitle={SOUS_TITRE}",
         "--metadata", f"author={AUTEUR}", "--metadata", f"date={DATE}",
         "--metadata", "lang=fr-FR", *options],
        check=True)


def generer_pdf(html: Path, pdf: Path) -> None:
    from playwright.sync_api import sync_playwright

    pied = ('<div style="font-size:8px;width:100%;text-align:center;color:#666;">'
            'Adam Mabrouk — Plateforme DevSecOps et observabilité — page '
            '<span class="pageNumber"></span> / <span class="totalPages"></span></div>')
    with sync_playwright() as p:
        navigateur = p.chromium.launch()
        page = navigateur.new_page()
        page.goto(html.as_uri(), wait_until="load", timeout=120_000)
        page.pdf(path=str(pdf), format="A4", print_background=True,
                 display_header_footer=True, header_template="<span></span>",
                 footer_template=pied,
                 margin={"top": "16mm", "bottom": "18mm", "left": "14mm", "right": "14mm"})
        navigateur.close()


def compter_images_docx(docx: Path) -> int:
    with zipfile.ZipFile(docx) as z:
        return sum(1 for n in z.namelist() if n.startswith("word/media/"))


def compter_images_pdf(pdf: Path) -> tuple[int, int]:
    import pymupdf

    with pymupdf.open(pdf) as doc:
        xrefs = {img[0] for page in doc for img in page.get_images(full=True)}
        return len(xrefs), doc.page_count


# ------------------------------------------------------------------------ captures


def rendre_page(pdf: Path, motif: str, png: Path) -> int:
    """Rend en PNG la page du PDF dont le texte contient le motif ; renvoie son numéro."""
    import pymupdf

    with pymupdf.open(pdf) as doc:
        for page in doc:
            if motif in page.get_text():
                page.get_pixmap(dpi=110).save(png)
                return page.number + 1
    raise SystemExit(f"Motif introuvable dans {pdf.name} : {motif}")


def captures_phase12() -> None:
    motif = f"Capture {CAPTURE_TEMOIN} —"
    n = rendre_page(SORTIE_PDF, motif, CAPTURES / "78-rapport-pdf.png")
    print(f"  78-rapport-pdf.png : page {n} du PDF")
    # Le .docx est ouvert par Microsoft Word (lecture seule), exporté en PDF par Word,
    # puis la page de la même capture est rendue en image.
    pdf_word = TRAVAIL / "rapport-word.pdf"
    commande = (
        "$w = New-Object -ComObject Word.Application; $w.Visible = $false; "
        f"$d = $w.Documents.Open('{SORTIE_DOCX}', $false, $true); "
        f"$d.ExportAsFixedFormat('{pdf_word}', 17); $d.Close($false); $w.Quit()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", commande], check=True)
    n = rendre_page(pdf_word, motif, CAPTURES / "79-rapport-docx-word.png")
    print(f"  79-rapport-docx-word.png : page {n} du .docx mis en page par Word")


# --------------------------------------------------------------------------- main


def construire(md: str, strict: bool = True) -> bool:
    """Produit rapport.docx et rapport.pdf ; vérifie le nombre d'images intégrées."""
    if not shutil.which("pandoc"):
        raise SystemExit("pandoc introuvable (winget install JohnMacFarlane.Pandoc)")
    TRAVAIL.mkdir(parents=True, exist_ok=True)
    source = TRAVAIL / "rapport-source.md"
    source.write_text(preparer_source(md), encoding="utf-8", newline="\n")
    n_schemas = source.read_text(encoding="utf-8").count("![Schéma ")
    n_captures = len({c for c in RE_IMAGE.findall(md) if (DOCS / c).is_file()})

    pandoc(source, SORTIE_DOCX, f"--reference-doc={modele_docx()}")
    html = TRAVAIL / "rapport.html"
    css = TRAVAIL / "rapport.css"
    css.write_text(CSS, encoding="utf-8")
    pandoc(source, html, "-s", "--embed-resources", f"--css={css}", "-t", "html5")
    generer_pdf(html, SORTIE_PDF)

    attendu = n_captures + n_schemas
    img_docx = compter_images_docx(SORTIE_DOCX)
    img_pdf, pages = compter_images_pdf(SORTIE_PDF)
    print(f"rapport.docx : {img_docx} images intégrées ({SORTIE_DOCX.stat().st_size / 1e6:.1f} Mo)")
    print(f"rapport.pdf  : {img_pdf} images intégrées, {pages} pages ({SORTIE_PDF.stat().st_size / 1e6:.1f} Mo)")
    print(f"attendu      : {attendu} ({n_captures} captures + {n_schemas} schémas)")
    if strict and (img_docx != attendu or img_pdf != attendu):
        print("ERREUR : nombre d'images intégrées différent de l'attendu")
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--verifier", action="store_true", help="contrôles seulement")
    parser.add_argument("--captures", action="store_true", help="captures 78 et 79 (Windows + Word)")
    args = parser.parse_args()

    md = RAPPORT.read_text(encoding="utf-8")
    if not args.verifier:
        nouveau = mettre_a_jour(md)
        if nouveau != md:
            RAPPORT.write_text(nouveau, encoding="utf-8", newline="\n")
            print("rapport.md : sommaire et index des captures mis à jour")
            md = nouveau

    tolerer = frozenset(PRODUITES) if args.captures else frozenset()
    erreurs = verifier(md, tolerer)
    for e in erreurs:
        print(f"ERREUR : {e}")
    print(f"Contrôles : {len(set(RE_IMAGE.findall(md)))} captures citées, "
          f"{len(titres(md))} titres, {len(erreurs)} erreur(s)")
    if erreurs:
        return 1
    if args.verifier:
        return 0

    if args.captures:
        construire(md, strict=False)
        captures_phase12()
        print("Seconde passe, avec les captures 78 et 79 :")
        erreurs = verifier(md)
        for e in erreurs:
            print(f"ERREUR : {e}")
        if erreurs:
            return 1
    return 0 if construire(md) else 1


if __name__ == "__main__":
    sys.exit(main())
