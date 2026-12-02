from html import escape

from ui.habillage import DOSSIER_VIDE_PARTAGE, chaises_rectangulaires, details_dossier_html, nom_evenement


def table(places, honneur=False):
    return {"x": 100, "y": 50, "largeur": 120, "profondeur": 40, "places": places, "honneur": honneur}


def test_nom_evenement_sans_noms():
    assert nom_evenement({"type_evenement": "Anniversaire"}) == "Sans nom · Anniversaire"
    assert nom_evenement({"noms": "Léa et Liam", "type_evenement": "Mariage"}) == "Léa & Liam · Mariage"


def test_chaises_d_une_table_sans_place():
    assert chaises_rectangulaires(table(0)) == []
    assert chaises_rectangulaires(table(0, honneur=True)) == []


def test_chaises_reparties_sur_les_deux_cotes():
    positions = chaises_rectangulaires(table(5))

    assert len(positions) == 5
    assert {y for _, y in positions} == {50 - 33, 50 + 33}


def test_dossier_vide_adapte_au_lecteur():
    assert "AURORE remplit" in details_dossier_html({}, {}, {})
    assert escape(DOSSIER_VIDE_PARTAGE) in details_dossier_html({}, {}, {}, DOSSIER_VIDE_PARTAGE)
