"""Contrôles de scripts/generer_rapport.py qui ne demandent ni pandoc ni navigateur."""
from __future__ import annotations

import dataclasses

import generer_rapport as gr


def test_rapport_complet_et_synthese_sans_erreur():
    for doc in (gr.RAPPORT_COMPLET, gr.RAPPORT_SYNTHESE):
        assert gr.verifier(doc.source.read_text(encoding="utf-8"), doc=doc) == []


def test_synthese_contraintes():
    doc = gr.RAPPORT_SYNTHESE
    assert doc.pages == (15, 20) and doc.captures == (12, 15)
    # 11 pt : texte courant, tableaux et légendes, dans le PDF comme dans le .docx (demi-points).
    assert "font-size: 11pt; line-height" in doc.css
    assert "table { border-collapse: collapse; width: 100%; margin: 2.5mm 0; font-size: 11pt;" in doc.css
    assert doc.taille_texte_docx == 22 and doc.a4_docx


def test_nombre_de_captures_controle():
    md = gr.RAPPORT_SYNTHESE.source.read_text(encoding="utf-8")
    trop_peu = dataclasses.replace(gr.RAPPORT_SYNTHESE, captures=(14, 15))
    erreurs = gr.verifier(md, doc=trop_peu)
    assert any("captures citées, attendu de 14 à 15" in e for e in erreurs)


def test_extraits_de_configuration_limites_a_15_lignes():
    md = gr.RAPPORT_SYNTHESE.source.read_text(encoding="utf-8")
    blocs = md.split("```")[1::2]
    extraits = [b for b in blocs if not b.startswith("mermaid")]
    assert extraits and all(len(b.strip("\n").split("\n")) - 1 <= 15 for b in extraits)
