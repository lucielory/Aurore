from pathlib import Path

import streamlit as st


DOSSIER_ASSETS = Path(__file__).parent.parent / "assets"


def composant_web(nom):
    def lire(extension):
        return (DOSSIER_ASSETS / f"{nom}.{extension}").read_text(encoding="utf-8")

    return st.components.v2.component(nom, html=lire("html"), css=lire("css"), js=lire("js"))


salle_3d = composant_web("salle_3d")

ciel = composant_web("ciel")
