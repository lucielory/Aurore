import re
import tomllib
from pathlib import Path

import pytest

from ui.design import (
    DEGRADES,
    DOSSIER_STYLES,
    carte_dossier_html,
    indicateur_html,
    initiales,
    logo_html,
    monogramme_html,
    rebours_html,
    sans_icone,
    tag_html,
)


RACINE = Path(__file__).parent.parent

JETONS = (DOSSIER_STYLES / "0-jetons.css").read_text(encoding="utf-8")

PAIRES = {
    nom: (jour, nuit) for nom, jour, nuit in re.findall(r"--([\w-]+): light-dark\((#[0-9A-F]{6}), (#[0-9A-F]{6})\);", JETONS)
}

TEXTES = ["encre", "encre-2", "encre-3", "danger", "attention", "ok", "info", "dorure-1", "dorure-2", "dorure-3", "dorure-4"]

FONDS = ["fond", "surface", "puits", "champ", "releve", "selection", "creux"]


def luminance(couleur):
    canaux = [int(couleur[position:position + 2], 16) / 255 for position in (1, 3, 5)]
    rouge, vert, bleu = [canal / 12.92 if canal <= 0.03928 else ((canal + 0.055) / 1.055) ** 2.4 for canal in canaux]

    return 0.2126 * rouge + 0.7152 * vert + 0.0722 * bleu


def contraste(couleur, fond):
    clair, fonce = sorted((luminance(couleur), luminance(fond)), reverse=True)
    return (clair + 0.05) / (fonce + 0.05)


@pytest.mark.parametrize("theme", [0, 1], ids=["jour", "nuit"])
@pytest.mark.parametrize("fond", FONDS)
@pytest.mark.parametrize("texte", TEXTES)
def test_contraste_aa_du_texte(texte, fond, theme):
    assert contraste(PAIRES[texte][theme], PAIRES[fond][theme]) >= 4.5


@pytest.mark.parametrize("theme", [0, 1], ids=["jour", "nuit"])
@pytest.mark.parametrize(("texte", "fond"), [
    ("bouton-encre", "bouton"), ("fond", "encre"), ("carton-encre", "carton"), ("carton-encre-2", "carton"), ("carton-encre-3", "carton")
])
def test_contraste_aa_des_encres_inversees(texte, fond, theme):
    assert contraste(PAIRES[texte][theme], PAIRES[fond][theme]) >= 4.5


def test_config_streamlit_suit_les_jetons():
    themes = tomllib.loads((RACINE / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
    correspondances = {
        "primaryColor": "bouton", "backgroundColor": "fond", "secondaryBackgroundColor": "surface", "textColor": "encre",
        "linkColor": "dorure-1", "redColor": "danger", "orangeColor": "attention", "greenColor": "ok", "blueColor": "info",
        "grayTextColor": "encre-3", "dataframeHeaderBackgroundColor": "puits", "borderColor": "selection"
    }

    for rang, nom in enumerate(["light", "dark"]):
        for cle, jeton in correspondances.items():
            assert themes[nom][cle] == PAIRES[jeton][rang], (nom, cle)

        assert themes[nom]["sidebar"]["backgroundColor"] == PAIRES["fond"][rang]


def test_aucune_couleur_en_dur_hors_des_jetons():
    for fichier in DOSSIER_STYLES.glob("*.css"):
        if fichier.name != "0-jetons.css":
            assert not re.search(r"#[0-9A-Fa-f]{3,8}\b|rgba?\(|oklch\(", fichier.read_text(encoding="utf-8")), fichier.name


def test_tout_le_style_est_dans_les_feuilles():
    for fichier in (RACINE / "ui").glob("*.py"):
        contenu = fichier.read_text(encoding="utf-8")
        assert not re.search(r'style="(?!--[\w-]+:)', contenu), fichier.name
        assert not re.search(r'style="--[\w-]+:[^"]*;\s*(?!--)[a-z]', contenu), fichier.name
        assert contenu.count("<style>") == (1 if fichier.name == "design.py" else 0), fichier.name


def test_degrades_definis_une_seule_fois():
    identifiants = re.findall(r'id="([\w-]+)"', DEGRADES)
    assert len(identifiants) == len(set(identifiants)) == 2

    for fichier in (RACINE / "ui").glob("*.py"):
        if fichier.name != "design.py":
            assert "linearGradient" not in fichier.read_text(encoding="utf-8"), fichier.name

    assert 'id="' not in monogramme_html("Léa & Liam") + logo_html()


def test_monogramme():
    assert initiales("Léa & Liam") == ["L", "L"]
    assert initiales("Inès et Malik") == ["I", "M"]
    assert initiales("Tom") == ["T"]
    assert initiales("") == ["A"]
    assert "&amp;" in monogramme_html("Léa & Liam")
    assert "&amp;" not in monogramme_html("Tom")
    assert "&lt;" in monogramme_html("<b> & Liam")


def test_tags_et_rebours():
    assert 'class="tag danger"' in tag_html("En retard", "danger")
    assert "error" in tag_html("En retard", "danger")
    assert "&lt;b&gt;" in tag_html("<b>", "ok")
    assert "avant le jour J" in rebours_html("J-30")
    assert "avant le jour J" not in rebours_html("C'est demain")
    assert rebours_html(None) == ""


def test_carte_du_dossier_echappe_le_texte():
    carte = carte_dossier_html("Léa & Liam", "<i>Léa</i>", "Mariage · J-30")
    assert "&lt;i&gt;" in carte
    assert "Mariage · J-30" in carte


def test_indicateurs():
    assert "nul" in indicateur_html("Conflits", 0, alerte=True)
    assert "alerte" in indicateur_html("Conflits", 2, alerte=True)
    assert "&lt;b&gt;" in indicateur_html("Lieu", "<b>")


def test_icones_retirees_des_titres():
    assert sans_icone(":gray[:material/send:] À inviter") == "À inviter"
    assert sans_icone(":material/chair: Couverts") == "Couverts"
    assert "aurore" in logo_html()
    assert "Vos événements" in logo_html("Vos événements")
