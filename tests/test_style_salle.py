from pathlib import Path

from streamlit.testing.v1 import AppTest

from config.profils import ORGANISATEUR
from donnees.dossiers import emplacement, lister
from donnees.stockage import Emplacement
from metier.jour_j import JourJ, creer_tables
from metier.salle import COULEURS_PAR_DEFAUT, MODELES_CHAISE, STYLE_PAR_DEFAUT, nettoyer_style, palette_fleurs, style_salle
from textes import LIBELLES_PROFIL, LIBELLES_SECTIONS, ONGLETS
from ui.design import sans_icone


APP = str(Path(__file__).parent.parent / "app.py")

MOODBOARD = {"couleurs": [{"nom": "Terracotta", "hex": "#CC6644"}, {"nom": "Sauge", "hex": "#9CAF88"}]}


def test_sans_choix_le_style_vient_du_moodboard():
    style = style_salle({}, MOODBOARD)

    assert style["chaise"] == "Classique" and style["housse"] is False and style["chemin"] is True
    # Le chemin, le nœud et la première fleur reprennent la couleur principale du mood board
    assert style["couleur_chemin"] == style["couleur_noeud"] == "#CC6644"
    assert style["fleurs"] == ["#CC6644", "#9CAF88", "#FFFFFF"]
    assert style_salle({}, {})["fleurs"] == [COULEURS_PAR_DEFAUT["accent"], "#FFFFFF", "#5E7A5A"]


def test_les_choix_du_client_passent_avant_le_moodboard():
    salle = {"style": {"chaise": "Napoléon III", "housse": True, "couleur_noeud": "#112233", "fleurs": ["#000000", "#111111", "#222222"]}}
    style = style_salle(salle, MOODBOARD)

    assert (style["chaise"], style["housse"], style["couleur_noeud"]) == ("Napoléon III", True, "#112233")
    assert style["fleurs"] == ["#000000", "#111111", "#222222"]
    assert style["couleur_chemin"] == "#CC6644"


def test_un_style_abime_ne_casse_pas_la_salle():
    abime = {
        "chaise": "Trône", "couleur_chaise": "rouge", "housse": "oui", "chemin": False,
        "couleur_chemin": "#12345", "fleurs": ["#000000"], "inconnu": 1
    }

    assert nettoyer_style(abime) == {"chemin": False}
    assert style_salle({"style": abime}, {})["chaise"] == STYLE_PAR_DEFAUT["chaise"]
    assert style_salle({"style": None}, {})["chaise"] == STYLE_PAR_DEFAUT["chaise"]


def test_la_palette_des_fleurs_evite_les_doublons():
    assert palette_fleurs(["#cc6644", "#CC6644", None, "pas une couleur"], "#CC6644") == ["#CC6644", "#FFFFFF", "#5E7A5A"]


def test_le_style_est_enregistre_et_garde_au_reamenagement(tmp_path):
    jour_j = JourJ(Emplacement(tmp_path, "test", "jour_j"))
    jour_j.amenager(creer_tables(2, 8, "Ronde", 0), [])
    jour_j.definir_style({"chaise": "Bistrot"})
    jour_j.amenager(creer_tables(3, 8, "Ronde", 0), [])

    assert JourJ(jour_j.emplacement).salle["style"] == {"chaise": "Bistrot"}
    assert JourJ(Emplacement(tmp_path, "autre", "jour_j")).salle["style"] == {}


def test_choisir_le_style_dans_la_salle_3d():
    page = AppTest.from_file(APP, default_timeout=60)
    page.session_state["organisateur"] = True
    page.query_params["profil"] = LIBELLES_PROFIL[ORGANISATEUR]
    page.run()
    dossier_id = next(dossier["id"] for dossier in lister() if dossier["noms"] == "Léa et Liam")
    JourJ(emplacement(dossier_id, "jour_j_data")).amenager(creer_tables(2, 8, "Ronde", 0), [])
    page.session_state["dossier_actif"] = dossier_id
    page.session_state[f"onglets_{ORGANISATEUR}"] = ONGLETS["planning"]
    page.session_state[f"sections_{ORGANISATEUR}_planning"] = sans_icone(LIBELLES_SECTIONS["salle_3d"])
    page.run()

    assert not page.exception
    assert next(liste for liste in page.selectbox if liste.label == "Modèle").options == MODELES_CHAISE

    next(liste for liste in page.selectbox if liste.label == "Modèle").set_value("Napoléon III")
    next(interrupteur for interrupteur in page.toggle if interrupteur.label == "Housse avec nœud").set_value(True)
    next(bouton for bouton in page.button if bouton.label == "Appliquer").click().run()

    assert not page.exception
    style = JourJ(emplacement(dossier_id, "jour_j_data")).salle["style"]
    assert (style["chaise"], style["housse"]) == ("Napoléon III", True)

    next(bouton for bouton in page.button if bouton.label == "Reprendre les couleurs du mood board").click().run()
    assert JourJ(emplacement(dossier_id, "jour_j_data")).salle["style"] == {}
