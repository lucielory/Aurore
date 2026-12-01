from pathlib import Path

from streamlit.testing.v1 import AppTest

from config.profils import ORGANISATEUR
from donnees.dossiers import NOM_SELECTION, emplacement, emplacement_annuaire, lister
from metier.prestataires import Annuaire, Carnet
from textes import LIBELLES_PROFIL, ONGLETS
from ui.prestataires import DANS_LE_DOSSIER, DEJA_CONNU, DU_CARNET, NOUVEAU, interpreter_choix


APP = str(Path(__file__).parent.parent / "app.py")


def page_prestataires_du_mariage():
    page = AppTest.from_file(APP, default_timeout=60)
    page.session_state["organisateur"] = True
    page.query_params["profil"] = LIBELLES_PROFIL[ORGANISATEUR]
    page.run()
    dossier_id = next(dossier["id"] for dossier in lister() if dossier["noms"] == "Léa et Liam")
    page.session_state["dossier_actif"] = dossier_id
    page.session_state[f"onglets_{ORGANISATEUR}"] = ONGLETS["prestataires"]

    return page.run(), dossier_id


def carnet_du(dossier_id):
    return Carnet(Annuaire(emplacement_annuaire()), emplacement(dossier_id, NOM_SELECTION))


def liste(page, debut):
    return next(element for element in page.selectbox if element.label.startswith(debut))


def test_on_choisit_la_categorie_puis_un_prestataire_du_carnet():
    page, dossier_id = page_prestataires_du_mariage()
    liste(page, "1. Catégorie").set_value("Animation / Spectacle").run()
    prestataire = liste(page, "2. Prestataire")

    # Seulement les animateurs du carnet, pas les prestataires des autres catégories
    assert any(option.startswith("Merlin l'Enchanteur") for option in prestataire.options)
    assert not any("DJ" in option for option in prestataire.options)

    prestataire.set_value(prestataire.options[0]).run()
    page.button(key=next(bouton.key for bouton in page.button if (bouton.key or "").startswith("ajouter_existant_"))).click().run()

    assert not page.exception
    assert "Animation / Spectacle" in [element["categorie"] for element in carnet_du(dossier_id).prestataires]


def test_un_nom_tape_a_la_main_est_reconnu_avant_d_en_creer_un_nouveau():
    merlin = {"id": "m", "nom": "Merlin l'Enchanteur", "categorie": "Animation / Spectacle"}
    groove = {"id": "g", "nom": "DJ Groove", "categorie": "DJ / Musiciens"}
    fiches = {"Merlin l'Enchanteur · 300 €": merlin}

    assert interpreter_choix("Merlin l'Enchanteur · 300 €", fiches, [], [merlin, groove]) == (DU_CARNET, merlin)
    # Déjà choisi pour ce client : pas de deuxième ajout
    assert interpreter_choix("dj groove", fiches, [groove], [merlin]) == (DANS_LE_DOSSIER, None)
    # Connu du carnet dans une autre catégorie : on reprend sa fiche plutôt que créer un doublon
    assert interpreter_choix("DJ GROOVE", fiches, [], [merlin, groove]) == (DEJA_CONNU, groove)
    assert interpreter_choix("Salon Bigoudi", fiches, [], [merlin, groove]) == (NOUVEAU, None)
